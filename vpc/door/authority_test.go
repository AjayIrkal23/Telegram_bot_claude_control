package main

import (
	"bytes"
	"crypto/ecdsa"
	"crypto/rand"
	"crypto/sha256"
	"crypto/tls"
	"crypto/x509"
	"encoding/base64"
	"encoding/json"
	"encoding/pem"
	"errors"
	"fmt"
	"math/big"
	"net/http"
	"net/http/httptest"
	"strings"
	"sync"
	"testing"
	"time"
)

// authority is a small Let's Encrypt (RFC 8555) for one account and one name. It checks the name as the real one does: it visits the PC through the front
// and speaks only acme-tls/1 (RFC 8737). It believes every signature, which is a matter between the acme package and the real one.
type authority struct {
	*httptest.Server
	front  *frontStandIn
	cert   tls.Certificate
	refuse bool          // as with a CAA entry that names another account
	behind time.Duration // its time is this much behind the clock of the PC

	mu     sync.Mutex
	thumb  string // of the account key, empty while there is no account
	orders int
	status string // of the only order
	issued []byte
}

func newAuthority(t testing.TB, f *frontStandIn) *authority {
	a := &authority{front: f, cert: selfSigned(t, "test authority")}
	a.Server = httptest.NewServer(a)
	t.Cleanup(a.Close)
	return a
}

func (a *authority) roots() *x509.CertPool {
	p := x509.NewCertPool()
	p.AddCert(a.cert.Leaf)
	return p
}

func (a *authority) count() int { a.mu.Lock(); defer a.mu.Unlock(); return a.orders }

func (a *authority) ServeHTTP(w http.ResponseWriter, r *http.Request) {
	a.mu.Lock()
	defer a.mu.Unlock()
	w.Header().Set("Replay-Nonce", fmt.Sprint("n", time.Now().UnixNano()))
	w.Header().Set("Date", time.Now().Add(-a.behind).UTC().Format(http.TimeFormat))
	var jws struct{ Protected, Payload string }
	json.NewDecoder(r.Body).Decode(&jws)
	header, _ := base64.RawURLEncoding.DecodeString(jws.Protected)
	payload, _ := base64.RawURLEncoding.DecodeString(jws.Payload)
	answer := func(code int, v any) { w.WriteHeader(code); json.NewEncoder(w).Encode(v) }
	order := map[string]any{"status": a.status, "authorizations": []string{a.URL + "/authz"}, "finalize": a.URL + "/finalize", "certificate": a.URL + "/cert"}
	challenge := map[string]any{"type": "tls-alpn-01", "url": a.URL + "/challenge", "token": "the-token", "status": "pending"}

	switch r.URL.Path {
	case "/directory":
		answer(200, map[string]any{"newNonce": a.URL + "/nonce", "newAccount": a.URL + "/account", "newOrder": a.URL + "/new-order",
			"meta": map[string]string{"termsOfService": a.URL + "/terms"}})
	case "/nonce":
	case "/account":
		w.Header().Set("Location", a.URL+"/account/1")
		if strings.Contains(string(payload), "onlyReturnExisting") || a.thumb != "" {
			answer(200, map[string]string{"status": "valid"})
			return
		}
		var h struct{ JWK struct{ Crv, X, Y string } }
		json.Unmarshal(header, &h)
		sum := sha256.Sum256(fmt.Appendf(nil, `{"crv":%q,"kty":"EC","x":%q,"y":%q}`, h.JWK.Crv, h.JWK.X, h.JWK.Y))
		a.thumb = base64.RawURLEncoding.EncodeToString(sum[:])
		answer(201, map[string]string{"status": "valid"})
	case "/new-order":
		a.orders++
		a.status = "pending"
		order["status"] = a.status
		w.Header().Set("Location", a.URL+"/order")
		answer(201, order)
	case "/order":
		answer(200, order)
	case "/authz":
		status := map[string]string{"ready": "valid", "valid": "valid"}[a.status]
		if status == "" {
			status = a.status
		}
		answer(200, map[string]any{"status": status, "identifier": map[string]string{"type": "dns", "value": mercy}, "challenges": []any{challenge}})
	case "/challenge":
		a.status = "ready"
		if err := a.visit(sha256.Sum256([]byte("the-token." + a.thumb))); err != nil || a.refuse {
			a.status = "invalid"
		}
		answer(200, challenge)
	case "/finalize":
		var f struct{ CSR string }
		json.Unmarshal(payload, &f)
		der, _ := base64.RawURLEncoding.DecodeString(f.CSR)
		a.issue(der)
		a.status = "valid"
		order["status"] = a.status
		answer(200, order)
	case "/cert":
		pem.Encode(w, &pem.Block{Type: "CERTIFICATE", Bytes: a.issued})
		pem.Encode(w, &pem.Block{Type: "CERTIFICATE", Bytes: a.cert.Certificate[0]})
	default:
		answer(404, nil)
	}
}

// visit looks for the proof in the certificate that the PC shows for acme-tls/1.
func (a *authority) visit(want [32]byte) error {
	c := tls.Client(a.front.open("23.178.112.1:443"), &tls.Config{ServerName: mercy, NextProtos: []string{"acme-tls/1"}, InsecureSkipVerify: true})
	defer c.Close()
	if err := c.Handshake(); err != nil {
		return err
	}
	for _, e := range c.ConnectionState().PeerCertificates[0].Extensions {
		if e.Id.String() == "1.3.6.1.5.5.7.1.31" && bytes.Equal(e.Value, append([]byte{4, 32}, want[:]...)) {
			return nil
		}
	}
	return errors.New("no proof")
}

func (a *authority) issue(csr []byte) {
	req, err := x509.ParseCertificateRequest(csr)
	if err != nil {
		return
	}
	now := time.Now()
	template := &x509.Certificate{SerialNumber: big.NewInt(int64(a.orders)), DNSNames: req.DNSNames, NotBefore: now.Add(-time.Hour), NotAfter: now.Add(90 * 24 * time.Hour)}
	a.issued, _ = x509.CreateCertificate(rand.Reader, template, a.cert.Leaf, req.PublicKey, a.cert.PrivateKey.(*ecdsa.PrivateKey))
}
