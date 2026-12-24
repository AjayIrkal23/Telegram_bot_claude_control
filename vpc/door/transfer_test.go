package main

import (
	"bufio"
	"context"
	"fmt"
	"io"
	"net/http"
	"slices"
	"strings"
	"testing"
	"time"
)

const token = "Zm9vYmFy-_0123456789"

func TestDownload(t *testing.T) {
	r := newRig(t)
	r.agent.handle = func(w http.ResponseWriter, _ *http.Request) {
		h := w.Header()
		h.Set("Content-Disposition", "attachment; filename*=UTF-8''r%C3%A9sum%C3%A9.pdf")
		h.Set("Access-Control-Allow-Origin", "*") // the door knows better
		h.Set("Server", "Python/3.12 aiohttp/3.14.5")
		h.Set("Strict-Transport-Security", "max-age=1")
		io.WriteString(w, "the file")
	}
	for proto, header := range map[string][]string{"h2": {}, "http/1.1": {"Upgrade", "websocket", "Connection", "Upgrade"}} {
		res, body := get(t, r.client(proto), "GET", "/dl/"+token, append(header, "X-Vpc-Addr", "6.6.6.6:1")...)
		if res.StatusCode != 200 || body != "the file" || res.Header.Get("Content-Disposition") != "attachment; filename*=UTF-8''r%C3%A9sum%C3%A9.pdf" {
			t.Fatalf("%s %q %v", res.Status, body, res.Header)
		}
		if got := res.Header["Access-Control-Allow-Origin"]; got != nil {
			t.Errorf("allowed origin %q", got)
		}
		asked := <-r.agent.asked
		if asked.URL.Path != "/dl/"+token || asked.Header.Get("X-Vpc-Addr") != "203.0.113.9:51234" || asked.Header.Get("Upgrade") != "" {
			t.Errorf("the agent was asked for %s with %v", asked.URL, asked.Header)
		}
	}
}

// "Share…" reads a file into the page, also from the other PC, and Telegram Web fetches it from its own page. No other page may read one.
func TestWhoMayReadADownload(t *testing.T) {
	c := newRig(t).client("h2")
	for origin, may := range map[string]bool{
		ours: true, "https://" + girni: true, "https://web.telegram.org": true,
		"": false, "null": false, "https://example.org": false, "https://webk.telegram.org": false, "http://" + mercy: false, ours + ".example.org": false,
	} {
		var header, want []string
		if origin != "" {
			header = []string{"Origin", origin}
		}
		if may {
			want = []string{origin}
		}
		res, body := get(t, c, "GET", "/dl/"+token, header...)
		if got := res.Header["Access-Control-Allow-Origin"]; body != "from the agent" || !slices.Equal(got, want) || !slices.Equal(res.Header["Vary"], []string{"Origin"}) {
			t.Errorf("for %q: allowed %q, Vary %q, %q", origin, got, res.Header["Vary"], body)
		}
	}
}

// A page that somebody else wrote and he downloads must never run as a page of ours: it could use the key of his device.
func TestDownloadIsNeverShown(t *testing.T) {
	r := newRig(t)
	r.agent.handle = func(w http.ResponseWriter, _ *http.Request) {
		w.Header().Set("Content-Type", "text/html")
		w.Header().Set("Content-Disposition", "inline")
		io.WriteString(w, "<script>steal()</script>")
	}
	res, _ := get(t, r.client("h2"), "GET", "/dl/"+token)
	if d := res.Header.Get("Content-Disposition"); d != "attachment" {
		t.Errorf("Content-Disposition %q", d)
	}
	if p := res.Header.Get("Content-Security-Policy"); p != "default-src 'none'; frame-ancestors 'none'" {
		t.Errorf("Content-Security-Policy %q", p)
	}
	<-r.agent.asked
	// What the agent says instead of a file is for his eyes. A client may ask with HEAD first, and the agent has to see that it is one.
	r.agent.handle = func(w http.ResponseWriter, _ *http.Request) { http.Error(w, "this link is over", http.StatusNotFound) }
	if res, _ := get(t, r.client("h2"), "HEAD", "/dl/"+token); res.StatusCode != 404 || res.Header.Get("Content-Disposition") != "" {
		t.Errorf("a link that is over: %s, %q", res.Status, res.Header.Get("Content-Disposition"))
	}
	if asked := <-r.agent.asked; asked.Method != "HEAD" {
		t.Errorf("the agent got a %s", asked.Method)
	}
}

// A zip is written while it is sent: its beginning has to arrive at once, and when it breaks off, the browser has to see that and not take it for whole.
func TestDownloadComesInPieces(t *testing.T) {
	r := newRig(t)
	next := make(chan bool)
	r.agent.handle = func(w http.ResponseWriter, _ *http.Request) {
		io.WriteString(w, "beginning")
		w.(http.Flusher).Flush()
		if whole := <-next; !whole {
			panic(http.ErrAbortHandler)
		}
		io.WriteString(w, " and end")
	}
	for _, proto := range []string{"h2", "http/1.1"} {
		for _, whole := range []bool{true, false} {
			res, err := r.client(proto).Get(ours + "/dl/" + token)
			if err != nil {
				t.Fatal(err)
			}
			if _, err := io.ReadFull(res.Body, make([]byte, len("beginning"))); err != nil {
				t.Fatal(err)
			}
			next <- whole
			rest, err := io.ReadAll(res.Body)
			if whole && (string(rest) != " and end" || err != nil) || !whole && err == nil {
				t.Errorf("%s, whole %v: %q, %v", proto, whole, rest, err)
			}
			res.Body.Close()
		}
	}
}

