package main

import (
	"io"
	"net/http"
	"os"
	"path"
	"strings"
	"testing"
	"time"
)

// The policies, word for word from contracts 4.
const (
	policy = "default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; media-src 'self' blob:; " +
		"font-src 'self'; connect-src 'self' https://pc.docketrun.in https://pc-girni.docketrun.in wss://pc.docketrun.in wss://pc-girni.docketrun.in; " +
		"worker-src 'self' blob:; manifest-src 'self'; base-uri 'none'; form-action 'none'; "
	browserPolicy  = policy + "frame-ancestors 'none'"
	telegramPolicy = policy + "frame-ancestors https://web.telegram.org https://webk.telegram.org https://weba.telegram.org"
)

// wantAlways checks what contracts 4 want of every answer.
func wantAlways(t testing.TB, asked string, res *http.Response) {
	t.Helper()
	h := res.Header
	for name, want := range map[string]string{
		"Strict-Transport-Security": "max-age=31536000", "X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer",
	} {
		if got := h[name]; len(got) != 1 || got[0] != want {
			t.Errorf("%s: %s, %s is %q", asked, res.Status, name, got)
		}
	}
	for _, name := range []string{"X-Frame-Options", "Server", "Location"} {
		if got, there := h[name]; there {
			t.Errorf("%s: %s, %s is %q", asked, res.Status, name, got)
		}
	}
}

func get(t *testing.T, c *http.Client, method, path string, header ...string) (*http.Response, string) {
	t.Helper()
	req, _ := http.NewRequest(method, "https://"+mercy+path, nil)
	req.URL.Opaque = "//" + mercy + path // as it stands, nothing tidied up
	for i := 0; i < len(header); i += 2 {
		req.Header.Set(header[i], header[i+1])
	}
	res, err := c.Do(req)
	if err != nil {
		t.Fatalf("%s: %v", path, err)
	}
	defer res.Body.Close()
	body, _ := io.ReadAll(res.Body)
	wantAlways(t, method+" "+path, res)
	return res, string(body)
}

func TestPages(t *testing.T) {
	c := newRig(t).client("h2")
	res, body := get(t, c, "GET", "/")
	if res.StatusCode != 200 || res.ProtoMajor != 2 || !strings.Contains(body, "browser door") {
		t.Fatalf("%s %s %q", res.Proto, res.Status, body)
	}
	if got := res.Header.Get("Content-Security-Policy"); got != browserPolicy {
		t.Errorf("/ has the policy\n%s", got)
	}
	if got := res.Header.Get("Cross-Origin-Opener-Policy"); got != "same-origin" {
		t.Errorf("/ has the opener policy %q", got)
	}
	res, body = get(t, c, "GET", "/tg/")
	if res.StatusCode != 200 || !strings.Contains(body, "Telegram door") {
		t.Fatalf("%s %q", res.Status, body)
	}
	if got := res.Header.Get("Content-Security-Policy"); got != telegramPolicy {
		t.Errorf("/tg/ has the policy\n%s", got)
	}
	if got := res.Header.Get("Cross-Origin-Opener-Policy"); got != "" { // Telegram Web shows it in a frame and talks to it
		t.Errorf("/tg/ has the opener policy %q", got)
	}
}

