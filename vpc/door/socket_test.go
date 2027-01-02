package main

import (
	"bufio"
	"encoding/binary"
	"io"
	"net/http"
	"slices"
	"strings"
	"testing"
	"time"
)

const ours = "https://" + mercy

func TestSocketReachesTheAgent(t *testing.T) {
	r := newRig(t)
	r.agent.handle = echo
	for _, path := range []string{"/ws/rpc", "/ws/term", "/ws/screen", "/ws/talk"} {
		v := r.visit("203.0.113.9:51234", "http/1.1")
		io.WriteString(v, upgrade(path, ours, "X-Vpc-Addr: 6.6.6.6:1", "x-vpc-addr: 6.6.6.7:1", "X-VPC-Root: yes", "X-Forwarded-For: 6.6.6.8"))
		res, err := http.ReadResponse(bufio.NewReader(v), nil)
		if err != nil || res.StatusCode != 101 || !strings.EqualFold(res.Header.Get("Upgrade"), "websocket") {
			t.Fatalf("%s: %v, %v", path, res, err)
		}
		wantAlways(t, path, res)
		if e := res.Header.Get("Sec-Websocket-Extensions"); e != "" {
			t.Errorf("compression was agreed: %q", e)
		}
		asked := <-r.agent.asked
		h := asked.Header
		if asked.URL.Path != path || !slices.Equal(h["X-Vpc-Addr"], []string{"203.0.113.9:51234"}) || !slices.Equal(h["Origin"], []string{ours}) {
			t.Errorf("the agent was asked for %s with %v", asked.URL, h)
		}
		for name := range h {
			if strings.HasPrefix(strings.ToLower(name), "x-vpc-") && name != "X-Vpc-Addr" || name == "Sec-Websocket-Extensions" || name == "X-Forwarded-For" {
				t.Errorf("%s got to the agent", name)
			}
		}
		if h.Get("Sec-Websocket-Key") == "" || h.Get("Sec-Websocket-Version") != "13" {
			t.Errorf("the handshake is not complete: %v", h)
		}
		if err := says(v, "\x81\x85\x00\x00\x00\x00hello"); err != nil { // a masked text message, as a browser sends it
			t.Error(err)
		}
		v.Close()
	}
}

func TestSocketsOfOtherPages(t *testing.T) {
	r := newRig(t)
	r.agent.handle = echo
	for name, more := range map[string]string{
		"no origin":          "X: y",
		"foreign":            "Origin: https://example.org",
		"sibling":            "Origin: https://cloud.docketrun.in",
		"longer":             "Origin: " + ours + ".example.org",
		"without TLS":        "Origin: http://" + mercy,
		"other port":         "Origin: " + ours + ":8443",
		"null":               "Origin: null",
		"empty":              "Origin: ",
		"ours and another":   "Origin: " + ours + "\r\nOrigin: https://example.org",
		"both in one header": "Origin: " + ours + ", https://example.org",
	} {
		res, _ := r.do(upgrade("/ws/rpc", "", more))
		if res.StatusCode != 403 {
			t.Errorf("%s: %s", name, res.Status)
		}
	}
	if res, _ := r.do(upgrade("/ws/talk", "https://example.org")); res.StatusCode != 403 { // the room of a PC is behind the same check
		t.Errorf("foreign page at /ws/talk: %s", res.Status)
	}
	if n := len(r.agent.asked); n != 0 {
		t.Errorf("%d of them reached the agent", n)
	}
	if res, _ := r.do(upgrade("/ws/rpc", "https://"+girni)); res.StatusCode != 101 { // the other name in origins
		t.Errorf("our other page: %s", res.Status)
	}
}

func TestSocketNeedsAWebSocket(t *testing.T) {
	r := newRig(t)
	r.agent.handle = echo
	right := upgrade("/ws/rpc", ours)
	for name, raw := range map[string]string{
		"plain GET":     "GET /ws/rpc HTTP/1.1\r\nHost: x\r\nOrigin: " + ours + "\r\n\r\n",
		"h2c":           strings.Replace(right, "Upgrade: websocket", "Upgrade: h2c", 1),
		"no Connection": strings.Replace(right, "Connection: keep-alive, Upgrade", "Connection: keep-alive", 1),
	} {
		if res, _ := r.do(raw); res.StatusCode != 400 {
			t.Errorf("%s: %s", name, res.Status)
		}
	}
	if res, _ := r.do(strings.Replace(right, "GET", "POST", 1)); res.StatusCode != 404 {
		t.Errorf("POST: %s", res.Status)
	}
	if res, _ := get(t, r.client("h2"), "GET", "/ws/rpc", "Origin", ours); res.StatusCode != 400 {
		t.Errorf("over h2: %s", res.Status)
	}
	if n := len(r.agent.asked); n != 0 {
		t.Errorf("%d of them reached the agent", n)
	}
}

