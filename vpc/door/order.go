package main

import (
	"context"
	"crypto/ecdsa"
	"crypto/elliptic"
	"crypto/rand"
	"crypto/tls"
	"crypto/x509"
	"encoding/pem"
	"errors"
	"fmt"
	"log"
	"net/http"
	"slices"
	"time"

	"golang.org/x/crypto/acme"
	"golang.org/x/crypto/acme/autocert"
)

// An order at Let's Encrypt (RFC 8555), and the key of the account that it is made with.

const accountFile = "acme_account+key" // the name that autocert gives it; the CAA entry names this account

var errBrokenKey = errors.New("the account key is broken")

// order gets a new certificate, checked by TLS-ALPN-01, serves it and keeps it. ordered says that Let's Encrypt was asked for one: its limits count from then.
func (c *certs) order(ctx context.Context) (ordered bool, err error) {
	ctx, cancel := context.WithTimeout(ctx, 5*time.Minute)
	defer cancel()
	now, err := timeAt(ctx, c.directory)
	if err != nil {
		return false, err
	}
	if !c.due(now) { // a clock that is ahead would use up the orders of a week, one after the other
		return false, fmt.Errorf("the clock of this PC is ahead: it says %s, Let's Encrypt says %s, and by that the certificate is not due",
			time.Now().Format(time.DateTime), now.Local().Format(time.DateTime))
	}
	key, err := c.account(ctx)
	if err != nil {
		return false, err
	}
	client := &acme.Client{Key: key, DirectoryURL: c.directory, UserAgent: "vpc-door"}
	var contact []string
	if c.email != "" {
		contact = []string{"mailto:" + c.email}
	}
	if _, err := client.Register(ctx, &acme.Account{Contact: contact}, acme.AcceptTOS); err != nil && !errors.Is(err, acme.ErrAccountAlreadyExists) {
		return false, err
	}
	c.keepAccount(ctx, string(client.KID))
	o, err := client.AuthorizeOrder(ctx, acme.DomainIDs(c.host))
	if err != nil {
		return false, err
	}
	for _, url := range o.AuthzURLs {
		if err := c.prove(ctx, client, url); err != nil {
			return true, err
		}
	}
	if o, err = client.WaitOrder(ctx, o.URI); err != nil {
		return true, err
	}
	signer, err := ecdsa.GenerateKey(elliptic.P256(), rand.Reader)
	if err != nil {
		return true, err
	}
	csr, err := x509.CreateCertificateRequest(rand.Reader, &x509.CertificateRequest{DNSNames: []string{c.host}}, signer)
	if err != nil {
		return true, err
	}
	chain, _, err := client.CreateCertFromOrder(ctx, o, csr, true)
	if err != nil {
		return true, err
	}
	return true, c.take(ctx, signer, chain)
}

// prove shows Let's Encrypt, which comes through a link, that this PC answers to its name.
func (c *certs) prove(ctx context.Context, client *acme.Client, url string) error {
	z, err := client.GetAuthorization(ctx, url)
	if err != nil || z.Status == acme.StatusValid {
		return err
	}
	i := slices.IndexFunc(z.Challenges, func(ch *acme.Challenge) bool { return ch.Type == "tls-alpn-01" })
	if i < 0 {
		return errors.New("Let's Encrypt offers no check by TLS-ALPN-01")
	}
	proof, err := client.TLSALPN01ChallengeCert(z.Challenges[i].Token, c.host)
	if err != nil {
		return err
	}
	c.proof.Store(&proof)
	defer c.proof.Store(nil)
	if _, err := client.Accept(ctx, z.Challenges[i]); err != nil {
		return err
	}
	_, err = client.WaitAuthorization(ctx, url)
	return err
}

// take serves a new certificate and writes it to the disk. A disk that takes nothing must not take away what was just ordered: keep then tries again to
// save it, because the next start of the door would order another one, and Let's Encrypt gives five a week.
func (c *certs) take(ctx context.Context, signer *ecdsa.PrivateKey, chain [][]byte) error {
	file, err := keyBlock(signer)
	if err != nil {
		return err
	}
	for _, der := range chain {
		file = append(file, pem.EncodeToMemory(&pem.Block{Type: "CERTIFICATE", Bytes: der})...)
	}
	cert, err := tls.X509KeyPair(file, file)
	if err == nil {
		err = cert.Leaf.VerifyHostname(c.host)
	}
	if err != nil {
		return err
	}
	c.cert.Store(&cert)
	c.unsaved = file
	if err := c.save(ctx); err != nil {
		log.Printf("the new certificate cannot be saved yet; until then it is served, and lost when the door ends: %v", err)
	}
	return nil
}

