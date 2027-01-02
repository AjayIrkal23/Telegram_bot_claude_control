package main

import (
	"bufio"
	"crypto/sha256"
	"crypto/tls"
	"fmt"
	"io"
	"strings"
	"testing"
	"time"
)

// Names of PCs that came in with the join secret (contracts 27.2).

const domain = "docketrun.in"

var (
	secret    = keyOf("the join secret")
	oldSecret = keyOf("the join secret of before")
)

// joinable lets PCs in with the join secret, as JOIN_KEYS does.
func joinable(b *bench) *bench {
	b.names = newNames([][sha256.Size]byte{sha256.Sum256([]byte(secret)), sha256.Sum256([]byte(oldSecret))}, domain, 5, 10)
	return b
}

// own is a PC that makes its key and its name itself.
func own(pc string) (name, key string) {
	key = keyOf(pc)
	return nameFor(key, domain), key
}

// bring opens a link with the given first line, as a connection from addr that Traefik passed on.
func (b *bench) bring(addr, host, key, join string) (*pcLink, string, error) {
	conn := b.dial()
	if addr != "" {
		io.WriteString(conn, "PROXY TCP4 "+addr+" 172.18.0.7 51234 8443\r\n")
	}
	c := tls.Client(conn, &tls.Config{ServerName: host, NextProtos: []string{linkProto}, InsecureSkipVerify: true})
	l := &pcLink{c, bufio.NewReader(c)}
	if _, err := fmt.Fprintf(c, `{"v":1,"host":%q,"key":%q,"join":%q}`+"\n", host, key, join); err != nil {
		return l, "", err
	}
	line, err := l.r.ReadString('\n')
	return l, line, err
}

// comes opens the link of a new PC from addr and answers what the front said, and closes it again.
func (b *bench) comes(addr, pc string) string {
	name, key := own(pc)
	l, line, _ := b.bring(addr, name, key, secret)
	l.NetConn().Close()
	return strings.TrimSpace(line)
}

const (
	welcome = `{"ok":true}`
	limit   = `{"ok":false,"why":"limit"}`
	full    = `{"ok":false,"why":"full"}`
	blocked = `{"ok":false,"why":"blocked"}`
)

func TestTheNameBelongsToTheKey(t *testing.T) {
	if got := nameFor("00112233445566778899aabbccddeeff00112233445566778899aabbccddeeff", domain); got != "pc-fkfl7kgltedcsbbx.docketrun.in" {
		t.Errorf("another name than the setup of the PC computes: %s", got)
	}
	b := joinable(newBench(t)).listen()
	name, key := own("lab")
	for who, join := range map[string]string{"the new secret": secret, "the old one beside it": oldSecret} {
		l, line, err := b.bring("", name, key, join)
		defer l.NetConn().Close()
		if line != welcome+"\n" {
			t.Fatalf("%s: %q, %v", who, line, err)
		}
	}
	eventually(t, func() bool { p := b.names.find(name); return p != nil && p.idleNow() == 2 })
	_, other := own("another")
	for why, line := range map[string][3]string{
		"a wrong join secret":          {name, key, keyOf("guessed")},
		"no join secret":               {name, key, ""},
		"the name of another key":      {name, other, secret},
		"a given name with a join":     {mercy, key, secret},
		"a name below another domain":  {nameFor(key, "example.org"), key, secret},
		"a name of its own, no key":    {nameFor("", domain), "", secret},
		"a name that is not its key's": {"pc-lab." + domain, key, secret},
	} {
		l, answer, err := b.bring("", line[0], line[1], line[2])
		l.NetConn().Close()
		if answer != "" || err == nil || isTimeout(err) {
			t.Errorf("%s: %q, %v", why, answer, err)
		}
	}
	if n := b.pools[mercy].idleNow(); n != 0 {
		t.Errorf("%d links under the given name", n)
	}
	l := b.link(mercy) // the given names go on as before
	l.NetConn().Close()
}

