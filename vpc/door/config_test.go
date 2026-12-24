package main

import (
	"fmt"
	"os"
	"slices"
	"strings"
	"testing"
)

func TestSettings(t *testing.T) {
	p := newPC(t, girni, "127.0.0.1:1", selfSigned(t, "vpc-link"))
	t.Setenv("HOME", "/home/x")
	t.Setenv("XDG_RUNTIME_DIR", "/run/user/7")
	t.Setenv("VPC_TEST", "1")
	c, err := readConfig(p.write(t))
	if err != nil || c.Host != girni || !slices.Equal(c.hosts, []string{mercy, girni}) || len(c.pin) != 32 {
		t.Fatalf("%v, %v", c, err)
	}
	if c.certDir != p.dir+"/state/certs" || c.agentSocket != p.dir+"/state/agent.sock" {
		t.Errorf("in a test: %s, %s", c.certDir, c.agentSocket)
	}
	t.Setenv("VPC_TEST", "") // an installed program never takes its folders from the settings
	if c, _ := readConfig(p.write(t)); c.certDir != "/home/x/.local/state/vpc/certs" || c.agentSocket != "/run/user/7/vpc/agent.sock" {
		t.Errorf("installed: %s, %s", c.certDir, c.agentSocket)
	}
	t.Setenv("XDG_RUNTIME_DIR", "")
	if c, _ := readConfig(p.write(t)); c.agentSocket != fmt.Sprintf("/run/user/%d/vpc/agent.sock", os.Getuid()) {
		t.Errorf("without XDG_RUNTIME_DIR: %s", c.agentSocket)
	}
}

func TestBrokenSettings(t *testing.T) {
	cert := selfSigned(t, "vpc-link")
	change := func(front string, value any) func(p *pc) {
		return func(p *pc) { p.settings["front"].(map[string]string)[front] = value.(string) }
	}
	set := func(name string, value any) func(p *pc) { return func(p *pc) { p.settings[name] = value } }
	page := func(content string) func(p *pc) {
		return func(p *pc) { os.WriteFile(p.dir+"/web/config.json", []byte(content), 0o600) }
	}
	for name, breaks := range map[string]func(p *pc){
		"no host":                set("host", ""),
		"a host that is a path":  set("host", "../x"),
		"no origins":             set("origins", []string{}),
		"no web_root":            set("web_root", ""),
		"another web_root":       set("web_root", "/nowhere"),
		"no address":             change("addr", ""),
		"no key":                 change("key", ""),
		"no pin":                 change("cert_sha256", ""),
		"a short pin":            change("cert_sha256", "0a0b"),
		"a pin that is no hex":   change("cert_sha256", strings.Repeat("x", 64)),
		"front is a text":        set("front", keyOf(mercy)),
		"the page has no PCs":    page(`{"pcs": []}`),
		"the page is no JSON":    page("x"),
		"a PC with a policy":     page(`{"pcs": [{"host": "pc.docketrun.in; script-src *"}]}`),
		"a PC with a line break": page(`{"pcs": [{"host": "pc.docketrun.in\nX: y"}]}`),
	} {
		t.Run(name, func(t *testing.T) {
			p := newPC(t, mercy, "127.0.0.1:1", cert)
			breaks(p)
			if _, err := readConfig(p.write(t)); err == nil || strings.Contains(err.Error(), keyOf(mercy)) {
				t.Errorf("error %v", err)
			}
		})
	}
	d := start(t, nil, "vpcdoor", "--config", "/nowhere/agent.json")
	if _, code := finish(d); code != 1 || !strings.Contains(d.log.String(), "/nowhere/agent.json") {
		t.Errorf("exit code %d, log %q", code, d.log)
	}
}