func TestFiles(t *testing.T) {
	r := newRig(t)
	os.Symlink("/etc/passwd", r.dir+"/web/assets/passwd.js")
	os.WriteFile(r.dir+"/secret.js", []byte("outside"), 0o600)
	c := r.client("h2")
	const hashed = "public, max-age=31536000, immutable"
	for path, want := range map[string][2]string{
		"/healthz":                    {"", "no-store"},
		"/assets/app-1a2b.js":         {"text/javascript; charset=utf-8", hashed},
		"/assets/app-1a2b.css":        {"text/css; charset=utf-8", hashed},
		"/assets/deep/x.svg":          {"image/svg+xml", hashed},
		"/fonts/a.woff2":              {"font/woff2", "no-cache"},
		"/icons/a.png":                {"image/png", "no-cache"},
		"/vendor/telegram-web-app.js": {"text/javascript; charset=utf-8", "no-cache"},
		"/config.json":                {"application/json", "no-store"},
		"/sw.js":                      {"text/javascript; charset=utf-8", "no-cache"},
		"/manifest.webmanifest":       {"application/manifest+json", "no-cache"},
		"/offline.html":               {"text/html; charset=utf-8", "no-cache"},
		"/":                           {"text/html; charset=utf-8", "no-cache"},
		"/tg/":                        {"text/html; charset=utf-8", "no-cache"},
	} {
		res, body := get(t, c, "GET", path)
		typ, cache := res.Header.Get("Content-Type"), res.Header.Get("Cache-Control")
		if res.StatusCode != 200 || body == "" || want[0] != "" && typ != want[0] || cache != want[1] {
			t.Errorf("%s: %s, %q, %q", path, res.Status, typ, cache)
		}
		if res, body := get(t, c, "HEAD", path); res.StatusCode != 200 || body != "" {
			t.Errorf("HEAD %s: %s with %d bytes", path, res.Status, len(body))
		}
	}
	if _, body := get(t, c, "GET", "/healthz"); body != "ok" {
		t.Errorf("/healthz says %q", body)
	}
	for _, path := range []string{"/index.html", "/tg", "/tg/index.html", "/tg/x", "/assets", "/assets/", "/assets/deep", "/assets/deep/", "/assets/none.js",
		"/assets/../config.json", "/assets/%2e%2e/config.json", "/assets/../../secret.js", "//assets/app-1a2b.js", "/assets//app-1a2b.js", "/assets/./app-1a2b.js",
		"/assets/passwd.js", "/assets/app-1a2b.js%00", "/vendor/other.js", "/vendor/", "/ws/", "/ws/other", "/dl/", "/up/", "/.env", "/x", "/%2f", "/ctl.sock"} {
		res, body := get(t, c, "GET", path)
		if res.StatusCode != 404 || res.Header.Get("Cache-Control") != "" || strings.Contains(body, "outside") {
			t.Errorf("%s: %s, %q", path, res.Status, res.Header.Get("Cache-Control"))
		}
	}
	for _, method := range []string{"POST", "PUT", "DELETE", "OPTIONS", "PATCH", "TRACE"} {
		if res, _ := get(t, c, method, "/"); res.StatusCode != 404 {
			t.Errorf("%s /: %s", method, res.Status)
		}
	}
	if n := len(r.agent.asked); n != 0 {
		t.Errorf("%d of these requests reached the agent", n)
	}
}

