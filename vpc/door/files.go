package main

import (
	"bytes"
	"cmp"
	"fmt"
	"io/fs"
	"net/http"
	"os"
	"path"
	"strconv"
	"strings"
	"time"
)

const (
	askEachTime = "no-cache" // the browser keeps it and asks whether it is still the same
	forGood     = "public, max-age=31536000, immutable"
)

// types are named here, because Go would look them up in files of the system, which differ from PC to PC, and with `nosniff` a script of the wrong type
// does not run.
var types = map[string]string{
	".css":         "text/css; charset=utf-8",
	".html":        "text/html; charset=utf-8",
	".ico":         "image/x-icon",
	".js":          "text/javascript; charset=utf-8",
	".json":        "application/json",
	".png":         "image/png",
	".svg":         "image/svg+xml",
	".wasm":        "application/wasm",
	".webmanifest": "application/manifest+json",
	".webp":        "image/webp",
	".woff2":       "font/woff2",
}

// webFile answers which file of the web folder a path stands for and how long a browser may keep it; nothing for a path that the door does not have.
func webFile(p string) (file, cache string) {
	switch p {
	case "/":
		return "index.html", askEachTime
	case "/tg/":
		return "tg/index.html", askEachTime
	case "/config.json":
		return "config.json", "no-store"
	case "/sw.js", "/manifest.webmanifest", "/offline.html", "/vendor/telegram-web-app.js":
		return p[1:], askEachTime
	}
	if !fs.ValidPath(strings.TrimPrefix(p, "/")) { // `..`, `//` and a slash at the end
		return "", ""
	}
	switch {
	case strings.HasPrefix(p, "/assets/"): // their names hold a hash of their content
		return p[1:], forGood
	case strings.HasPrefix(p, "/fonts/"), strings.HasPrefix(p, "/icons/"):
		return p[1:], askEachTime
	}
	return "", ""
}

// serveKept sends config.json or the manifest from the file of vpc-root, never packed. It answers false for every other path, and while that file has never
// been read well: then web_root holds.
func (d *web) serveKept(w http.ResponseWriter, r *http.Request, asked, cache string) bool {
	var file *kept
	switch asked {
	case "/config.json":
		file = d.c.page
	case "/manifest.webmanifest":
		file = d.c.manifest
	}
	data, _, at := file.get()
	if data == nil {
		return false
	}
	h := w.Header()
	h.Set("Cache-Control", cache)
	h.Set("Content-Type", types[path.Ext(asked)])
	h.Set("Etag", fmt.Sprintf(`"%x-%x"`, at.UnixNano(), len(data)))
	http.ServeContent(w, r, "", time.Time{}, bytes.NewReader(data))
	return true
}

// serveFile sends a file of the page, or a copy of it that the build has packed, when the browser takes that.
func (d *web) serveFile(w http.ResponseWriter, r *http.Request, name, cache string) {
	f, info := d.open(name)
	if f == nil {
		notFound(w)
		return
	}
	defer f.Close()
	h := w.Header()
	h.Set("Cache-Control", cache)
	typ := cmp.Or(types[path.Ext(name)], "application/octet-stream")
	h.Set("Content-Type", typ)
	switch path.Ext(name) {
	case ".js", ".css", ".html", ".svg": // not the manifest: the build packs the one of the first PC, and the installer then puts another one there
		h.Set("Vary", "Accept-Encoding")
		for _, kind := range [][2]string{{"br", ".br"}, {"gzip", ".gz"}} { // the smaller one first
			if !takes(r, kind[0]) {
				continue
			}
			if packed, its := d.open(name + kind[1]); packed != nil {
				defer packed.Close()
				f, info = packed, its
				h.Set("Content-Encoding", kind[0])
				h.Set("Content-Length", strconv.FormatInt(info.Size(), 10)) // ServeContent leaves it out for a file with an encoding
				break
			}
		}
	}
	// No Last-Modified: after going back to an older version its files are older than what the browser has, and it would keep the newer ones.
	h.Set("Etag", fmt.Sprintf(`"%x-%x%s"`, info.ModTime().UnixNano(), info.Size(), h.Get("Content-Encoding")))
	http.ServeContent(w, r, "", time.Time{}, f)
}

// open opens a file of the page. What is a folder or lies outside is not there.
func (d *web) open(name string) (*os.File, fs.FileInfo) {
	f, err := d.files.Open(name)
	if err != nil {
		return nil, nil
	}
	info, err := f.Stat()
	if err != nil || !info.Mode().IsRegular() {
		f.Close()
		return nil, nil
	}
	return f, info
}

// takes says whether the browser accepts files that are packed this way; `q=0` means no (RFC 9110, 12.5.3).
func takes(r *http.Request, coding string) bool {
	for _, item := range strings.Split(strings.Join(r.Header["Accept-Encoding"], ","), ",") {
		name, weight, weighted := strings.Cut(item, ";")
		if strings.EqualFold(strings.TrimSpace(name), coding) {
			q, err := strconv.ParseFloat(strings.TrimPrefix(strings.TrimSpace(weight), "q="), 64)
			return !weighted || err == nil && q > 0
		}
	}
	return false
}
