package main

import (
	"context"
	"crypto/tls"
	"crypto/x509"
	"encoding/pem"
	"errors"
	"log"
	"slices"
	"strings"
	"time"

	"golang.org/x/crypto/acme"
	"golang.org/x/crypto/acme/autocert"
)

// certs holds the certificate of this PC from Let's Encrypt. Only the door itself orders one, in keep; a stranger who connects never makes it do that, so
// nobody can use up the few orders that Let's Encrypt allows, or keep connections open that wait for one.
type certs struct {
	manager *autocert.Manager
	own     *tls.ClientHelloInfo // a client of today that asks for this PC
	ready   chan struct{}        // closed when there is a certificate
}

func newCerts(c *config) *certs {
	return &certs{
		manager: &autocert.Manager{
			Prompt:     autocert.AcceptTOS,
			Cache:      autocert.DirCache(c.certDir),
			HostPolicy: autocert.HostWhitelist(c.Host),
			Email:      c.Acme.Email,
			Client:     &acme.Client{DirectoryURL: c.Acme.Directory},
		},
		own: &tls.ClientHelloInfo{
			ServerName:       c.Host,
			SignatureSchemes: []tls.SignatureScheme{tls.ECDSAWithP256AndSHA256},
			SupportedCurves:  []tls.CurveID{tls.CurveP256},
			CipherSuites:     []uint16{tls.TLS_ECDHE_ECDSA_WITH_AES_128_GCM_SHA256},
		},
		ready: make(chan struct{}),
	}
}

func (c *certs) tlsConfig() *tls.Config {
	return &tls.Config{GetCertificate: c.forClient, NextProtos: []string{"h2", "http/1.1", acme.ALPNProto}}
}

// forClient answers every client with the same certificate. The check of Let's Encrypt, which speaks only acme-tls/1, gets its own one from autocert.
func (c *certs) forClient(hello *tls.ClientHelloInfo) (*tls.Certificate, error) {
	if slices.Equal(hello.SupportedProtos, []string{acme.ALPNProto}) {
		return c.manager.GetCertificate(hello)
	}
	if !strings.EqualFold(hello.ServerName, c.own.ServerName) {
		return nil, errors.New("another server name")
	}
	select {
	case <-c.ready:
		return c.manager.GetCertificate(c.own)
	case <-time.After(3 * time.Second): // after a start it has to be read from the disk first
		return nil, errors.New("there is no certificate yet")
	}
}

// keep gets the certificate, from the disk or from Let's Encrypt, and tries again until it has one; autocert then renews it by itself. Let's Encrypt looks
// at this PC through a link, so nothing is ordered before linked is closed. The pauses keep below its limit of five failed checks an hour.
func (c *certs) keep(ctx context.Context, linked <-chan struct{}) {
	if _, err := c.manager.Cache.Get(ctx, c.own.ServerName); err != nil {
		select {
		case <-linked:
		case <-ctx.Done():
			return
		}
	}
	for pause := 4 * time.Minute; ; pause = min(2*pause, time.Hour) {
		_, err := c.manager.GetCertificate(c.own)
		if err == nil {
			close(c.ready)
			return
		}
		log.Printf("no certificate, next try in %v: %v", pause, err)
		select {
		case <-time.After(pause):
		case <-ctx.Done():
			return
		}
	}
}

// accountURL asks Let's Encrypt for the address of the account whose key lies in the cache. The CAA entry in the DNS names it.
func accountURL(ctx context.Context, c *config) (string, error) {
	data, err := autocert.DirCache(c.certDir).Get(ctx, "acme_account+key") // the name that autocert gives it
	if errors.Is(err, autocert.ErrCacheMiss) {
		return "", errors.New("there is no account yet: the door makes one with its first certificate")
	}
	if err != nil {
		return "", err
	}
	block, _ := pem.Decode(data)
	if block == nil {
		return "", errors.New("the account key is broken")
	}
	key, err := x509.ParseECPrivateKey(block.Bytes)
	if err != nil {
		return "", err
	}
	account, err := (&acme.Client{Key: key, DirectoryURL: c.Acme.Directory}).GetReg(ctx, "")
	if err != nil {
		return "", err
	}
	return account.URI, nil
}
