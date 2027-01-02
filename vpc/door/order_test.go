package main

import (
	"context"
	"crypto/tls"
	"errors"
	"io"
	"net"
	"net/http"
	"os"
	"path/filepath"
	"strings"
	"sync"
	"sync/atomic"
	"testing"
	"testing/synctest"
	"time"
)

// When the door asks Let's Encrypt and how long it waits for an answer, both in fake time, and what it keeps.

// asked answers every request to Let's Encrypt in place of the network, which does not run in fake time.
type asked func(*http.Request) (*http.Response, error)

func (a asked) RoundTrip(r *http.Request) (*http.Response, error) { return a(r) }

func (a asked) instead(t *testing.T) {
	network := http.DefaultTransport
	http.DefaultTransport = a
	t.Cleanup(func() { http.DefaultTransport = network })
}

// The server is away for an hour just when a certificate is needed. Let's Encrypt could not look at this PC then, and allows few failures: it is not asked
// before a link stands again, and then at once.
func TestNoOrderWhileNoLinkStands(t *testing.T) {
	synctest.Test(t, func(t *testing.T) {
		start := time.Now()
		var mu sync.Mutex
		var at []time.Duration
		asked(func(*http.Request) (*http.Response, error) {
			mu.Lock()
			defer mu.Unlock()
			at = append(at, time.Since(start))
			return nil, errors.New("no way")
		}).instead(t)
		var linked atomic.Bool
		linked.Store(true)
		ctx, cancel := context.WithCancel(t.Context())
		defer cancel()
		go newCerts(&config{Host: mercy, certDir: t.TempDir()}).keep(ctx, linked.Load)
		time.Sleep(5 * time.Second) // the first try has failed, the next one is due after 15 seconds
		linked.Store(false)
		time.Sleep(time.Hour)
		linked.Store(true)
		time.Sleep(2 * time.Second)
		mu.Lock()
		defer mu.Unlock()
		if len(at) != 2 || at[0] != 0 || at[1] < time.Hour {
			t.Errorf("Let's Encrypt was asked after %v", at)
		}
	})
}

// While a certificate is renewed, visitors keep getting the old one. The proof would only give their browsers a fright.
func TestWhoGetsTheProof(t *testing.T) {
	c, old, proof := &certs{host: mercy}, &tls.Certificate{}, &tls.Certificate{}
	c.cert.Store(old)
	c.proof.Store(proof)
	for _, tc := range []struct {
		speaks []string
		want   *tls.Certificate
	}{{nil, old}, {[]string{"h2", "http/1.1"}, old}, {[]string{"acme-tls/1", "h2"}, old}, {[]string{"acme-tls/1"}, proof}} {
		if got, err := c.forClient(&tls.ClientHelloInfo{ServerName: mercy, SupportedProtos: tc.speaks}); got != tc.want || err != nil {
			t.Errorf("%q: the old one %v, the proof %v, %v", tc.speaks, got == old, got == proof, err)
		}
	}
}

// The CAA entry in the DNS names the account. One whose key cannot be read just now is not replaced, and a key that the disk did not take is not used.
func TestAccountKeyStays(t *testing.T) {
	c := newCerts(&config{Host: mercy, certDir: t.TempDir()})
	os.Chmod(string(c.cache), 0o500)
	if _, err := c.account(t.Context()); err == nil {
		t.Error("a key is used that is not saved")
	}
	os.Chmod(string(c.cache), 0o700)
	first, err := c.account(t.Context())
	if err != nil {
		t.Fatal(err)
	}
	file := filepath.Join(string(c.cache), accountFile)
	os.Chmod(file, 0)
	if _, err := c.account(t.Context()); err == nil {
		t.Error("a key that cannot be read was replaced")
	}
	os.Chmod(file, 0o600)
	if again, err := c.account(t.Context()); err != nil || !again.Equal(first) {
		t.Errorf("the account is another one, %v", err)
	}
}

