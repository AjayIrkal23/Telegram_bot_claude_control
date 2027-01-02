package main

// Joining of PCs (contracts 27): the join secret in the first line, why the front refuses, the files that vpc-root writes anew, and the way for peers.

import (
	"bufio"
	"crypto/tls"
	"encoding/json"
	"io"
	"net"
	"os"
	"strings"
	"sync/atomic"
	"testing"
	"time"
)

func TestTheFirstLineBringsTheJoinSecret(t *testing.T) {
	join := keyOf("the join secret")
	r := rigWith(t, func(p *pc) { p.settings["front"].(map[string]string)["join"] = join })
	if line := <-r.front.seen; !strings.Contains(line, `"join":"`+join+`"`) {
		t.Errorf("the first line is %s", line)
	}
	if strings.Contains(r.door.log.String(), join) {
		t.Errorf("the secret is in the log: %s", r.door.log)
	}
	if line := <-newRig(t).front.seen; strings.Contains(line, "join") {
		t.Errorf("without a secret the first line is %s", line)
	}
}

func TestTheFrontSaysWhyItRefuses(t *testing.T) {
	join := keyOf("the join secret")
	for answer, want := range map[string]string{
		`{"ok":false,"why":"limit"}`:           "limit",
		`{"ok":false,"why":"full"}`:            "full",
		`{"ok":false,"why":"blocked"}`:         "blocked",
		`{"ok":false,"why":"\", \"links\":9"}`: "",
	} {
		t.Run(want, func(t *testing.T) {
			front := bareFront(t)
			ln, err := net.Listen("tcp", "127.0.0.1:0")
			if err != nil {
				t.Fatal(err)
			}
			t.Cleanup(func() { ln.Close() })
			var welcome atomic.Bool
			go func() {
				for {
					conn, err := ln.Accept()
					if err != nil {
						return
					}
					go func() {
						c := tls.Server(conn, &tls.Config{Certificates: []tls.Certificate{front.cert}, NextProtos: []string{"vpc-link/1"}})
						r := bufio.NewReader(c)
						if _, err := r.ReadString('\n'); err != nil {
							c.Close()
							return
						}
						if welcome.Load() {
							io.WriteString(c, `{"ok":true}`+"\n")
							io.Copy(io.Discard, r)
							return
						}
						io.WriteString(c, answer+"\n")
						c.Close()
					}()
				}
			}()
			p := newPC(t, mercy, ln.Addr().String(), front.cert)
			p.settings["front"].(map[string]string)["join"] = join
			d := p.door(t)
			said := func(wait time.Duration) (links int, why string) {
				select {
				case line := <-d.lines:
					var m struct {
						Links int
						Why   string
					}
					if json.Unmarshal([]byte(line), &m) != nil {
						t.Fatalf("the door wrote %q", line)
					}
					return m.Links, m.Why
				case <-time.After(wait):
					return -1, ""
				}
			}
			if want == "" {
				if links, why := said(2 * time.Second); links != -1 {
					t.Errorf("a reason that nobody knows: the door wrote %d, %q", links, why)
				}
				return
			}
			if links, why := said(5 * time.Second); links != 0 || why != want {
				t.Fatalf("the door wrote %d links, why %q; log: %s", links, why, d.log)
			}
			welcome.Store(true) // the name is free again
			if links, why := said(10 * time.Second); links < 1 || why != "" {
				t.Errorf("after it was let in: %d links, why %q", links, why)
			}
			if strings.Contains(d.log.String(), join) || !strings.Contains(d.log.String(), want) {
				t.Errorf("log: %s", d.log)
			}
		})
	}
}

