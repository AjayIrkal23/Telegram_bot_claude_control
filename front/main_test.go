package main

import (
	"crypto/x509"
	"encoding/base64"
	"encoding/pem"
	"maps"
	"net/http"
	"net/http/httptest"
	"strings"
	"testing"
)

// A front key looks like the output of `openssl rand -hex 32`, and PC_KEYS holds what `printf %s "$key" | sha256sum` says: the hash of its text, not of
// the 32 bytes that the text stands for.
const (
	exampleKey  = "00112233445566778899aabbccddeeff00112233445566778899aabbccddeeff"
	exampleHash = "2a8abfa8cb9906290437854193ca6bca41d4d4e26d1d454bd66a35158095e737"
)

// goodEnv is an environment as the installer writes it.
func goodEnv(t *testing.T) map[string]string {
	cert := selfSigned(t, "vpc-link")
	key, err := x509.MarshalPKCS8PrivateKey(cert.PrivateKey)
	if err != nil {
		t.Fatal(err)
	}
	b64 := func(typ string, der []byte) string {
		return base64.StdEncoding.EncodeToString(pem.EncodeToMemory(&pem.Block{Type: typ, Bytes: der}))
	}
	return map[string]string{
		"PC_KEYS":   "pc.docketrun.in=" + exampleHash + ",pc-girni.docketrun.in=" + strings.Repeat("0a", 32),
		"LINK_CERT": b64("CERTIFICATE", cert.Certificate[0]),
		"LINK_KEY":  b64("PRIVATE KEY", key),
	}
}

func TestKeyOfTheInstallerFits(t *testing.T) {
	env := goodEnv(t)
	c, err := readConfig(func(name string) string { return env[name] })
	if err != nil {
		t.Fatal(err)
	}
	b := newBench(t)
	b.front = newFront(c.keys, c.cert)
	l, answer, err := b.listen().greetFront(`{"v":1,"host":"pc.docketrun.in","key":"` + exampleKey + `"}` + "\n")
	l.Close()
	if answer != `{"ok":true}`+"\n" {
		t.Fatalf("got %q, %v", answer, err)
	}
}

func TestConfig(t *testing.T) {
	env := goodEnv(t)
	c, err := readConfig(func(name string) string { return env[name] })
	if err != nil {
		t.Fatal(err)
	}
	if len(c.keys) != 2 || c.keys[mercy][0] != 0x2a || c.keys[girni][31] != 0x0a || c.listen != ":8443" || c.health != ":8080" {
		t.Fatalf("%d keys, listens on %s and %s", len(c.keys), c.listen, c.health)
	}
	env["LISTEN"], env["HEALTH_LISTEN"] = "127.0.0.1:1", "127.0.0.1:2"
	if c, _ := readConfig(func(name string) string { return env[name] }); c.listen != "127.0.0.1:1" || c.health != "127.0.0.1:2" {
		t.Fatalf("listens on %s and %s", c.listen, c.health)
	}
}

func TestConfigRefused(t *testing.T) {
	good := goodEnv(t)
	hash := strings.Repeat("0a", 32)
	for name, change := range map[string][2]string{
		"no keys":            {"PC_KEYS", ""},
		"no hash":            {"PC_KEYS", "pc.docketrun.in"},
		"short hash":         {"PC_KEYS", "pc.docketrun.in=0a0b"},
		"no name":            {"PC_KEYS", "=" + hash},
		"comma at the end":   {"PC_KEYS", "pc.docketrun.in=" + hash + ","},
		"one PC twice":       {"PC_KEYS", "pc.docketrun.in=" + hash + ",PC.docketrun.in=" + hash},
		"no certificate":     {"LINK_CERT", ""},
		"not base64":         {"LINK_CERT", "-----BEGIN CERTIFICATE-----"},
		"key of another one": {"LINK_KEY", goodEnv(t)["LINK_KEY"]},
	} {
		t.Run(name, func(t *testing.T) {
			env := maps.Clone(good)
			env[change[0]] = change[1]
			_, err := readConfig(func(name string) string { return env[name] })
			if err == nil {
				t.Fatal("accepted")
			}
			if strings.Contains(err.Error(), hash) || strings.Contains(err.Error(), env["LINK_KEY"]) {
				t.Fatalf("the error shows a value: %v", err)
			}
		})
	}
}

func TestHealth(t *testing.T) {
	for path, want := range map[string]int{"/healthz": 200, "/": 404} {
		w := httptest.NewRecorder()
		healthServer().Handler.ServeHTTP(w, httptest.NewRequest(http.MethodGet, path, nil))
		if w.Code != want || want == 200 && w.Body.String() != "ok" {
			t.Fatalf("%s: %d %q", path, w.Code, w.Body)
		}
	}
}