// The build leaves packed copies beside its scripts, styles and pages. The door picks one, says what it is and how long, and packs nothing itself.
func TestPackedFiles(t *testing.T) {
	r := newRig(t)
	put := func(name, what string) string {
		content := strings.Repeat(what, 20_000) // net/http finds out the length of a short answer by itself
		os.WriteFile(r.dir+"/web/"+name, []byte(content), 0o600)
		return content
	}
	br, gz, page := put("assets/app-1a2b.js.br", "br "), put("assets/app-1a2b.js.gz", "gz "), put("tg/index.html.gz", "page ")
	drawing := put("assets/deep/x.svg.br", "svg ")
	for _, name := range []string{"config.json.br", "manifest.webmanifest.br", "icons/a.png.br", "assets/none.js.br"} {
		put(name, "not this one ")
	}
	os.Mkdir(r.dir+"/web/assets/app-1a2b.css.br", 0o700)
	const script, browser = "/assets/app-1a2b.js", "gzip, deflate, br, zstd"
	clients := []*http.Client{r.client("h2"), r.client("http/1.1")}
	for _, tc := range []struct{ path, takes, coding, packed string }{
		{script, browser, "br", br},
		{script, "gzip,BR;q=0.5", "br", br},
		{script, "gzip", "gzip", gz},
		{script, "br; q=0, gzip;q=0.001", "gzip", gz},
		{script, "br;q=0.000, gzip;q=x", "", ""},
		{script, "brotli, gzip-9", "", ""},
		{script, "", "", ""},
		{"/assets/deep/x.svg", browser, "br", drawing},
		{"/tg/", browser, "gzip", page},            // has no .br
		{"/", browser, "", ""},                     // has neither
		{"/assets/app-1a2b.css", "br", "", ""},     // a folder is no copy
		{"/icons/a.png", browser, "", ""},          // is packed already
		{"/config.json", browser, "", ""},          // written by the installer, after the build
		{"/manifest.webmanifest", browser, "", ""}, // exchanged by the installer: the build packed the one of another PC
	} {
		file, cache := webFile(tc.path)
		want, header := tc.packed, []string{}
		if want == "" {
			plain, _ := os.ReadFile(r.dir + "/web/" + file)
			want = string(plain)
		}
		if tc.takes != "" {
			header = []string{"Accept-Encoding", tc.takes}
		}
		for _, c := range clients {
			res, body := get(t, c, "GET", tc.path, header...)
			h, typ, vary := res.Header, types[path.Ext(file)], "Accept-Encoding"
			if typ == "image/png" || strings.HasPrefix(typ, "application/") {
				vary = ""
			}
			if res.StatusCode != 200 || body != want || res.ContentLength != int64(len(want)) || h.Get("Content-Encoding") != tc.coding ||
				h.Get("Content-Type") != typ || h.Get("Vary") != vary || h.Get("Cache-Control") != cache {
				t.Errorf("%s %s for %q: %s, %.20q, length %d, %v", res.Proto, tc.path, tc.takes, res.Status, body, res.ContentLength, h)
			}
			if head, _ := get(t, c, "HEAD", tc.path, header...); head.ContentLength != int64(len(want)) || head.Header.Get("Content-Encoding") != tc.coding {
				t.Errorf("HEAD %s for %q: length %d, %v", tc.path, tc.takes, head.ContentLength, head.Header)
			}
		}
	}
	for _, c := range clients {
		res, _ := get(t, c, "GET", script, "Accept-Encoding", browser)
		tag := res.Header.Get("Etag")
		if res, body := get(t, c, "GET", script, "Accept-Encoding", browser, "If-None-Match", tag); res.StatusCode != 304 || body != "" {
			t.Errorf("the same copy again: %s", res.Status)
		}
		if res, body := get(t, c, "GET", script, "Accept-Encoding", "gzip", "If-None-Match", tag); res.StatusCode != 200 || body != gz {
			t.Errorf("another copy has the same tag: %s", res.Status)
		}
		if res, body := get(t, c, "GET", script, "Accept-Encoding", browser, "Range", "bytes=3-4"); res.StatusCode != 206 || body != "br" || res.ContentLength != 2 {
			t.Errorf("a part: %s %.20q, length %d", res.Status, body, res.ContentLength)
		}
		if res, _ := get(t, c, "GET", "/assets/none.js", "Accept-Encoding", browser); res.StatusCode != 404 || res.Header.Get("Content-Encoding") != "" {
			t.Errorf("a copy of nothing: %s", res.Status)
		}
		if res, body := get(t, c, "GET", "/dl/"+token, "Accept-Encoding", browser); body != "from the agent" || res.Header.Get("Content-Encoding") != "" {
			t.Errorf("a download came packed: %q", res.Header.Get("Content-Encoding"))
		}
	}
}

// After going back to an older version the browser has newer files than the PC. It still has to take the older ones.
func TestOlderFileReplacesNewerOne(t *testing.T) {
	r := newRig(t)
	c := r.client("h2")
	res, _ := get(t, c, "GET", "/")
	tag := res.Header.Get("Etag")
	if tag == "" || res.Header.Get("Last-Modified") != "" {
		t.Fatalf("Etag %q, Last-Modified %q", tag, res.Header.Get("Last-Modified"))
	}
	now := time.Now().UTC().Format(http.TimeFormat)
	if res, body := get(t, c, "GET", "/", "If-None-Match", tag, "If-Modified-Since", now); res.StatusCode != 304 || body != "" {
		t.Fatalf("the same file: %s", res.Status)
	}
	os.WriteFile(r.dir+"/web/index.html", []byte("<title>browser door, last year's</title>"), 0o600)
	os.Chtimes(r.dir+"/web/index.html", time.Unix(1e9, 0), time.Unix(1e9, 0))
	if res, body := get(t, c, "GET", "/", "If-None-Match", tag, "If-Modified-Since", now); res.StatusCode != 200 || !strings.Contains(body, "last year's") {
		t.Fatalf("the older file: %s %q", res.Status, body)
	}
}