// Strangers can ask for files too, as often as they like. Only 32 such questions wait at the agent, and a socket gets past them. What is answered makes room,
// also while the file is still on its way.
func TestQuestionsToTheAgentWait(t *testing.T) {
	r := newRig(t)
	answer := make(chan struct{})
	r.agent.handle = func(w http.ResponseWriter, req *http.Request) {
		if strings.HasPrefix(req.URL.Path, "/ws/") {
			echo(w, req)
			return
		}
		<-answer
		w.(http.Flusher).Flush()
		<-req.Context().Done()
	}
	c := r.client("h2")
	files := make(chan *http.Response, 50)
	for range cap(files) {
		go func() {
			res, err := c.Get(ours + "/dl/" + token)
			if err != nil {
				t.Error(err)
			}
			files <- res
		}()
	}
	wait(t, "the first questions arrive", func() bool { return len(r.agent.asked) >= 32 })
	time.Sleep(300 * time.Millisecond)
	if n := len(r.agent.asked); n != 32 {
		t.Errorf("%d questions at once", n)
	}
	v := r.visit("203.0.113.9:1", "http/1.1")
	v.SetDeadline(time.Now().Add(5 * time.Second))
	io.WriteString(v, upgrade("/ws/rpc", ours))
	if res, err := http.ReadResponse(bufio.NewReader(v), nil); err != nil || res.StatusCode != 101 {
		t.Errorf("a socket beside them: %v, %v", res, err)
	}
	close(answer)
	wait(t, "all are answered", func() bool { return len(files) == cap(files) })
	for range cap(files) {
		if res := <-files; res != nil {
			res.Body.Close()
		}
	}
}

// Sockets have 32 places of their own, because hundreds of strangers may ask for one at the same moment. Files do not wait behind them.
func TestSocketsWaitForTheAgentToo(t *testing.T) {
	r := newRig(t)
	answer := make(chan struct{})
	r.agent.handle = func(w http.ResponseWriter, req *http.Request) {
		if strings.HasPrefix(req.URL.Path, "/ws/") {
			<-answer
			echo(w, req)
		}
	}
	for i := range 50 {
		v := r.visit(fmt.Sprintf("203.0.113.%d:1", i), "http/1.1")
		go io.WriteString(v, upgrade("/ws/rpc", ours))
	}
	wait(t, "the first questions arrive", func() bool { return len(r.agent.asked) >= 32 })
	time.Sleep(300 * time.Millisecond)
	if n := len(r.agent.asked); n != 32 {
		t.Errorf("%d questions at once", n)
	}
	if res, _ := get(t, r.client("h2"), "GET", "/dl/"+token); res.StatusCode != 200 {
		t.Errorf("a file beside them: %s", res.Status)
	}
	close(answer)
	wait(t, "all are answered", func() bool { return len(r.agent.asked) == 51 })
}

func TestWhoLeavesTheQueue(t *testing.T) {
	ctx, leave := context.WithCancel(t.Context())
	time.AfterFunc(50*time.Millisecond, leave)
	full := &queue{files: make(chan struct{})}
	req, _ := http.NewRequestWithContext(ctx, "GET", "http://agent/dl/"+token, nil)
	if _, err := full.RoundTrip(req); err != context.Canceled {
		t.Error(err)
	}
}

func TestOnlyTokensGetToTheAgent(t *testing.T) {
	r := newRig(t)
	c := r.client("h2")
	for _, path := range []string{"", "../ws/rpc", "%2e%2e/ws/rpc", "a/b", "a%2fb", "a/", "a.b", "a b", "a%20b", "a%00", "%0d%0a", "é", strings.Repeat("a", 257)} {
		for method, start := range map[string]string{"GET": "/dl/", "PUT": "/up/"} {
			if res, _ := get(t, c, method, start+path, "Origin", ours); res.StatusCode != 404 {
				t.Errorf("%s %s%s: %s", method, start, path, res.Status)
			}
		}
	}
	for _, method := range []string{"POST", "PUT", "DELETE"} {
		if res, _ := get(t, c, method, "/dl/"+token, "Origin", ours); res.StatusCode != 404 {
			t.Errorf("%s /dl/: %s", method, res.Status)
		}
	}
	if n := len(r.agent.asked); n != 0 {
		t.Errorf("%d requests reached the agent", n)
	}
}

func TestNothingSecretInTheLog(t *testing.T) {
	r := newRig(t)
	r.agent.handle = func(http.ResponseWriter, *http.Request) { panic(http.ErrAbortHandler) }
	c := r.client("h2")
	if res, body := get(t, c, "GET", "/dl/"+token); res.StatusCode != 502 || strings.Contains(body, token) {
		t.Errorf("without an answer of the agent: %s %q", res.Status, body)
	}
	get(t, c, "PUT", "/up/"+token+"?a;b", "Origin", ours)
	for _, junk := range []string{"junk", "GET / HTTP/1.1\r\n\r\n", "\x16\x03\x01\x00\x05hello"} { // strangers who do not speak TLS
		l := r.front.open("203.0.113.99:1")
		io.WriteString(l, junk)
		l.CloseWrite()
		io.Copy(io.Discard, l)
	}
	v := r.visit("203.0.113.99:1", "h2")
	io.WriteString(v, "no preface of HTTP/2 at all, but long enough")
	io.Copy(io.Discard, v)
	log := r.door.log.String()
	for _, secret := range []string{token, "203.0.113", keyOf(mercy)} {
		if strings.Contains(log, secret) {
			t.Errorf("%q stands in the log:\n%s", secret, log)
		}
	}
	if log != "" {
		t.Errorf("strangers can fill the log:\n%s", log)
	}
}
