// Trial relay: one process, serves the Mini App and pairs a phone with a PC. Splices one socket pair per channel.
package main

import (
	"context"
	"crypto/ed25519"
	"crypto/rand"
	"crypto/sha256"
	"crypto/subtle"
	"embed"
	"encoding/base64"
	"encoding/hex"
	"encoding/json"
	"errors"
	"io/fs"
	"log"
	"net/http"
	"net/url"
	"os"
	"os/signal"
	"sort"
	"strconv"
	"strings"
	"sync"
	"syscall"
	"time"

	"github.com/coder/websocket"
)

//go:embed web
var web embed.FS

const (
	fromPhoneMax = 1 << 20 // 1 MiB: input, commands, upload chunks
	fromPCMax    = 8 << 20 // 8 MiB: screen frames, file chunks
	writeLimit   = 15 * time.Second
	pingEvery    = 20 * time.Second
	pingWait     = 30 * time.Second
	csp          = "default-src 'none'; script-src 'self' https://telegram.org; style-src 'self' 'unsafe-inline'; " +
		"img-src 'self' data: blob:; media-src 'self' blob:; font-src 'self'; connect-src 'self' wss://pc.docketrun.in; " +
		"worker-src 'self' blob:; base-uri 'none'; form-action 'none'; " +
		"frame-ancestors https://web.telegram.org https://webk.telegram.org https://weba.telegram.org"
)

type hub struct {
	keys        map[string][]byte // PC name -> SHA-256 of its secret
	botID       string
	owner       int64
	tg          ed25519.PublicKey
	mu          sync.Mutex
	control     map[string]*websocket.Conn
	waiting     map[string]waiter
	open        map[*websocket.Conn]string // every socket -> PC name, for shutdown and PC loss
}

type waiter struct {
	pc string
	ch chan *websocket.Conn
}

func (h *hub) pcOf(r *http.Request) string {
	sum := sha256.Sum256([]byte(strings.TrimPrefix(r.Header.Get("Authorization"), "Bearer ")))
	for name, want := range h.keys {
		if subtle.ConstantTimeCompare(sum[:], want) == 1 {
			return name
		}
	}
	return ""
}

// checkInitData verifies Telegram's Ed25519 `signature` field: no bot token on the server.
func (h *hub) checkInitData(raw string) error {
	v, err := url.ParseQuery(raw)
	if err != nil {
		return err
	}
	sig, err := base64.RawURLEncoding.DecodeString(strings.TrimRight(v.Get("signature"), "="))
	if err != nil {
		return err
	}
	var keys []string
	for k := range v {
		if k != "hash" && k != "signature" {
			keys = append(keys, k)
		}
	}
	sort.Strings(keys)
	lines := []string{h.botID + ":WebAppData"}
	for _, k := range keys {
		lines = append(lines, k+"="+v.Get(k))
	}
	if !ed25519.Verify(h.tg, []byte(strings.Join(lines, "\n")), sig) {
		return errors.New("bad signature")
	}
	var user struct{ ID int64 `json:"id"` }
	if json.Unmarshal([]byte(v.Get("user")), &user) != nil || user.ID != h.owner {
		return errors.New("not the owner")
	}
	date, err := strconv.ParseInt(v.Get("auth_date"), 10, 64)
	if err != nil || time.Since(time.Unix(date, 0)) > 24*time.Hour {
		return errors.New("too old")
	}
	return nil
}

func (h *hub) track(c *websocket.Conn, pc string) func() {
	h.mu.Lock()
	h.open[c] = pc
	h.mu.Unlock()
	return func() { h.mu.Lock(); delete(h.open, c); h.mu.Unlock() }
}

func (h *hub) closeAll(pc string, code websocket.StatusCode, reason string) {
	h.mu.Lock()
	var list []*websocket.Conn
	for c, name := range h.open {
		if pc == "" || name == pc {
			list = append(list, c)
		}
	}
	h.mu.Unlock()
	for _, c := range list {
		go c.Close(code, reason)
	}
}

func keepAlive(ctx context.Context, c *websocket.Conn) {
	t := time.NewTicker(pingEvery)
	defer t.Stop()
	for {
		select {
		case <-ctx.Done():
			return
		case <-t.C:
			pctx, cancel := context.WithTimeout(ctx, pingWait)
			err := c.Ping(pctx)
			cancel()
			if err != nil {
				c.CloseNow()
				return
			}
		}
	}
}