func (c *certs) save(ctx context.Context) error {
	err := c.cache.Put(ctx, c.host, c.unsaved)
	if err == nil {
		c.unsaved = nil
	}
	return err
}

func keyBlock(key *ecdsa.PrivateKey) ([]byte, error) {
	der, err := x509.MarshalECPrivateKey(key)
	if err != nil {
		return nil, err
	}
	return pem.EncodeToMemory(&pem.Block{Type: "EC PRIVATE KEY", Bytes: der}), nil
}

// timeAt is the time of day at Let's Encrypt, which does not depend on the clock of this PC.
func timeAt(ctx context.Context, url string) (time.Time, error) {
	req, err := http.NewRequestWithContext(ctx, http.MethodGet, url, nil)
	if err != nil {
		return time.Time{}, err
	}
	res, err := http.DefaultClient.Do(req)
	if err != nil {
		return time.Time{}, err
	}
	res.Body.Close()
	return http.ParseTime(res.Header.Get("Date"))
}

func accountKey(ctx context.Context, cache autocert.DirCache) (*ecdsa.PrivateKey, error) {
	data, err := cache.Get(ctx, accountFile)
	if err != nil {
		return nil, err
	}
	block, _ := pem.Decode(data)
	if block == nil {
		return nil, errBrokenKey
	}
	key, err := x509.ParseECPrivateKey(block.Bytes)
	if err != nil {
		return nil, fmt.Errorf("%w: %v", errBrokenKey, err)
	}
	return key, nil
}

// account is the key of the account at Let's Encrypt, made and saved before the first order. When it cannot be saved nothing is ordered: every order would
// open another account. A broken one, as a power cut leaves it, is of no use to anybody and is made anew.
func (c *certs) account(ctx context.Context) (*ecdsa.PrivateKey, error) {
	key, err := accountKey(ctx, c.cache)
	if err == nil || !errors.Is(err, autocert.ErrCacheMiss) && !errors.Is(err, errBrokenKey) {
		return key, err
	}
	if errors.Is(err, errBrokenKey) {
		log.Printf("%v; a new one is made. A CAA entry in the DNS has to name the new account: vpc-door --account", err)
	}
	if key, err = ecdsa.GenerateKey(elliptic.P256(), rand.Reader); err != nil {
		return nil, err
	}
	block, err := keyBlock(key)
	if err != nil {
		return nil, err
	}
	return key, c.cache.Put(ctx, accountFile, block)
}

// accountURL asks Let's Encrypt for the address of the account whose key lies in the folder. The CAA entry in the DNS names it.
func accountURL(ctx context.Context, c *config) (string, error) {
	key, err := accountKey(ctx, autocert.DirCache(c.certDir))
	if errors.Is(err, autocert.ErrCacheMiss) {
		return "", errors.New("there is no account yet: the door makes one with its first certificate")
	}
	if err != nil {
		return "", err
	}
	ctx, cancel := context.WithTimeout(ctx, 30*time.Second) // the installer waits for this
	defer cancel()
	account, err := (&acme.Client{Key: key, DirectoryURL: c.Acme.Directory}).GetReg(ctx, "")
	if err != nil {
		return "", fmt.Errorf("Let's Encrypt does not name the account: %w", err)
	}
	newCerts(c).keepAccount(ctx, account.URI)
	return account.URI, nil
}

// accountAddressFile holds the address of the account, which the CAA entry names. With it, looking at that entry asks Let's Encrypt nothing.
const accountAddressFile = "acme_account+url"

func (c *certs) keepAccount(ctx context.Context, url string) {
	if err := c.cache.Put(ctx, accountAddressFile, []byte(url)); err != nil {
		log.Printf("the address of the account at Let's Encrypt cannot be saved: %v", err)
	}
}

func (c *certs) accountAddress(ctx context.Context) (string, error) {
	url, err := c.cache.Get(ctx, accountAddressFile)
	return string(url), err
}
