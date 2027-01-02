package main

import (
	"crypto/sha256"
	"fmt"
	"maps"
	"strings"
	"testing"
	"time"
)

// What bounds the joined names: who is blocked, the places and visitors that they share, the line of the proxy, the settings.

func TestBlockedNames(t *testing.T) {
	b := joinable(newBench(t))
	name, key := own("lost")
	b.blocked = map[string]bool{name: true, mercy: true}
	b.listen()
	for who, tc := range map[string]struct{ host, key, join, want string }{
		"a lost joined PC":              {name, key, secret, blocked},
		"a lost given name with a join": {mercy, keyOf(mercy), secret, blocked},
		"a lost given name":             {mercy, keyOf(mercy), "", ""},
		"a wrong secret":                {name, key, "x", ""},
		"another key":                   {mercy, keyOf("x"), secret, ""},
	} {
		l, line, _ := b.bring("", tc.host, tc.key, tc.join)
		l.NetConn().Close()
		if got := strings.TrimSpace(line); got != tc.want {
			t.Errorf("%s: %q, want %q", who, got, tc.want)
		}
	}
}

func TestJoinedNamesShareTheirPlaces(t *testing.T) {
	bubble(t, func(t *testing.T, b *bench) {
		joinable(b)
		var links []*pcLink
		defer func() {
			for _, l := range links {
				l.NetConn().Close()
			}
		}()
		hold := func(pc string, n int) {
			name, key := own(pc)
			for range n {
				l, line, err := b.bring("", name, key, secret)
				if line != welcome+"\n" {
					t.Fatalf("%s: %q, %v", pc, line, err)
				}
				links = append(links, l)
				go l.waitOpen()
			}
		}
		for i := range 20 {
			hold(fmt.Sprint("crowd", i), maxIdle)
		}
		hold("latecomer", 6)
		b.link(mercy).NetConn().Close()
		time.Sleep(time.Second)
		names, idle := b.names.pools()
		total := 0
		for i, n := range idle {
			total += n
			if late, _ := own("latecomer"); names[i] == late && n != 6 {
				t.Errorf("the latecomer keeps %d links", n)
			}
		}
		if total != joinedIdle {
			t.Errorf("%d links wait for joined names", total)
		}
	})
}

func TestJoinedNamesShareTheirVisitors(t *testing.T) {
	b := joinable(newBench(t)).listen()
	name, key := own("lab")
	l, _, _ := b.bring("", name, key, secret)
	defer l.NetConn().Close()
	for range joinedMost {
		if !b.names.enter() {
			t.Fatal("refused before the share was used up")
		}
	}
	v := b.visit(name, "198.51.100.4")
	defer v.Close()
	if err := v.Handshake(); err == nil || isTimeout(err) {
		t.Errorf("one more for a joined PC: %v", err)
	}
	b.names.leave()
	if !b.names.enter() {
		t.Error("no place after one has left")
	}
}

func TestOnlyWithTheLineOfTheProxy(t *testing.T) {
	b := joinable(newBench(t))
	b.needProxy = true
	b.listen()
	l, line, err := b.bring("", mercy, keyOf(mercy), "")
	l.NetConn().Close()
	if line != "" || err == nil || isTimeout(err) {
		t.Errorf("a link without the line: %q, %v", line, err)
	}
	l, line, err = b.bring("198.51.100.1", mercy, keyOf(mercy), "")
	defer l.NetConn().Close()
	if line != welcome+"\n" {
		t.Fatalf("with the line: %q, %v", line, err)
	}
	v := b.visit(mercy, "")
	defer v.Close()
	if err := v.Handshake(); err == nil || isTimeout(err) {
		t.Errorf("a visitor without the line: %v", err)
	}
}

func TestSettingsForJoining(t *testing.T) {
	good := goodEnv(t)
	hash := fmt.Sprintf("%x", sha256.Sum256([]byte(secret)))
	good["JOIN_KEYS"], good["DOMAIN"], good["NEED_PROXY"], good["BLOCKED_HOSTS"] = hash, domain, "1", "PC-lost.docketrun.in, "
	good["PC_KEYS"] = ""
	c, err := readConfig(func(name string) string { return good[name] })
	if err != nil {
		t.Fatal(err)
	}
	f := c.front()
	if !f.names.secret(secret) || f.names.secret("x") || !f.needProxy || !f.blocked["pc-lost.docketrun.in"] || f.names.perAddress != 5 || f.names.perDay != 10 {
		t.Errorf("read as %+v", c)
	}
	good["NAMES_PER_ADDRESS"], good["NAMES_PER_DAY"] = "2", "3"
	if c, _ := readConfig(func(name string) string { return good[name] }); c.perAddress != 2 || c.perDay != 3 {
		t.Errorf("the limits read as %d, %d", c.perAddress, c.perDay)
	}
	good["NAMES_PER_ADDRESS"], good["NAMES_PER_DAY"] = "", ""
	for why, change := range map[string][2]string{
		"no keys and no join":     {"JOIN_KEYS", ""},
		"no domain":               {"DOMAIN", ""},
		"a domain of one part":    {"DOMAIN", "in"},
		"three secrets":           {"JOIN_KEYS", hash + "," + strings.Repeat("0b", 32) + "," + strings.Repeat("0c", 32)},
		"the hash of nothing":     {"JOIN_KEYS", "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"},
		"the secret, not hashed":  {"JOIN_KEYS", "my join secret"},
		"no number":               {"NAMES_PER_DAY", "0"},
		"no number for addresses": {"NAMES_PER_ADDRESS", "five"},
		"a list that is none":     {"BLOCKED_HOSTS", "pc-a.docketrun.in;pc-b.docketrun.in"},
		"yes":                     {"NEED_PROXY", "yes"},
	} {
		env := maps.Clone(good)
		env[change[0]] = change[1]
		_, err := readConfig(func(name string) string { return env[name] })
		if err == nil || len(change[1]) > 10 && strings.Contains(err.Error(), change[1]) {
			t.Errorf("%s: %v", why, err)
		}
	}
}
