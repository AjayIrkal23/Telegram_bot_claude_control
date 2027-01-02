package main

import (
	"bytes"
	"crypto/ecdsa"
	"crypto/elliptic"
	"crypto/rand"
	"crypto/tls"
	"crypto/x509"
	"encoding/pem"
	"math/big"
	"os"
	"slices"
	"strings"
	"testing"
	"time"

	"golang.org/x/crypto/acme"
)

// A certificate that lies on the disk already, a clock that is wrong, a disk that takes nothing.

const day = 24 * time.Hour

func ecBlock(der []byte) []byte {
	return pem.EncodeToMemory(&pem.Block{Type: "EC PRIVATE KEY", Bytes: der})
}

func newKey(t testing.TB) (*ecdsa.PrivateKey, []byte) {
	key, err := ecdsa.GenerateKey(elliptic.P256(), rand.Reader)
	if err != nil {
		t.Fatal(err)
	}
	der, _ := x509.MarshalECPrivateKey(key)
	return key, ecBlock(der)
}

// keyAndCert is the file of a certificate as the door and autocert keep it, and the certificate itself.
func keyAndCert(t testing.TB, notBefore, notAfter time.Time) (file, der []byte) {
	key, private := newKey(t)
	template := &x509.Certificate{SerialNumber: big.NewInt(7), DNSNames: []string{mercy}, NotBefore: notBefore, NotAfter: notAfter}
	der, err := x509.CreateCertificate(rand.Reader, template, template, &key.PublicKey, key)
	if err != nil {
		t.Fatal(err)
	}
	return append(private, pem.EncodeToMemory(&pem.Block{Type: "CERTIFICATE", Bytes: der})...), der
}

// orderingPC is a PC whose door orders its certificate from the stand-in of Let's Encrypt, with the given files in its folder already.
func orderingPC(t testing.TB, files map[string][]byte) (*frontStandIn, *authority, *pc) {
	f := newFrontStandIn(t)
	a := newAuthority(t, f)
	p := newPC(t, mercy, f.addr, f.cert)
	p.settings["acme"] = map[string]string{"directory": a.URL + "/directory"}
	if err := os.MkdirAll(p.dir+"/state/certs", 0o700); err != nil {
		t.Fatal(err)
	}
	for name, content := range files {
		if err := os.WriteFile(p.dir+"/state/certs/"+name, content, 0o600); err != nil {
			t.Fatal(err)
		}
	}
	return f, a, p
}

// shown is the certificate that a visitor gets, nil while he gets none.
func shown(f *frontStandIn) []byte {
	v := tls.Client(f.open("203.0.113.9:1"), &tls.Config{ServerName: mercy, InsecureSkipVerify: true})
	defer v.Close()
	v.SetDeadline(time.Now().Add(5 * time.Second))
	if v.Handshake() != nil {
		return nil
	}
	return v.ConnectionState().PeerCertificates[0].Raw
}

// replaced waits until a visitor gets another certificate than old.
func replaced(t *testing.T, f *frontStandIn, d *program, old []byte) {
	t.Helper()
	for end := time.Now().Add(20 * time.Second); ; time.Sleep(200 * time.Millisecond) {
		if got := shown(f); got != nil && !bytes.Equal(got, old) {
			return
		}
		if time.Now().After(end) {
			t.Fatalf("no new certificate; log: %s", d.log)
		}
	}
}

// The clock of this PC is two days behind: the certificate on its disk is "not valid yet" for it. The visitor's browser has the right time, so he gets it,
// and nothing is ordered.
func TestClockBehind(t *testing.T) {
	file, der := keyAndCert(t, time.Now().Add(2*day), time.Now().Add(92*day))
	f, a, p := orderingPC(t, map[string][]byte{mercy: file})
	d := p.run(t)
	time.Sleep(2 * time.Second)
	if got := shown(f); !bytes.Equal(got, der) || a.count() != 0 {
		t.Errorf("the one from the disk: %v, %d orders; log: %s", bytes.Equal(got, der), a.count(), d.log)
	}
}

// The clock of this PC is two months ahead: it believes that the certificate is nearly over. Let's Encrypt says what time it is, so nothing is ordered, and
// none of the few orders of a week is wasted.
func TestClockAhead(t *testing.T) {
	file, der := keyAndCert(t, time.Now().Add(-85*day), time.Now().Add(5*day))
	f, a, p := orderingPC(t, map[string][]byte{mercy: file})
	a.behind = 60 * day // of the clock of this PC
	d := p.run(t)
	time.Sleep(2 * time.Second)
	if got := shown(f); !bytes.Equal(got, der) || a.count() != 0 {
		t.Errorf("the one from the disk: %v, %d orders; log: %s", bytes.Equal(got, der), a.count(), d.log)
	}
	if !strings.Contains(d.log.String(), "clock of this PC") {
		t.Errorf("no word about the clock: %s", d.log)
	}
}

