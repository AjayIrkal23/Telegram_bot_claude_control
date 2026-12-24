package main

import (
	"bufio"
	"bytes"
	"crypto/ecdsa"
	"crypto/elliptic"
	"crypto/rand"
	"crypto/sha256"
	"crypto/tls"
	"crypto/x509"
	"encoding/hex"
	"encoding/json"
	"encoding/pem"
	"fmt"
	"io"
	"log"
	"math/big"
	"os"
	"os/exec"
	"path/filepath"
	"runtime/debug"
	"strings"
	"sync"
	"testing"
	"time"
)

const (
	mercy = "pc.docketrun.in"
	girni = "pc-girni.docketrun.in"
)

var programs string // the folder with vpc-door and vpc-front, built once

func TestMain(m *testing.M) {
	dir, err := os.MkdirTemp("", "vpc-door-test")
	if err != nil {
		log.Fatal(err)
	}
	programs = dir
	args := []string{"build", "-o", dir + "/"}
	if info, _ := debug.ReadBuildInfo(); strings.Contains(fmt.Sprint(info.Settings), "-race true") {
		args = append(args, "-race") // then the two programs look for races too
	}
	for _, source := range []string{".", "../../front"} {
		cmd := exec.Command("go", args...)
		cmd.Dir = source
		if out, err := cmd.CombinedOutput(); err != nil {
			log.Fatalf("%s: %v\n%s", source, err, out)
		}
	}
	code := m.Run()
	os.RemoveAll(dir)
	os.Exit(code)
}

// loud collects what a program writes; several goroutines use it.
type loud struct {
	mu  sync.Mutex
	buf bytes.Buffer
}

func (l *loud) Write(p []byte) (int, error) { l.mu.Lock(); defer l.mu.Unlock(); return l.buf.Write(p) }
func (l *loud) String() string              { l.mu.Lock(); defer l.mu.Unlock(); return l.buf.String() }

// program is a running vpc-door or vpc-front.
type program struct {
	*exec.Cmd
	stdin io.WriteCloser
	lines chan string // what it writes to stdout
	log   *loud
	ended chan struct{}
}

func start(t testing.TB, env []string, name string, args ...string) *program {
	p := &program{Cmd: exec.Command(filepath.Join(programs, name), args...), lines: make(chan string, 1000), log: &loud{}, ended: make(chan struct{})}
	p.Env = append(os.Environ(), env...)
	p.Stderr = p.log
	p.stdin, _ = p.StdinPipe()
	out, _ := p.StdoutPipe()
	if err := p.Start(); err != nil {
		t.Fatal(err)
	}
	go func() {
		for s := bufio.NewScanner(out); s.Scan(); {
			p.lines <- s.Text()
		}
		p.Wait()
		close(p.ended)
	}()
	t.Cleanup(func() {
		p.Process.Kill()
		<-p.ended
		if strings.Contains(p.log.String(), "DATA RACE") {
			t.Errorf("%s: %s", name, p.log)
		}
		if t.Failed() {
			t.Logf("%s wrote:\n%s", name, p.log)
		}
	})
	return p
}

// wantLines reads stdout until it says that n links are idle, and answers the numbers on the way.
func (p *program) wantLinks(t testing.TB, n int) (way []int) {
	t.Helper()
	for {
		select {
		case line := <-p.lines:
			var m struct{ Links *int }
			if json.Unmarshal([]byte(line), &m) != nil || m.Links == nil {
				t.Fatalf("the door wrote %q", line)
			}
			if way = append(way, *m.Links); *m.Links == n {
				return way
			}
		case <-time.After(10 * time.Second):
			t.Fatalf("no line with %d links; there were %v; log: %s", n, way, p.log)
		}
	}
}

// pc is a folder with the settings, the page and the test certificate of one PC.
type pc struct {
	name, dir string
	cert      tls.Certificate // which its visitors see
	settings  map[string]any
}

const pageScript = "console.log('the app')"