func TestAVisitorReachesAJoinedPC(t *testing.T) {
	b := joinable(newBench(t)).listen()
	name, key := own("lab")
	l, line, err := b.bring("", name, key, secret)
	defer l.NetConn().Close()
	if line != welcome+"\n" {
		t.Fatalf("%q, %v", line, err)
	}
	v := b.visit(name, "198.51.100.4")
	defer v.Close()
	go v.Handshake()
	if addr, err := l.waitOpen(); err != nil || addr != "198.51.100.4:51234" {
		t.Errorf("the link got %q, %v", addr, err)
	}
	if got := b.report(); !strings.Contains(got, name+"=0") {
		t.Errorf("the report: %s", got)
	}
}

func TestNewNamesHaveLimits(t *testing.T) {
	bubble(t, func(t *testing.T, b *bench) {
		joinable(b)
		for i := range 7 { // the start: every PC that is on comes back at once
			if got := b.comes("198.51.100.1", fmt.Sprint("first", i)); got != welcome {
				t.Fatalf("at the start, %d: %s", i, got)
			}
		}
		time.Sleep(startAfresh)
		check := func(addr, pc, want string) {
			t.Helper()
			if got := b.comes(addr, pc); got != want {
				t.Errorf("%s from %s: %s, want %s", pc, addr, got, want)
			}
		}
		for i := range 5 {
			check("198.51.100.1", fmt.Sprint("a", i), welcome)
		}
		check("198.51.100.1", "a5", limit) // five an hour from one address
		for i := range 5 {
			check("198.51.100.2", fmt.Sprint("b", i), welcome)
		}
		check("198.51.100.3", "c0", limit)   // ten a day from all together
		check("198.51.100.3", "a0", welcome) // a name that was here is never new again
		check("198.51.100.3", "a5", limit)   // one that was refused is
		time.Sleep(time.Hour)
		check("198.51.100.1", "a5", limit) // the day is still full
		time.Sleep(23 * time.Hour)
		check("198.51.100.1", "a5", welcome)
	})
}

func TestANameIsForgottenAfterItsLastLink(t *testing.T) {
	bubble(t, func(t *testing.T, b *bench) {
		joinable(b)
		name, _ := own("lab")
		b.comes("198.51.100.1", "lab")
		time.Sleep(forgetAfter - time.Second)
		if b.names.find(name) == nil {
			t.Error("forgotten too soon")
		}
		time.Sleep(time.Second)
		if b.names.find(name) != nil {
			t.Error("still here")
		}
		v := b.visit(name, "198.51.100.4")
		defer v.Close()
		if err := v.Handshake(); err == nil {
			t.Error("a visitor got somewhere")
		}
		time.Sleep(startAfresh)
		for i := range 10 {
			b.comes(fmt.Sprint("198.51.100.", 10+i), fmt.Sprint("new", i))
		}
		if got := b.comes("198.51.100.1", "lab"); got != welcome {
			t.Errorf("when it comes back: %s", got)
		}
	})
}

func TestNumberFiftyOne(t *testing.T) {
	b := joinable(newBench(t))
	b.blocked = map[string]bool{girni: true}
	b.listen()
	for i := range maxNames + 1 {
		name, key := own(fmt.Sprint("pc", i))
		l, line, _ := b.bring("198.51.100.1", name, key, secret)
		defer l.NetConn().Close()
		if want := map[bool]string{true: welcome, false: full}[i < maxNames] + "\n"; line != want {
			t.Fatalf("number %d: %q", i+1, line)
		}
	}
	// A refusal that was told does not count against its address, however often it comes.
	for range 70 {
		l, line, _ := b.bring("203.0.113.5", girni, keyOf(girni), secret)
		l.NetConn().Close()
		if line != blocked+"\n" {
			t.Fatalf("blocked: %q", line)
		}
	}
	l, line, err := b.bring("203.0.113.5", mercy, keyOf(mercy), "")
	defer l.NetConn().Close()
	if line != welcome+"\n" {
		t.Errorf("the given name from that address: %q, %v", line, err)
	}
}