// Contracts 4 and security.md 8: no way into HTTP/2 without TLS, and no WebSocket inside of HTTP/2, which some browsers would then take.
func TestNoOtherProtocols(t *testing.T) {
	r := newRig(t)
	h2c := "GET / HTTP/1.1\r\nHost: x\r\nConnection: Upgrade, HTTP2-Settings\r\nUpgrade: h2c\r\nHTTP2-Settings: AAMAAABkAAQAoAAAAAIAAAAA\r\n\r\n"
	if res, body := r.do(h2c); res.StatusCode != 200 || !strings.Contains(body, "browser door") {
		t.Errorf("h2c: %s", res.Status)
	}
	v := r.visit("203.0.113.9:51234", "h2")
	defer v.Close()
	v.SetDeadline(time.Now().Add(10 * time.Second))
	io.WriteString(v, "PRI * HTTP/2.0\r\n\r\nSM\r\n\r\n\x00\x00\x00\x04\x00\x00\x00\x00\x00") // the preface and empty SETTINGS
	head := make([]byte, 9)
	if _, err := io.ReadFull(v, head); err != nil || head[3] != 4 {
		t.Fatalf("no SETTINGS: %x, %v", head, err)
	}
	settings := make([]byte, int(head[0])<<16|int(head[1])<<8|int(head[2]))
	io.ReadFull(v, settings)
	if len(settings) < 6 {
		t.Fatalf("SETTINGS of %d bytes", len(settings))
	}
	offered := map[uint16]uint32{}
	for s := settings; len(s) >= 6; s = s[6:] {
		offered[binary.BigEndian.Uint16(s)] = binary.BigEndian.Uint32(s[2:])
	}
	if n, there := offered[8]; there { // ENABLE_CONNECT_PROTOCOL, RFC 8441
		t.Errorf("the door offers WebSockets inside of HTTP/2: %d", n)
	}
	if n := offered[3]; n != 16 { // MAX_CONCURRENT_STREAMS: each costs memory for as long as the visitor does not read
		t.Errorf("%d requests at once on one connection", n)
	}
}

func TestSocketBesideThePages(t *testing.T) {
	r := newRig(t)
	r.agent.handle = echo
	c := r.client("h2")
	v := r.visit("203.0.113.9:51234", "http/1.1")
	defer v.Close()
	io.WriteString(v, upgrade("/ws/rpc", ours))
	if res, err := http.ReadResponse(bufio.NewReader(v), nil); err != nil || res.StatusCode != 101 {
		t.Fatal(res, err)
	}
	for range 20 {
		if res, body := get(t, c, "GET", "/assets/app-1a2b.js"); res.ProtoMajor != 2 || body != pageScript {
			t.Fatalf("%s %q", res.Proto, body)
		}
		start := time.Now()
		if err := says(v, "k"); err != nil {
			t.Fatal(err)
		}
		if d := time.Since(start); d > 500*time.Millisecond {
			t.Fatalf("a key took %v", d)
		}
	}
}

// The agent says why it hangs up, for example that a message was too large, while the visitor is still sending it. He has to get those words.
func TestLastWordsOfTheAgent(t *testing.T) {
	r := newRig(t)
	words := strings.Repeat("too large ", 3000)
	r.agent.handle = func(w http.ResponseWriter, req *http.Request) {
		c, buf, _ := http.NewResponseController(w).Hijack()
		io.WriteString(c, "HTTP/1.1 101 Switching Protocols\r\nConnection: Upgrade\r\nUpgrade: websocket\r\n\r\n")
		io.ReadFull(buf, make([]byte, 10))
		io.WriteString(c, words)
		c.Close()
	}
	v := r.visit("203.0.113.9:51234", "http/1.1")
	defer v.Close()
	io.WriteString(v, upgrade("/ws/rpc", ours))
	in := bufio.NewReader(v)
	http.ReadResponse(in, nil)
	for range 50 {
		if _, err := v.Write(make([]byte, 10_000)); err != nil {
			t.Fatal("cut off while sending:", err)
		}
		time.Sleep(5 * time.Millisecond)
	}
	if got, err := io.ReadAll(in); string(got) != words || err != nil {
		t.Fatalf("%d of %d bytes, %v", len(got), len(words), err)
	}
}