func send(c *websocket.Conn, v any) error {
	b, _ := json.Marshal(v)
	ctx, cancel := context.WithTimeout(context.Background(), writeLimit)
	defer cancel()
	return c.Write(ctx, websocket.MessageText, b)
}

// pipe copies whole messages; the next one is read only after this one is written, so TCP back pressure reaches the sender.
func pipe(ctx context.Context, dst, src *websocket.Conn) error {
	for {
		typ, data, err := src.Read(ctx)
		if err != nil {
			return err
		}
		wctx, cancel := context.WithTimeout(ctx, writeLimit)
		err = dst.Write(wctx, typ, data)
		cancel()
		if err != nil {
			return err
		}
	}
}

func (h *hub) pcControl(w http.ResponseWriter, r *http.Request) {
	pc := h.pcOf(r)
	if pc == "" {
		http.Error(w, "no", http.StatusUnauthorized)
		return
	}
	c, err := websocket.Accept(w, r, nil)
	if err != nil {
		return
	}
	defer c.CloseNow()
	defer h.track(c, pc)()
	h.mu.Lock()
	old := h.control[pc]
	h.control[pc] = c
	h.mu.Unlock()
	if old != nil {
		go old.Close(websocket.StatusPolicyViolation, "replaced")
	}
	log.Printf("pc %s connected", pc)
	ctx, cancel := context.WithCancel(context.Background())
	defer cancel()
	go keepAlive(ctx, c)
	for {
		if _, _, err := c.Read(ctx); err != nil {
			break
		}
	}
	h.mu.Lock()
	current := h.control[pc] == c
	if current {
		delete(h.control, pc)
	}
	h.mu.Unlock()
	if current {
		h.closeAll(pc, websocket.StatusGoingAway, "pc gone")
		log.Printf("pc %s gone", pc)
	}
}

func (h *hub) pcData(w http.ResponseWriter, r *http.Request) {
	pc := h.pcOf(r)
	if pc == "" {
		http.Error(w, "no", http.StatusUnauthorized)
		return
	}
	c, err := websocket.Accept(w, r, nil)
	if err != nil {
		return
	}
	ctx, cancel := context.WithTimeout(context.Background(), 5*time.Second)
	defer cancel()
	_, ticket, err := c.Read(ctx)
	h.mu.Lock()
	wt, ok := h.waiting[string(ticket)]
	if ok && wt.pc == pc {
		delete(h.waiting, string(ticket))
	}
	h.mu.Unlock()
	if err != nil || !ok || wt.pc != pc {
		c.Close(websocket.StatusPolicyViolation, "unknown ticket")
		return
	}
	c.SetReadLimit(fromPCMax)
	wt.ch <- c
}

func (h *hub) app(w http.ResponseWriter, r *http.Request) {
	phone, err := websocket.Accept(w, r, nil) // default: Origin must be this host
	if err != nil {
		return
	}
	defer phone.CloseNow()
	phone.SetReadLimit(fromPhoneMax)
	ctx, cancel := context.WithCancel(context.Background())
	defer cancel()
	hctx, hcancel := context.WithTimeout(ctx, 5*time.Second)
	_, raw, err := phone.Read(hctx)
	hcancel()
	var hello struct{ InitData, PC, Channel string }
	if err != nil || json.Unmarshal(raw, &hello) != nil || h.checkInitData(hello.InitData) != nil {
		phone.Close(4001, "not allowed")
		return
	}
	h.mu.Lock()
	control := h.control[hello.PC]
	if hello.Channel == "presence" {
		online := map[string]bool{}
		for name := range h.keys {
			online[name] = h.control[name] != nil
		}
		h.mu.Unlock()
		send(phone, map[string]any{"pcs": online})
		phone.Close(websocket.StatusNormalClosure, "")
		return
	}
	id := make([]byte, 16)
	rand.Read(id)
	ticket := hex.EncodeToString(id)
	ch := make(chan *websocket.Conn, 1)
	h.waiting[ticket] = waiter{hello.PC, ch}
	h.mu.Unlock()
	if control == nil || send(control, map[string]string{"open": ticket, "channel": hello.Channel}) != nil {
		phone.Close(4004, "pc offline")
		return
	}
	var pc *websocket.Conn
	select {
	case pc = <-ch:
	case <-time.After(10 * time.Second):
		phone.Close(4004, "pc did not answer")
		return
	}
	defer pc.CloseNow()
	defer h.track(phone, hello.PC)()
	defer h.track(pc, hello.PC)()
	wctx, wcancel := context.WithTimeout(ctx, writeLimit)
	err = pc.Write(wctx, websocket.MessageText, raw) // the PC checks initData again, with the bot token
	wcancel()
	if err != nil {
		return
	}
	go keepAlive(ctx, phone)
	go keepAlive(ctx, pc)
	done := make(chan error, 2)
	go func() { done <- pipe(ctx, pc, phone) }()
	go func() { done <- pipe(ctx, phone, pc) }()
	err = <-done
	code := websocket.CloseStatus(err)
	if code < 1000 || code > 4999 || code == 1005 || code == 1006 {
		code = websocket.StatusGoingAway
	}
	go pc.Close(code, "closed")
	phone.Close(code, "closed")
}

