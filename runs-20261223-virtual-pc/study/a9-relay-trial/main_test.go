// Black-box trial: starts the built binary on a loopback port and plays both the PC and the phone. Ends by itself.
package main

import (
	"context"
	"crypto/ed25519"
	"crypto/rand"
	"crypto/sha256"
	"encoding/base64"
	"encoding/hex"
	"encoding/json"
	"fmt"
	"io"
	"net"
	"net/http"
	"net/url"
	"os"
	"os/exec"
	"sort"
	"strings"
	"sync/atomic"
	"syscall"
	"testing"
	"time"

	"github.com/coder/websocket"
)

const secret, botID, owner = "test-secret-of-mercy", "1111", 4242

var (
	base    string
	priv    ed25519.PrivateKey
	relay   *exec.Cmd
	pcBytes atomic.Int64
)

func initData(user int, age time.Duration) string {
	v := url.Values{"auth_date": {fmt.Sprint(time.Now().Add(-age).Unix())}, "query_id": {"AAH"}, "user": {fmt.Sprintf(`{"id":%d,"first_name":"A"}`, user)}}
	var lines []string
	for k := range v {
		lines = append(lines, k+"="+v.Get(k))
	}
	sort.Strings(lines)
	msg := botID + ":WebAppData\n" + strings.Join(lines, "\n")
	v.Set("signature", base64.RawURLEncoding.EncodeToString(ed25519.Sign(priv, []byte(msg))))
	v.Set("hash", "00")
	return v.Encode()
}

func dial(t testing.TB, path string, h http.Header) (*websocket.Conn, *http.Response, error) {
	ctx, cancel := context.WithTimeout(context.Background(), 5*time.Second)
	defer cancel()
	return websocket.Dial(ctx, "ws://"+base+path, &websocket.DialOptions{HTTPHeader: h})
}

func fakePC(t testing.TB) *websocket.Conn {
	auth := http.Header{"Authorization": {"Bearer " + secret}}
	control, _, err := dial(t, "/ws/pc", auth)
	if err != nil {
		t.Fatal(err)
	}
	go func() {
		for {
			_, msg, err := control.Read(context.Background())
			if err != nil {
				return
			}
			var open struct{ Open, Channel string }
			json.Unmarshal(msg, &open)
			go func() {
				d, _, err := dial(t, "/ws/pc/data", auth)
				if err != nil {
					return
				}
				d.SetReadLimit(1 << 20)
				ctx := context.Background()
				d.Write(ctx, websocket.MessageText, []byte(open.Open))
				d.Read(ctx) // the phone's hello, with initData
				if open.Channel == "echo" {
					for {
						typ, m, err := d.Read(ctx)
						if err != nil {
							return
						}
						d.Write(ctx, typ, m)
					}
				}
				frame := make([]byte, 100<<10) // "flood": 100 KiB frames as fast as the path takes them
				for i := 0; i < 2000; i++ {
					if d.Write(ctx, websocket.MessageBinary, frame) != nil {
						return
					}
					pcBytes.Add(int64(len(frame)))
				}
				d.Close(websocket.StatusNormalClosure, "")
			}()
		}
	}()
	time.Sleep(200 * time.Millisecond)
	return control
}

func phone(t testing.TB, data, pc, channel string) *websocket.Conn {
	c, _, err := dial(t, "/ws/app", http.Header{"Origin": {"http://" + base}})
	if err != nil {
		t.Fatal(err)
	}
	c.SetReadLimit(8 << 20)
	hello, _ := json.Marshal(map[string]string{"initData": data, "pc": pc, "channel": channel})
	c.Write(context.Background(), websocket.MessageText, hello)
	return c
}

func closeCode(c *websocket.Conn) websocket.StatusCode {
	ctx, cancel := context.WithTimeout(context.Background(), 12*time.Second)
	defer cancel()
	_, _, err := c.Read(ctx)
	return websocket.CloseStatus(err)
}

func rss() string {
	b, _ := os.ReadFile(fmt.Sprintf("/proc/%d/status", relay.Process.Pid))
	var out []string
	for _, l := range strings.Split(string(b), "\n") {
		if strings.HasPrefix(l, "VmRSS") || strings.HasPrefix(l, "VmHWM") {
			out = append(out, strings.Join(strings.Fields(l), " "))
		}
	}
	return strings.Join(out, ", ")
}

