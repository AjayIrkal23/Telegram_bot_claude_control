package main

import (
	"bytes"
	"context"
	"crypto/tls"
	"io"
	"log"
	"net"
	"net/http"
	"net/http/httputil"
	"os"
	"slices"
	"strings"
	"time"
)

const (
	telegramWeb = "https://web.telegram.org"
	telegram    = telegramWeb + " https://webk.telegram.org https://weba.telegram.org" // who may show /tg/ in a frame
)

// web is everything that the door answers over HTTP (contracts 4). What is not listed there does not exist: no redirect, no list of a folder.
type web struct {
	files *os.Root
	c     *config // which pages may come in and which PCs they may call, as it is at each request
	agent *httputil.ReverseProxy
}

func newWeb(c *config, dialAgent func(context.Context) (net.Conn, error)) (*web, error) {
	files, err := os.OpenRoot(c.WebRoot)
	if err != nil {
		return nil, err
	}
	return &web{files: files, c: c, agent: agentProxy(dialAgent)}, nil
}

func (d *web) server(tlsConfig *tls.Config) *http.Server {
	tlsConfig.MinVersion = tls.VersionTLS13 // browsers have it since 2020, and the older handshake is one more thing for strangers to try
	return &http.Server{
		Handler:                      d,
		TLSConfig:                    tlsConfig,
		ReadHeaderTimeout:            10 * time.Second,
		ReadTimeout:                  30 * time.Second, // for a body that nobody wants; an upload gets more
		WriteTimeout:                 stall,
		IdleTimeout:                  60 * time.Second,
		MaxHeaderBytes:               16 << 10,
		HTTP2:                        &http.HTTP2Config{MaxConcurrentStreams: 16}, // with 100, strangers who read nothing could take 1.8 GB; the page needs a dozen
		DisableGeneralOptionsHandler: true,
		ErrorLog:                     log.New(onlyPanics{}, "", 0),
		ConnContext: func(ctx context.Context, c net.Conn) context.Context {
			return context.WithValue(ctx, connKey{}, c.(*tls.Conn).NetConn())
		},
	}
}

type connKey struct{} // the connection below the TLS of a visitor, in the context of his requests

// onlyPanics keeps mistakes of this program in the log. The other lines of net/http come from strangers who break something off, as often as they like,
// and name their addresses.
type onlyPanics struct{}

func (onlyPanics) Write(p []byte) (int, error) {
	if bytes.Contains(p, []byte("panic")) {
		log.Printf("%s", p)
	}
	return len(p), nil
}

func (d *web) ServeHTTP(w http.ResponseWriter, r *http.Request) {
	h := w.Header()
	h.Set("Strict-Transport-Security", "max-age=31536000")
	h.Set("X-Content-Type-Options", "nosniff")
	h.Set("Referrer-Policy", "no-referrer")
	w = &moving{w, http.NewResponseController(w)}

	path := r.URL.Path
	file, cache := webFile(path)
	reads := r.Method == http.MethodGet || r.Method == http.MethodHead
	switch {
	case reads && path == "/healthz":
		h.Set("Cache-Control", "no-store")
		io.WriteString(w, "ok")
	case reads && file != "":
		switch path {
		case "/":
			h.Set("Content-Security-Policy", d.c.policy("'none'"))
			h.Set("Cross-Origin-Opener-Policy", "same-origin")
		case "/tg/":
			h.Set("Content-Security-Policy", d.c.policy(telegram))
		}
		if !d.serveKept(w, r, path, cache) {
			d.serveFile(w, r, file, cache)
		}
	case r.Method == http.MethodGet && (path == "/ws/rpc" || path == "/ws/term" || path == "/ws/screen" || path == "/ws/talk"):
		d.socket(w, r, d.c.origins())
	case r.Method == http.MethodGet && path == "/ws/peer": // the agent of another of his PCs, which names the address that it calls (27.4)
		d.socket(w, r, []string{"https://" + d.c.Host})
	case reads && hasToken(path, "/dl/"): // some clients ask with HEAD first; the agent keeps the token good for it
		h.Set("Vary", "Origin")
		if allowed(r, d.c.origins()) || slices.Equal(r.Header["Origin"], []string{telegramWeb}) {
			h.Set("Access-Control-Allow-Origin", r.Header.Get("Origin"))
		}
		h.Set("Content-Security-Policy", "default-src 'none'; frame-ancestors 'none'")
		d.agent.ServeHTTP(w, r)
	case (r.Method == http.MethodPut || r.Method == http.MethodOptions) && hasToken(path, "/up/"):
		d.upload(w, r)
	default:
		notFound(w)
	}
}

func notFound(w http.ResponseWriter) { http.Error(w, "not found", http.StatusNotFound) }

// hasToken says whether the path is prefix and a token of the agent (b64u). Nothing else gets to it, no `..` and no second slash.
func hasToken(path, prefix string) bool {
	const b64u = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_"
	token, ok := strings.CutPrefix(path, prefix)
	return ok && token != "" && len(token) <= 256 && strings.Trim(token, b64u) == ""
}

// allowed says whether the page that asks is one of ours. A browser always names it for sockets and uploads.
func allowed(r *http.Request, origins []string) bool {
	origin := r.Header["Origin"]
	return len(origin) == 1 && slices.Contains(origins, origin[0])
}

func (d *web) socket(w http.ResponseWriter, r *http.Request, origins []string) {
	if !allowed(r, origins) {
		http.Error(w, "forbidden", http.StatusForbidden)
		return
	}
	upgrade := slices.ContainsFunc(strings.Split(strings.Join(r.Header["Connection"], ","), ","), func(s string) bool {
		return strings.EqualFold(strings.TrimSpace(s), "upgrade")
	})
	if !upgrade || !strings.EqualFold(r.Header.Get("Upgrade"), "websocket") { // HTTP/2 has no such headers
		http.Error(w, "this address is for WebSockets", http.StatusBadRequest)
		return
	}
	d.agent.ServeHTTP(w, r)
}

func (d *web) upload(w http.ResponseWriter, r *http.Request) {
	if !allowed(r, d.c.origins()) {
		http.Error(w, "forbidden", http.StatusForbidden)
		return
	}
	h := w.Header()
	h.Set("Access-Control-Allow-Origin", r.Header.Get("Origin"))
	h.Set("Vary", "Origin")
	if r.Method == http.MethodOptions {
		h.Set("Access-Control-Allow-Methods", "PUT")
		h.Set("Access-Control-Allow-Headers", "Content-Type, X-Offset")
		h.Set("Access-Control-Max-Age", "600")
		w.WriteHeader(http.StatusNoContent)
		return
	}
	rc := http.NewResponseController(w)
	body := &movingBody{ReadCloser: r.Body, rc: rc}
	r.Body = body
	if r.ProtoMajor == 1 { // HTTP/2 does both by itself
		rc.EnableFullDuplex() // when the agent refuses a file, the answer does not wait for the rest of it
		defer body.drop()
	}
	d.agent.ServeHTTP(w, r)
}