func headers(next http.Handler) http.Handler {
	return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		h := w.Header()
		h.Set("Content-Security-Policy", csp)
		h.Set("Referrer-Policy", "no-referrer")
		h.Set("X-Content-Type-Options", "nosniff")
		h.Set("Strict-Transport-Security", "max-age=31536000")
		h.Set("Cache-Control", "no-cache")
		next.ServeHTTP(w, r)
	})
}

func main() {
	owner, _ := strconv.ParseInt(os.Getenv("OWNER_ID"), 10, 64)
	tg, err := hex.DecodeString(os.Getenv("TG_PUBLIC_KEY"))
	if len(tg) == 0 { // Telegram's production key
		tg, err = hex.DecodeString("e7bf03a2fa4602af4580703d88dda5bb59f32ed8b02a56c187fe7d34caed242d")
	}
	if err != nil || len(tg) != ed25519.PublicKeySize || owner == 0 {
		log.Fatal("set OWNER_ID, BOT_ID, PC_KEYS")
	}
	h := &hub{keys: map[string][]byte{}, botID: os.Getenv("BOT_ID"), owner: owner, tg: tg,
		control: map[string]*websocket.Conn{}, waiting: map[string]waiter{}, open: map[*websocket.Conn]string{}}
	for _, part := range strings.Split(os.Getenv("PC_KEYS"), ",") {
		name, sum, _ := strings.Cut(part, ":")
		b, err := hex.DecodeString(sum)
		if err != nil || len(b) != sha256.Size {
			log.Fatal("PC_KEYS is name:sha256hex,...")
		}
		h.keys[name] = b
	}
	static, _ := fs.Sub(web, "web")
	mux := http.NewServeMux()
	mux.HandleFunc("GET /healthz", func(w http.ResponseWriter, _ *http.Request) { w.Write([]byte("ok")) })
	mux.HandleFunc("GET /ws/pc", h.pcControl)
	mux.HandleFunc("GET /ws/pc/data", h.pcData)
	mux.HandleFunc("GET /ws/app", h.app)
	mux.Handle("GET /", headers(http.FileServerFS(static)))
	addr := os.Getenv("LISTEN")
	if addr == "" {
		addr = ":8080"
	}
	srv := &http.Server{Addr: addr, Handler: mux, ReadHeaderTimeout: 10 * time.Second, MaxHeaderBytes: 16 << 10}
	stop, cancel := signal.NotifyContext(context.Background(), syscall.SIGTERM, os.Interrupt)
	defer cancel()
	go func() {
		<-stop.Done()
		h.closeAll("", websocket.StatusServiceRestart, "restart")
		sctx, c := context.WithTimeout(context.Background(), 5*time.Second)
		defer c()
		srv.Shutdown(sctx)
	}()
	log.Printf("listening on %s", addr)
	if err := srv.ListenAndServe(); err != http.ErrServerClosed {
		log.Fatal(err)
	}
	time.Sleep(500 * time.Millisecond) // let the close frames leave
}