func TestMain(m *testing.M) {
	pub, key, _ := ed25519.GenerateKey(rand.Reader)
	priv = key
	l, _ := net.Listen("tcp", "127.0.0.1:0")
	base = l.Addr().String()
	l.Close()
	sum := sha256.Sum256([]byte(secret))
	relay = exec.Command("./relay.bin")
	relay.Env = []string{"LISTEN=" + base, "OWNER_ID=4242", "BOT_ID=" + botID, "TG_PUBLIC_KEY=" + hex.EncodeToString(pub),
		"PC_KEYS=mercy:" + hex.EncodeToString(sum[:]) + ",girni:" + strings.Repeat("0", 64)}
	relay.Stderr = os.Stdout
	if err := relay.Start(); err != nil {
		panic(err)
	}
	time.Sleep(300 * time.Millisecond)
	code := m.Run()
	relay.Process.Kill()
	relay.Wait()
	os.Exit(code)
}

func TestRefusals(t *testing.T) {
	_, res, err := dial(t, "/ws/pc", http.Header{"Authorization": {"Bearer wrong"}})
	t.Log("wrong PC secret:", res.StatusCode, err != nil)
	_, res, err = dial(t, "/ws/app", http.Header{"Origin": {"https://evil.example"}})
	t.Log("foreign Origin on /ws/app:", res.StatusCode, err != nil)
	t.Log("other Telegram user:", closeCode(phone(t, initData(7, 0), "mercy", "echo")))
	t.Log("initData two days old:", closeCode(phone(t, initData(owner, 48*time.Hour), "mercy", "echo")))
	t.Log("changed field:", closeCode(phone(t, strings.Replace(initData(owner, 0), "AAH", "AAB", 1), "mercy", "echo")))
	t.Log("PC not connected:", closeCode(phone(t, initData(owner, 0), "mercy", "echo")))
	r, _ := http.Get("http://" + base + "/")
	body, _ := io.ReadAll(r.Body)
	t.Log("GET /:", r.StatusCode, len(body), "bytes; X-Frame-Options:", r.Header.Get("X-Frame-Options") == "", "(absent)")
	t.Log("CSP:", r.Header.Get("Content-Security-Policy"))
}

func TestEchoPresenceAndRestart(t *testing.T) {
	control := fakePC(t)
	p := phone(t, initData(owner, 0), "mercy", "presence")
	_, msg, _ := p.Read(context.Background())
	t.Log("presence:", string(msg))
	c := phone(t, initData(owner, 0), "mercy", "echo")
	var total time.Duration
	for i := 0; i < 200; i++ {
		start := time.Now()
		c.Write(context.Background(), websocket.MessageText, []byte("k"))
		if _, _, err := c.Read(context.Background()); err != nil {
			t.Fatal(err)
		}
		total += time.Since(start)
	}
	t.Log("echo through relay on loopback, mean of 200:", total/200)
	control.Close(websocket.StatusNormalClosure, "")
	t.Log("phone close code when the PC's control socket goes:", closeCode(c))
}

func TestSlowPhone(t *testing.T) {
	defer fakePC(t).CloseNow()
	for _, slow := range []time.Duration{0, 20 * time.Millisecond} {
		pcBytes.Store(0)
		before := rss()
		c := phone(t, initData(owner, 0), "mercy", "flood")
		var got, maxLag int64
		start := time.Now()
		for {
			_, m, err := c.Read(context.Background())
			if err != nil {
				break
			}
			got += int64(len(m))
			time.Sleep(slow)
			if lag := pcBytes.Load() - got; lag > maxLag {
				maxLag = lag
			}
			if slow > 0 && time.Since(start) > 6*time.Second {
				break
			}
		}
		sec := time.Since(start).Seconds()
		t.Logf("phone delay %v per frame: %.0f MiB in %.1f s = %.0f Mbit/s; most bytes underway PC->phone %.1f MiB; relay before [%s] after [%s]",
			slow, float64(got)/(1<<20), sec, float64(got)*8/1e6/sec, float64(maxLag)/(1<<20), before, rss())
		c.CloseNow()
	}
}

func TestSigterm(t *testing.T) {
	defer fakePC(t).CloseNow()
	c := phone(t, initData(owner, 0), "mercy", "echo")
	time.Sleep(300 * time.Millisecond)
	relay.Process.Signal(syscall.SIGTERM)
	start := time.Now()
	t.Log("phone close code on SIGTERM:", closeCode(c), "after", time.Since(start).Round(time.Millisecond))
}
