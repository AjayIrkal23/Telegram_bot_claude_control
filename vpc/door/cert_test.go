package main

import (
	"crypto/tls"
	"fmt"
	"io"
	"os"
	"strings"
	"testing"
	"time"
)

func TestCertificateFromTheAuthority(t *testing.T) {
	f := newFrontStandIn(t)
	a := newAuthority(t, f)
	p := newPC(t, mercy, f.addr, f.cert)
	p.settings["acme"] = map[string]string{"email": "", "directory": a.URL + "/directory"}
	if out, code := finish(p.run(t, "--account")); code != 1 || out != "" {
		t.Errorf("an account before the first certificate: %q, exit code %d", out, code)
	}

	f.down.Store(true) // the authority could not look at this PC now, and allows few failures
	d := p.run(t)
	time.Sleep(time.Second)
	if n := a.count(); n != 0 {
		t.Errorf("%d orders without a link", n)
	}
	f.down.Store(false)
	healthy := func() error {
		v := tls.Client(f.open("203.0.113.9:1"), &tls.Config{ServerName: mercy, RootCAs: a.roots()})
		defer v.Close()
		io.WriteString(v, "GET /healthz HTTP/1.1\r\nHost: x\r\nConnection: close\r\n\r\n")
		if got, err := io.ReadAll(v); err != nil || !strings.HasSuffix(string(got), "ok") {
			return fmt.Errorf("%q, %w", got, err)
		}
		return nil
	}
	var err error
	for end := time.Now().Add(20 * time.Second); time.Now().Before(end); time.Sleep(200 * time.Millisecond) {
		if err = healthy(); err == nil {
			break
		}
	}
	if err != nil || a.count() != 1 {
		t.Fatalf("%v after %d orders; log: %s", err, a.count(), d.log)
	}
	// Whoever comes, there is one certificate. autocert would order a second one, with an RSA key, for a client that knows nothing older than TLS 1.3.
	for name, tc := range map[string]struct {
		config *tls.Config
		served bool
	}{
		"only TLS 1.3": {&tls.Config{ServerName: mercy, RootCAs: a.roots(), MinVersion: tls.VersionTLS13}, true},
		"only TLS 1.2": {&tls.Config{ServerName: mercy, RootCAs: a.roots(), MaxVersion: tls.VersionTLS12}, false},
		"another name": {&tls.Config{ServerName: "www." + mercy, InsecureSkipVerify: true}, false},
		"the proof":    {&tls.Config{ServerName: mercy, InsecureSkipVerify: true, NextProtos: []string{"acme-tls/1"}}, false}, // the order is over
	} {
		if err := tls.Client(f.open("203.0.113.9:1"), tc.config).Handshake(); (err == nil) != tc.served {
			t.Errorf("%s: %v", name, err)
		}
	}
	if n := a.count(); n != 1 {
		t.Errorf("%d orders", n)
	}
	if out, code := finish(p.run(t, "--account")); code != 0 || out != a.URL+"/account/1" {
		t.Errorf("--account says %q with exit code %d", out, code)
	}

	// The next start takes it from the disk, also when Let's Encrypt cannot be reached.
	d.Process.Kill()
	<-d.ended
	for len(f.idle) > 0 {
		<-f.idle
	}
	a.Close()
	d = p.run(t)
	if err := healthy(); err != nil {
		t.Errorf("after a start: %v; log: %s", err, d.log)
	}
}

// Without a certificate a visitor hears so at once. He does not wait for an order, which can take minutes, and he does not cause one.
func TestVisitorsWithoutACertificate(t *testing.T) {
	f := newFrontStandIn(t)
	a := newAuthority(t, f)
	p := newPC(t, mercy, f.addr, f.cert)
	p.settings["acme"] = map[string]string{"directory": a.URL + "/directory"}
	refused := func() {
		t.Helper()
		for _, name := range []string{mercy, "example.org", ""} {
			v := tls.Client(f.open("203.0.113.9:1"), &tls.Config{ServerName: name, InsecureSkipVerify: true})
			v.SetDeadline(time.Now().Add(5 * time.Second))
			if err := v.Handshake(); err == nil || os.IsTimeout(err) {
				t.Errorf("%q: %v", name, err)
			}
		}
	}
	a.mu.Lock() // the authority is thinking
	a.refuse = true
	d := p.run(t)
	refused()
	a.mu.Unlock()
	for end := time.Now().Add(20 * time.Second); !strings.Contains(d.log.String(), "no new certificate"); time.Sleep(100 * time.Millisecond) {
		if time.Now().After(end) {
			t.Fatalf("no word about the refusal: %s", d.log)
		}
	}
	if !strings.Contains(d.log.String(), "next try in 4m0s") { // this one counts among the five an hour
		t.Errorf("the pause after a failed check: %s", d.log)
	}
	before := a.count()
	refused()
	if n := a.count(); n != before {
		t.Errorf("visitors caused %d orders", n-before)
	}
}

// finish waits for a program that ends by itself and answers what it printed.
func finish(p *program) (string, int) {
	<-p.ended
	close(p.lines)
	var out []string
	for line := range p.lines {
		out = append(out, line)
	}
	return strings.Join(out, "\n"), p.ProcessState.ExitCode()
}