func TestTheFilesOfTheListAreReadAnew(t *testing.T) {
	var page, pcs, manifest string
	r := rigWith(t, func(p *pc) {
		page, pcs, manifest = p.dir+"/page.json", p.dir+"/pcs.json", p.dir+"/manifest.webmanifest"
		p.settings["page"], p.settings["pcs"], p.settings["manifest"] = page, pcs, manifest
	})
	r.agent.handle = echo
	c := r.client("h2")
	socket := func(origin string) int {
		res, _ := r.do(upgrade("/ws/rpc", origin))
		return res.StatusCode
	}
	// Nothing is written yet: web_root and the settings hold.
	if _, body := get(t, c, "GET", "/config.json"); !strings.Contains(body, girni) {
		t.Errorf("before the files: %s", body)
	}
	if got := socket("https://" + girni); got != 101 {
		t.Errorf("before the files the other page gets %d", got)
	}

	const lab = "pc-lab.docketrun.in"
	written := map[string]string{
		page:     `{"pc":"x","pcs":[{"host":"` + mercy + `"},{"host":"` + lab + `"}]}`,
		pcs:      `{"origins":["https://` + lab + `","https://` + mercy + `"]}`,
		manifest: `{"name":"lab too"}`,
	}
	for file, content := range written {
		if err := os.WriteFile(file, []byte(content), 0o600); err != nil {
			t.Fatal(err)
		}
	}
	os.WriteFile(manifest+".br", []byte("packed"), 0o600) // never sent packed
	check := func(when string) {
		t.Helper()
		res, body := get(t, c, "GET", "/config.json")
		if body != written[page] || res.Header.Get("Cache-Control") != "no-store" || res.Header.Get("Content-Type") != "application/json" {
			t.Errorf("%s: config.json %q, %v", when, body, res.Header)
		}
		res, body = get(t, c, "GET", "/manifest.webmanifest", "Accept-Encoding", "br")
		if body != written[manifest] || res.Header.Get("Content-Encoding") != "" || res.Header.Get("Content-Type") != "application/manifest+json" ||
			res.Header.Get("Cache-Control") != "no-cache" {
			t.Errorf("%s: the manifest %q, %v", when, body, res.Header)
		}
		res, _ = get(t, c, "GET", "/")
		if csp := res.Header.Get("Content-Security-Policy"); !strings.Contains(csp, "wss://"+lab) || strings.Contains(csp, girni) {
			t.Errorf("%s: the policy is %s", when, csp)
		}
		if mine, gone := socket("https://"+lab), socket("https://"+girni); mine != 101 || gone != 403 {
			t.Errorf("%s: the new page gets %d, the old one %d", when, mine, gone)
		}
	}
	check("written")

	before := len(r.door.log.String())             // what was missing at first is named already
	os.WriteFile(page, []byte(`{"pcs": [`), 0o600) // half a file
	os.WriteFile(pcs, []byte(`{"origins": []}`), 0o600)
	os.Remove(manifest)
	check("broken")
	check("still broken")
	named := func(file string) int { return strings.Count(r.door.log.String()[before:], file+" is of no use") }
	wait(t, "each broken file is named", func() bool { return named(page) > 0 && named(pcs) > 0 && named(manifest) > 0 })
	for _, file := range []string{page, pcs, manifest} {
		if n := named(file); n != 1 {
			t.Errorf("%s is named %d times: %s", file, n, r.door.log)
		}
	}
}

// The agent of another PC calls /ws/peer and names the address that it calls (contracts 27.4).
func TestThePeerWay(t *testing.T) {
	r := newRig(t)
	r.agent.handle = echo
	for name, origin := range map[string]string{"a page of another PC": "https://" + girni, "no page": "", "foreign": "https://example.org"} {
		if res, _ := r.do(upgrade("/ws/peer", origin)); res.StatusCode != 403 {
			t.Errorf("%s: %s", name, res.Status)
		}
	}
	if res, _ := r.do(upgrade("/ws/peer", ours, "X-Vpc-Addr: 10.0.0.1")); res.StatusCode != 101 {
		t.Fatalf("the own address: %s", res.Status)
	}
	asked := <-r.agent.asked
	if asked.URL.Path != "/ws/peer" || asked.Header.Get("X-Vpc-Addr") != "203.0.113.9:51234" || asked.Header.Get("Sec-Websocket-Extensions") != "" {
		t.Errorf("the agent got %s %v", asked.URL.Path, asked.Header)
	}
}