func newPC(t testing.TB, name, frontAddr string, frontCert tls.Certificate) *pc {
	p := &pc{name: name, dir: t.TempDir(), cert: selfSigned(t, name)}
	pin := sha256.Sum256(frontCert.Certificate[0])
	p.settings = map[string]any{
		"pc": "x", "host": name, "shared": false,
		"front":    map[string]string{"addr": frontAddr, "cert_sha256": hex.EncodeToString(pin[:]), "key": keyOf(name)},
		"origins":  []string{"https://" + mercy, "https://" + girni},
		"acme":     map[string]string{"email": "", "directory": "http://127.0.0.1:1/directory"},
		"web_root": p.dir + "/web", "root_socket": "/nowhere", "state_dir": p.dir + "/state",
	}
	page := map[string]any{"pc": "x", "build": "1", "pcs": []map[string]string{{"name": "mercy", "host": mercy}, {"name": "girni", "host": girni}}}
	config, _ := json.Marshal(page)
	for name, content := range map[string]string{
		"web/index.html": "<title>browser door</title>", "web/tg/index.html": "<title>Telegram door</title>",
		"web/config.json": string(config), "web/sw.js": "self", "web/manifest.webmanifest": "{}", "web/offline.html": "offline",
		"web/assets/app-1a2b.js": pageScript, "web/assets/app-1a2b.css": "a{}", "web/fonts/a.woff2": "wOF2", "web/icons/a.png": "png",
		"web/vendor/telegram-web-app.js": "tg", "web/vendor/other.js": "x", "web/assets/deep/x.svg": "<svg/>", "state/.keep": "",
	} {
		file := filepath.Join(p.dir, name)
		os.MkdirAll(filepath.Dir(file), 0o700)
		if err := os.WriteFile(file, []byte(content), 0o600); err != nil {
			t.Fatal(err)
		}
	}
	key, _ := x509.MarshalPKCS8PrivateKey(p.cert.PrivateKey)
	writePEM(t, p.dir+"/cert.pem", "CERTIFICATE", p.cert.Certificate[0])
	writePEM(t, p.dir+"/key.pem", "PRIVATE KEY", key)
	return p
}

// door starts the door of this PC as the agent does.
func (p *pc) door(t testing.TB, args ...string) *program {
	return p.run(t, append([]string{"--test-cert", p.dir + "/cert.pem", "--test-key", p.dir + "/key.pem"}, args...)...)
}

func (p *pc) run(t testing.TB, args ...string) *program {
	return start(t, []string{"VPC_TEST=1"}, "vpcdoor", append([]string{"--config", p.write(t)}, args...)...)
}

// write puts the settings into a file and answers its name.
func (p *pc) write(t testing.TB) string {
	data, _ := json.Marshal(p.settings)
	if err := os.WriteFile(p.dir+"/agent.json", data, 0o600); err != nil {
		t.Fatal(err)
	}
	return p.dir + "/agent.json"
}

func keyOf(name string) string { return fmt.Sprintf("%x", sha256.Sum256([]byte("key of "+name))) }

func writePEM(t testing.TB, file, typ string, der []byte) {
	if err := os.WriteFile(file, pem.EncodeToMemory(&pem.Block{Type: typ, Bytes: der}), 0o600); err != nil {
		t.Fatal(err)
	}
}

func selfSigned(t testing.TB, name string) tls.Certificate {
	key, err := ecdsa.GenerateKey(elliptic.P256(), rand.Reader)
	if err != nil {
		t.Fatal(err)
	}
	now := time.Now()
	template := &x509.Certificate{SerialNumber: big.NewInt(1), DNSNames: []string{name}, IsCA: true, BasicConstraintsValid: true,
		NotBefore: now.Add(-time.Hour), NotAfter: now.Add(1000 * time.Hour)}
	der, err := x509.CreateCertificate(rand.Reader, template, template, &key.PublicKey, key)
	if err != nil {
		t.Fatal(err)
	}
	leaf, _ := x509.ParseCertificate(der)
	return tls.Certificate{Certificate: [][]byte{der}, PrivateKey: key, Leaf: leaf}
}