func TestSavingEndsWhenItWorked(t *testing.T) {
	c := newCerts(&config{Host: mercy, certDir: t.TempDir()})
	c.unsaved = []byte("a certificate")
	os.Chmod(string(c.cache), 0o500)
	if err := c.save(t.Context()); err == nil || c.unsaved == nil {
		t.Errorf("given up after %v", err)
	}
	os.Chmod(string(c.cache), 0o700)
	if err := c.save(t.Context()); err != nil || c.unsaved != nil {
		t.Errorf("still to be saved: %q, %v", c.unsaved, err)
	}
}

// A certificate of another name, as a copied folder has it, is of no use to a visitor.
func TestCertificateOfAnotherName(t *testing.T) {
	file, _ := keyAndCert(t, time.Now().Add(-day), time.Now().Add(89*day)) // for mercy
	dir := t.TempDir()
	os.WriteFile(dir+"/"+girni, file, 0o600)
	c := newCerts(&config{Host: girni, certDir: dir})
	if err := c.load(); err == nil || c.cert.Load() != nil {
		t.Errorf("it is served: %v, %v", c.cert.Load() != nil, err)
	}
}

// Another door of this PC may have written a newer one. An older one on the disk, as a full disk leaves it, does not push out what is served: it would count as
// due, and be ordered again and again.
func TestOnlyANewerCertificateIsTaken(t *testing.T) {
	dir := t.TempDir()
	older, _ := keyAndCert(t, time.Now().Add(-100*day), time.Now().Add(-10*day))
	newer, _ := keyAndCert(t, time.Now().Add(-day), time.Now().Add(89*day))
	os.WriteFile(dir+"/"+mercy, older, 0o600)
	c := newCerts(&config{Host: mercy, certDir: dir})
	for _, on := range []struct {
		disk []byte
		due  bool
	}{{older, true}, {newer, false}, {older, false}} {
		os.WriteFile(dir+"/"+mercy, on.disk, 0o600)
		if err := c.load(); err != nil || c.due(time.Now()) != on.due {
			t.Errorf("one is due: %v, not %v, %v", !on.due, on.due, err)
		}
	}
}

func TestStandingLinks(t *testing.T) {
	synctest.Test(t, func(t *testing.T) {
		f := bareFront(t)
		c, err := readConfig(newPC(t, mercy, "memory", f.cert).write(t))
		if err != nil {
			t.Fatal(err)
		}
		links := newLinks(c, func(v *visitor) { v.Conn.NetConn().Close() }, io.Discard)
		links.dial = func(context.Context) (net.Conn, error) {
			ours, theirs := memPipe()
			go f.greet(theirs)
			return ours, nil
		}
		ctx, cancel := context.WithCancel(t.Context())
		ended := make(chan struct{})
		before := links.standing()
		go func() { links.run(ctx); close(ended) }()
		time.Sleep(time.Second)
		during := links.standing()
		cancel()
		<-ended
		if after := links.standing(); before || !during || after {
			t.Errorf("a link stands: before the first one %v, with six %v, after the last one %v", before, during, after)
		}
	})
}

// The installer waits for what --account says.
func TestAccountWithoutAnAnswer(t *testing.T) {
	synctest.Test(t, func(t *testing.T) {
		asked(func(r *http.Request) (*http.Response, error) {
			<-r.Context().Done()
			return nil, r.Context().Err()
		}).instead(t)
		c := &config{Host: mercy, certDir: t.TempDir()}
		if _, err := newCerts(c).account(t.Context()); err != nil {
			t.Fatal(err)
		}
		ctx, cancel := context.WithTimeout(t.Context(), 24*time.Hour)
		defer cancel()
		start := time.Now()
		if _, err := accountURL(ctx, c); err == nil || !strings.Contains(err.Error(), "Let's Encrypt") || time.Since(start) > time.Minute {
			t.Errorf("%v after %v", err, time.Since(start))
		}
	})
}
