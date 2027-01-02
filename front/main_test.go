package main

import (
	"bufio"
	"context"
	"crypto/tls"
	"crypto/x509"
	"encoding/base64"
	"encoding/pem"
	"errors"
	"io"
	"maps"
	"net"
	"net/http"
	"net/http/httptest"
	"os"
	"os/exec"
	"strings"
	"syscall"
	"testing"
	"time"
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
		"one PC twice":       {"PC_KEYS", "pc.docketrun.in=" + hash + ",PC.docketrun.in=" + strings.Repeat("0b", 32)},
		"address, no name":   {"PC_KEYS", "https://pc.docketrun.in=" + hash}, // no visitor and no PC would ever fit it, and nothing would say so
		"space in a name":    {"PC_KEYS", "pc.docketrun.in =" + hash},
		"one key for two":    {"PC_KEYS", "pc.docketrun.in=" + hash + ",pc-girni.docketrun.in=" + hash}, // each could pass for the other
		"no certificate":     {"LINK_CERT", ""},
		"not base64":         {"LINK_CERT", "-----BEGIN CERTIFICATE-----"},
		"key of another one": {"LINK_KEY", goodEnv(t)["LINK_KEY"]},
		// What an installer writes when making the key has failed: anybody could be that PC with an empty key, and get a certificate in its name.
		"hash of an empty key": {"PC_KEYS", "pc.docketrun.in=e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"},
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

// TestMain lets a test start the program as it is: the test binary then is vpc-front.
func TestMain(m *testing.M) {
	if os.Getenv("VPC_FRONT_IS_ME") != "" {
		main()
		return
	}
	os.Exit(m.Run())
}

// program runs the front with these settings on free ports, and answers what it prints. It is killed after half a minute at the latest.
func program(t *testing.T, env map[string]string) (*exec.Cmd, *bufio.Reader) {
	ctx, cancel := context.WithTimeout(t.Context(), 30*time.Second)
	t.Cleanup(cancel)
	cmd := exec.CommandContext(ctx, os.Args[0])
	cmd.Env = []string{"VPC_FRONT_IS_ME=1", "LISTEN=127.0.0.1:0", "HEALTH_LISTEN=127.0.0.1:0"}
	for name, value := range env {
		cmd.Env = append(cmd.Env, name+"="+value)
	}
	said, err := cmd.StderrPipe()
	if err == nil {
		err = cmd.Start()
	}
	if err != nil {
		t.Fatal(err)
	}
	t.Cleanup(func() { cancel(); cmd.Wait() })
	return cmd, bufio.NewReader(said)
}

// What Coolify and the runs of the whole app rely on: the first line names the ports, /healthz answers there, a PC gets its link, and SIGTERM ends the
// program with 0 and the link with it, so that the PC dials the front that comes next.
func TestTheProgram(t *testing.T) {
	cmd, said := program(t, goodEnv(t))
	line, err := said.ReadString('\n')
	_, ports, _ := strings.Cut(strings.TrimSpace(line), "listening on ")
	listen, health, ok := strings.Cut(ports, ", health on ")
	if err != nil || !ok {
		t.Fatalf("it began with %q, %v", line, err)
	}
	client := &http.Client{Timeout: 5 * time.Second, Transport: &http.Transport{DisableKeepAlives: true}}
	res, err := client.Get("http://" + health + "/healthz")
	if err != nil {
		t.Fatal(err)
	}
	defer res.Body.Close()
	if body, _ := io.ReadAll(res.Body); res.StatusCode != 200 || string(body) != "ok" {
		t.Fatalf("/healthz: %d %q", res.StatusCode, body)
	}
	c, err := tls.DialWithDialer(&net.Dialer{Timeout: 5 * time.Second}, "tcp", listen,
		&tls.Config{ServerName: mercy, NextProtos: []string{linkProto}, InsecureSkipVerify: true})
	if err != nil {
		t.Fatal(err)
	}
	defer c.Close()
	c.SetDeadline(time.Now().Add(5 * time.Second))
	io.WriteString(c, `{"v":1,"host":"pc.docketrun.in","key":"`+exampleKey+`"}`+"\n")
	link := bufio.NewReader(c)
	if answer, err := link.ReadString('\n'); answer != `{"ok":true}`+"\n" {
		t.Fatalf("the link got %q, %v", answer, err)
	}
	if err := cmd.Process.Signal(syscall.SIGTERM); err != nil {
		t.Fatal(err)
	}
	if got, err := link.ReadString('\n'); err == nil || isTimeout(err) {
		t.Errorf("the link goes on: %q, %v", got, err)
	}
	io.Copy(io.Discard, said)
	if err := cmd.Wait(); err != nil {
		t.Errorf("after SIGTERM: %v", err)
	}
}

func TestTheProgramRefusesWrongSettings(t *testing.T) {
	env := goodEnv(t)
	env["LINK_CERT"] = "no certificate"
	cmd, said := program(t, env)
	all, _ := io.ReadAll(said)
	var ended *exec.ExitError
	if err := cmd.Wait(); !errors.As(err, &ended) || ended.ExitCode() != 1 {
		t.Errorf("ended with %v", err)
	}
	if !strings.Contains(string(all), "LINK_CERT") || strings.Contains(string(all), env["LINK_CERT"]) || strings.Contains(string(all), env["LINK_KEY"]) {
		t.Errorf("it said %q", all)
	}
}
