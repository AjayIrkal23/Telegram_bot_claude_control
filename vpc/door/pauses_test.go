package main

import (
	"context"
	"errors"
	"io"
	"net"
	"testing"
	"testing/synctest"
	"time"
)

// Fake time: when the door dials the front again.

// tries runs one of the six workers for a while and answers when it dialed.
func tries(t *testing.T, f *frontStandIn, during time.Duration, dial func(n int) (net.Conn, error)) (at []time.Duration) {
	c, err := readConfig(newPC(t, mercy, "memory", f.cert).write(t))
	if err != nil {
		t.Fatal(err)
	}
	links := newLinks(c, func(v *visitor) { v.Conn.NetConn().Close() }, io.Discard)
	start := time.Now()
	links.dial = func(context.Context) (net.Conn, error) {
		at = append(at, time.Since(start))
		return dial(len(at))
	}
	ctx, cancel := context.WithTimeout(t.Context(), during)
	defer cancel()
	links.keep(ctx)
	return at
}

func TestPauses(t *testing.T) {
	synctest.Test(t, func(t *testing.T) {
		at := tries(t, bareFront(t), 10*time.Minute, func(int) (net.Conn, error) { return nil, errors.New("no way") })
		if n := len(at); n < 20 || n > 45 {
			t.Fatalf("%d tries in ten minutes", n)
		}
		for i, most := range []time.Duration{1, 2, 4, 8, 16, 30, 30, 30, 30, 30} {
			if gap := at[i+1] - at[i]; gap < most*time.Second/2 || gap > most*time.Second {
				t.Errorf("pause %d was %v, not between half and all of %d seconds", i+1, gap, most)
			}
		}
	})
}

func TestPausesStartAgain(t *testing.T) {
	synctest.Test(t, func(t *testing.T) {
		f := bareFront(t)
		at := tries(t, f, 6*time.Hour, func(n int) (net.Conn, error) {
			if n != 8 && n != 9 {
				return nil, errors.New("no way")
			}
			ours, theirs := memPipe()
			go f.greet(theirs)
			go func() {
				if n == 8 { // a link that stands for an hour and then breaks
					for range 144 {
						time.Sleep(25 * time.Second)
						f.ping()
					}
					(<-f.idle).NetConn().Close()
				} else { // a link that gets a visitor
					f.open("203.0.113.9:1")
				}
			}()
			return ours, nil
		})
		if len(at) < 11 {
			t.Fatalf("only %d tries", len(at))
		}
		if gap := at[8] - at[7]; gap < time.Hour || gap > time.Hour+time.Second {
			t.Errorf("after an hour of standing the next try came %v later", gap-time.Hour)
		}
		if gap := at[9] - at[8]; gap > time.Second {
			t.Errorf("after a visitor the next link was dialed %v later", gap)
		}
		if gap := at[10] - at[9]; gap > time.Second {
			t.Errorf("then the first pause was %v", gap)
		}
	})
}

func TestSilentFront(t *testing.T) {
	synctest.Test(t, func(t *testing.T) {
		f := bareFront(t)
		at := tries(t, f, 3*time.Minute, func(n int) (net.Conn, error) {
			ours, theirs := memPipe()
			if n == 1 { // greets and never pings
				go f.greet(theirs)
			} else { // does not even greet
				go io.Copy(io.Discard, theirs)
			}
			return ours, nil
		})
		if len(at) < 3 {
			t.Fatalf("only %d tries", len(at))
		}
		if gap := at[1] - at[0]; gap < 60*time.Second || gap > 61*time.Second {
			t.Errorf("a silent link was given up after %v", gap)
		}
		if gap := at[2] - at[1]; gap < 10*time.Second || gap > 12*time.Second {
			t.Errorf("a front that does not greet was given up after %v", gap)
		}
	})
}
