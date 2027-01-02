package main

import (
	"io"
	"testing"
	"testing/synctest"
	"time"
)

// Fake time: when a visitor keeps the link that he has, however silent it is.

// silent dials a link that answers pings, reads the open line of a visitor and never says a word to him.
func (b *bench) silent() (opened chan struct{}) {
	l := b.link(mercy)
	b.t.Cleanup(func() { l.NetConn().Close() })
	return answers(l)
}

func wasOpened(opened chan struct{}) bool {
	synctest.Wait()
	select {
	case <-opened:
		return true
	default:
		return false
	}
}

// visitorOf is what the front holds about the visitor on the one idle link, once somebody gets it.
func (b *bench) visitorOf(mine func() *memConn) (*memConn, *visitor) {
	p := b.pools[mercy]
	p.mu.Lock()
	l := p.idle[0]
	p.mu.Unlock()
	v := mine()
	l.mu.Lock()
	defer l.mu.Unlock()
	return v, l.visitor
}

// A PC that answers nobody, though it is there: he changes links once and then waits the 10 s of the second one.
func TestAVisitorChangesLinksOnce(t *testing.T) {
	bubble(t, func(t *testing.T, b *bench) {
		b.silent()
		synctest.Wait()
		start, v := time.Now(), b.visitorSays()
		defer v.Close()
		time.Sleep(time.Second)
		second := b.silent()
		time.Sleep(2 * time.Second)
		third := b.silent()
		if got, _ := closedAfter(v); got != "" || time.Since(start) != 12*time.Second {
			t.Errorf("he got %q and was hung up on after %v", got, time.Since(start))
		}
		if !wasOpened(second) || wasOpened(third) {
			t.Error("not the second link alone was tried")
		}
	})
}

// What he has said beyond his hello, or that he has left, is only on the link that he has. The time for looking may come in that very moment.
func TestWhoSaidMoreOrLeftKeepsHisLink(t *testing.T) {
	for name, then := range map[string]func(v *memConn){
		"said more": func(v *memConn) { io.WriteString(v, "more") },
		"left":      func(v *memConn) { v.Close() },
	} {
		t.Run(name, func(t *testing.T) {
			bubble(t, func(t *testing.T, b *bench) {
				defer b.link(mercy).NetConn().Close() // dead
				synctest.Wait()
				v, his := b.visitorOf(b.visitorSays)
				defer v.Close()
				then(v)
				time.Sleep(time.Second)
				other := b.silent()
				synctest.Wait()
				his.better() // a look that was under way already
				time.Sleep(15 * time.Second)
				if wasOpened(other) {
					t.Error("he was given another link")
				}
			})
		})
	}
}

// Once the PC has answered him the link is his, however long he says nothing.
func TestAnAnsweredLinkStaysHis(t *testing.T) {
	bubble(t, func(t *testing.T, b *bench) {
		v, pc := b.pair()
		defer v.Close()
		defer pc.NetConn().Close()
		time.Sleep(time.Second)
		other := b.silent()
		time.Sleep(30 * time.Second)
		if wasOpened(other) {
			t.Error("he was given another link")
		}
		io.WriteString(pc, "later")
		got := make([]byte, 5)
		if _, err := io.ReadFull(v, got); string(got) != "later" {
			t.Errorf("he got %q, %v", got, err)
		}
	})
}

// A PC that closes a link has refused him, as when his address has had its share there. It is not asked again with the next one.
func TestAVisitorWhomThePCRefusesIsNotTriedAgain(t *testing.T) {
	bubble(t, func(t *testing.T, b *bench) {
		other := b.silent()
		refuses := b.link(mercy)
		synctest.Wait()
		start, v := time.Now(), b.visitorSays()
		defer v.Close()
		refuses.waitOpen()
		refuses.NetConn().Close()
		if got, _ := closedAfter(v); got != "" || time.Since(start) != 0 || wasOpened(other) {
			t.Errorf("he got %q after %v", got, time.Since(start))
		}
	})
}