func TestOldCertificatesAreReplaced(t *testing.T) {
	for name, times := range map[string][2]time.Duration{
		"in the last third of its time": {-85 * day, 5 * day},
		"over":                          {-100 * day, -10 * day},
	} {
		t.Run(name, func(t *testing.T) {
			file, der := keyAndCert(t, time.Now().Add(times[0]), time.Now().Add(times[1]))
			f, a, p := orderingPC(t, map[string][]byte{mercy: file})
			d := p.run(t)
			replaced(t, f, d, der)
			if n := a.count(); n != 1 {
				t.Errorf("%d orders", n)
			}
		})
	}
}

// The door looks at the time of day again and again. A timer of two months would stand still while the PC sleeps.
func TestCertificateBecomesDueWhileTheDoorRuns(t *testing.T) {
	file, der := keyAndCert(t, time.Now().Add(-2*time.Second), time.Now().Add(8*time.Second))
	f, a, p := orderingPC(t, map[string][]byte{mercy: file})
	d := p.run(t)
	time.Sleep(time.Second)
	if n := a.count(); n != 0 {
		t.Fatalf("%d orders before it was due", n)
	}
	for end := time.Now().Add(25 * time.Second); a.count() == 0; time.Sleep(200 * time.Millisecond) {
		if time.Now().After(end) {
			t.Fatalf("nothing was ordered; log: %s", d.log)
		}
	}
	replaced(t, f, d, der)
}

// A power cut can leave half a file behind.
func TestBrokenFilesAreReplaced(t *testing.T) {
	good, _ := keyAndCert(t, time.Now().Add(-day), time.Now().Add(89*day))
	for name, files := range map[string]map[string][]byte{
		"half a certificate":  {mercy: good[:len(good)/2]},
		"an empty one":        {mercy: {}},
		"an empty account":    {"acme_account+key": {}},
		"an account of noise": {"acme_account+key": ecBlock([]byte("noise"))},
	} {
		t.Run(name, func(t *testing.T) {
			f, a, p := orderingPC(t, files)
			d := p.run(t)
			replaced(t, f, d, nil)
			if n := a.count(); n != 1 {
				t.Errorf("%d orders", n)
			}
		})
	}
}

// Let's Encrypt counts orders that failed. A try that ordered nothing costs nothing, and without a certificate nobody gets in.
func TestPausesBetweenTries(t *testing.T) {
	for _, tc := range []struct {
		ordered bool
		want    []time.Duration
	}{
		{true, []time.Duration{4 * time.Minute, 8 * time.Minute, 16 * time.Minute, 32 * time.Minute, time.Hour, time.Hour}},
		{false, []time.Duration{15 * time.Second, 30 * time.Second, time.Minute, 2 * time.Minute, 4 * time.Minute, 5 * time.Minute, 5 * time.Minute}},
	} {
		pause, got := soon, []time.Duration{}
		for range tc.want {
			var wait time.Duration
			wait, pause = afterFailure(pause, tc.ordered)
			got = append(got, wait)
		}
		if !slices.Equal(got, tc.want) {
			t.Errorf("ordered %v: %v", tc.ordered, got)
		}
	}
}

func TestSettingsWithoutADirectory(t *testing.T) {
	c := &config{Host: mercy, certDir: t.TempDir()}
	if got := newCerts(c).directory; got != acme.LetsEncryptURL {
		t.Errorf("certificates are ordered at %q", got)
	}
}

// The disk takes nothing more. The certificate that was just ordered is served all the same, and not ordered again and again.
func TestCertificateThatCannotBeSaved(t *testing.T) {
	old, der := keyAndCert(t, time.Now().Add(-100*day), time.Now().Add(-10*day))
	_, account := newKey(t)
	f, a, p := orderingPC(t, map[string][]byte{mercy: old, "acme_account+key": account})
	os.Chmod(p.dir+"/state/certs", 0o500)
	t.Cleanup(func() { os.Chmod(p.dir+"/state/certs", 0o700) })
	d := p.run(t)
	replaced(t, f, d, der)
	time.Sleep(time.Second)
	if n := a.count(); n != 1 {
		t.Errorf("%d orders", n)
	}
	if !strings.Contains(d.log.String(), "cannot be saved") {
		t.Errorf("no word about it: %s", d.log)
	}

	// There is room again. The next start has to find it, else it would order another one.
	os.Chmod(p.dir+"/state/certs", 0o700)
	served := shown(f)
	wait(t, "the certificate is saved", func() bool { return strings.Contains(d.log.String(), "is saved now") })
	d.Process.Kill()
	<-d.ended
	for len(f.idle) > 0 {
		<-f.idle
	}
	d = p.run(t)
	if got := shown(f); !bytes.Equal(got, served) || a.count() != 1 {
		t.Errorf("after a start: the same one %v, %d orders; log: %s", bytes.Equal(got, served), a.count(), d.log)
	}
}
