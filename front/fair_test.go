package main

import (
	"fmt"
	"io"
	"net"
	"testing"
	"testing/synctest"
	"time"
)

// Fake time again: who comes first when a crowd wants more than there is. A link costs the PC three round trips to the server, so there are about ten new
// ones a second and no more.

const he = "198.51.100.7"

// wait lets a visitor of mercy wait for a link, and tells ends when it is over for him.
func (b *bench) wait(from string, ends chan<- string) {
	v := b.visit(mercy, from)
	go func() {
		v.Handshake()
		v.NetConn().Close()
		ends <- from
	}()
}

// crowded is a front where so many visitors from each of so many addresses wait for a link of mercy, which has none.
func (b *bench) crowded(addresses, each int) (ends chan string) {
	ends = make(chan string, addresses*each+1)
	for i := range addresses * each {
		b.wait(fmt.Sprintf("203.0.%d.%d", i%addresses>>8, i%addresses&255), ends)
	}
	synctest.Wait()
	return ends
}

// firstTurn gives mercy a single link and answers who got it.
func (b *bench) firstTurn() string {
	served := make(chan string, 1000)
	defer b.keep(mercy, 1, func(_ net.Conn, addr string) { served <- addr })()
	return <-served
}

func TestTheNextLinkGoesToWhoHasLeast(t *testing.T) {
	bubble(t, func(t *testing.T, b *bench) {
		ends := b.crowded(40, 5)
		b.wait(he, ends)
		synctest.Wait()
		if who := b.firstTurn(); who != he+":51234" {
			t.Errorf("he waits, and the link went to %s", who)
		}
	})
}

// He has worked for a while with a dozen terminals and opens one more. What is open costs no link any more, so it does not count against him.
func TestOpenConnectionsDoNotCostHisTurn(t *testing.T) {
	bubble(t, func(t *testing.T, b *bench) {
		for range 12 {
			l, v := b.link(mercy), b.dial()
			defer l.Close()
			defer v.Close()
			fmt.Fprintf(v, "PROXY TCP4 %s 172.18.0.7 51234 8443\r\n%s", he, helloTo(mercy, "h2"))
			if _, err := l.waitOpen(); err != nil {
				t.Fatal(err)
			}
			io.WriteString(l, "an answer")
		}
		time.Sleep(time.Hour)
		ends := b.crowded(40, 5)
		b.wait(he, ends)
		synctest.Wait()
		if who := b.firstTurn(); who != he+":51234" {
			t.Errorf("he waits, and the link went to %s", who)
		}
	})
}

// Whoever has as much as the others waits for his turn like them.
func TestEqualsAreServedInTheirOrder(t *testing.T) {
	bubble(t, func(t *testing.T, b *bench) {
		ends := make(chan string, 9)
		for i := range 3 {
			b.wait(fmt.Sprintf("203.0.113.%d", i), ends)
			synctest.Wait()
		}
		if who := b.firstTurn(); who != "203.0.113.0:51234" {
			t.Errorf("the first link went to %s", who)
		}
	})
}

// All 512 places are taken by strangers who wait. He gets in, and one of them has to go; one more of theirs does not get in.
func TestAFullFrontMakesRoom(t *testing.T) {
	bubble(t, func(t *testing.T, b *bench) {
		ends := b.crowded(37, 14)
		if n := len(ends); n != 37*14-512 {
			t.Errorf("%d of %d were sent away", n, 37*14)
		}
		for len(ends) > 0 {
			<-ends
		}
		b.wait(he, ends)
		synctest.Wait()
		if n := len(ends); n != 1 || <-ends == he {
			t.Errorf("%d had to go", n)
		}
		b.wait("203.0.0.1", ends)
		synctest.Wait()
		if n := len(ends); n != 1 || <-ends != "203.0.0.1" {
			t.Errorf("one more of a crowd that is there already: %d had to go", n)
		}
		if who := b.firstTurn(); who != he+":51234" {
			t.Errorf("he waits, and the link went to %s", who)
		}
	})
}
