package main

import (
	"cmp"
	"context"
	"crypto/tls"
	"errors"
	"log"
	"slices"
	"strings"
	"sync/atomic"
	"time"

	"golang.org/x/crypto/acme"
	"golang.org/x/crypto/acme/autocert"
)

const (
	lookEvery  = 10 * time.Second // at the time of day: a timer of weeks would stand still while the PC sleeps
	soon       = 15 * time.Second // after a try that ordered nothing, doubling to unasked
	unasked    = 5 * time.Minute
	afterOrder = 4 * time.Minute // after an order that failed, doubling to atMost: Let's Encrypt allows five failed checks an hour
	atMost     = time.Hour
)

// certs holds the certificate of this PC from Let's Encrypt. Only the door itself orders one, in keep; a stranger who connects never makes it do that, so
// nobody can use up the few orders that Let's Encrypt allows, or keep connections open that wait for one. autocert's own manager is not used: it serves
// nothing that the clock of this PC does not believe in.
type certs struct {
	host, email, directory string
	cache                  autocert.DirCache // the folder, with the files as autocert names and writes them
	cert                   atomic.Pointer[tls.Certificate]
	proof                  atomic.Pointer[tls.Certificate] // for the check of Let's Encrypt, while an order runs
	unsaved                []byte                          // the file of a certificate that is served and that the disk did not take
	clock                  func() time.Time                // the time of day of this PC
}

func newCerts(c *config) *certs {
	s := &certs{host: c.Host, email: c.Acme.Email, directory: cmp.Or(c.Acme.Directory, acme.LetsEncryptURL), cache: autocert.DirCache(c.certDir),
		clock: func() time.Time { return time.Now().Round(0) }} // Round(0): as it is set, not Go's own count
	_ = s.load() // before the first visitor; keep says what is wrong with it
	return s
}

// rest waits for the next look, at most d. A clock that jumps by more than an hour ends the wait at once: whether the certificate is due may look different
// now, and the pause after a failure was counted by the old clock (contracts 29). ok is false when the door ends.
func (c *certs) rest(ctx context.Context, d time.Duration) (jumped, ok bool) {
	wall, start := c.clock(), time.Now()
	for left := d; ; left = d - time.Since(start) {
		select {
		case <-time.After(min(left, lookEvery)):
		case <-ctx.Done():
			return false, false
		}
		if off := c.clock().Sub(wall) - time.Since(start); off.Abs() > time.Hour {
			return true, true
		}
		if time.Since(start) >= d {
			return false, true
		}
	}
}

func (c *certs) tlsConfig() *tls.Config {
	return &tls.Config{GetCertificate: c.forClient, NextProtos: []string{"h2", "http/1.1", acme.ALPNProto}}
}

// forClient answers every client with the same certificate. The check of Let's Encrypt, which speaks only acme-tls/1, gets the proof of the order (RFC 8737).
func (c *certs) forClient(hello *tls.ClientHelloInfo) (*tls.Certificate, error) {
	if !strings.EqualFold(hello.ServerName, c.host) {
		return nil, errors.New("another server name")
	}
	cert := c.cert.Load()
	if slices.Equal(hello.SupportedProtos, []string{acme.ALPNProto}) {
		cert = c.proof.Load()
	}
	if cert == nil {
		return nil, errors.New("there is no certificate")
	}
	return cert, nil
}

// load takes the certificate from the disk, whatever the clock of this PC says: whether it is still good is for the visitor's browser to say. Another door
// of this PC may have written a newer one; an older one never replaces what is served.
func (c *certs) load() error {
	data, err := c.cache.Get(context.Background(), c.host)
	if errors.Is(err, autocert.ErrCacheMiss) {
		return nil
	}
	if err != nil {
		return err
	}
	cert, err := tls.X509KeyPair(data, data)
	if err == nil {
		err = cert.Leaf.VerifyHostname(c.host)
	}
	if err != nil {
		return err
	}
	if old := c.cert.Load(); old == nil || cert.Leaf.NotAfter.After(old.Leaf.NotAfter) {
		c.cert.Store(&cert)
	}
	return nil
}

// due says whether a certificate has to be ordered at the given time: there is none, or it is in the last third of its time.
func (c *certs) due(now time.Time) bool {
	cert := c.cert.Load()
	return cert == nil || now.After(cert.Leaf.NotAfter.Add(-cert.Leaf.NotAfter.Sub(cert.Leaf.NotBefore)/3))
}

// keep orders a certificate when this PC has none and when the one that it has runs out. Let's Encrypt looks at this PC through a link, so nothing is
// ordered while none stands: the check would fail, and the next try would come minutes later.
func (c *certs) keep(ctx context.Context, linked func() bool) {
	pause := soon
	for wait := time.Duration(0); ; {
		jumped, ok := c.rest(ctx, wait)
		if !ok {
			return
		}
		if jumped {
			pause = soon
		}
		wait = lookEvery
		if c.unsaved != nil && c.save(ctx) == nil {
			log.Print("the certificate is saved now")
		}
		broken := c.load()
		if !c.due(time.Now()) {
			pause = soon
			continue
		}
		if !linked() {
			wait = time.Second
			continue
		}
		if broken != nil {
			log.Printf("the certificate on the disk is of no use: %v", broken)
		}
		ordered, err := c.order(ctx)
		if err == nil {
			pause = soon
			continue
		}
		wait, pause = afterFailure(pause, ordered)
		log.Printf("no new certificate, next try in %v: %v", wait, err)
	}
}

// afterFailure says how long to wait after a try that failed, and what the pause after the next one is. A try that ordered nothing costs nothing and
// is repeated soon, because without a certificate nobody gets in.
func afterFailure(pause time.Duration, ordered bool) (wait, next time.Duration) {
	most := unasked
	if ordered {
		pause, most = max(pause, afterOrder), atMost
	}
	return pause, min(2*pause, most)
}
