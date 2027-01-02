package main

import (
	"context"
	"errors"
	"sync"
	"sync/atomic"
	"testing"
	"testing/synctest"
	"time"
)

// A sleep shows as time that passed since the start of the PC and not on the clock of Go. Fake time.
func TestSleepIsNoticed(t *testing.T) {
	synctest.Test(t, func(t *testing.T) {
		var mu sync.Mutex
		var asleep time.Duration
		var unreadable bool
		sleep := func(d time.Duration) { mu.Lock(); defer mu.Unlock(); asleep += d }
		start := time.Now()
		sinceStart := func() (time.Duration, error) {
			mu.Lock()
			defer mu.Unlock()
			if unreadable {
				return 0, errors.New("no /proc")
			}
			return time.Hour + time.Since(start) + asleep, nil
		}
		var woken atomic.Int32
		ctx, cancel := context.WithCancel(t.Context())
		defer cancel()
		go watchSleep(ctx, sinceStart, func() { woken.Add(1) })
		want := func(n int32, when string) {
			t.Helper()
			time.Sleep(10 * time.Second)
			synctest.Wait()
			if got := woken.Load(); got != n {
				t.Errorf("%s: woken %d times, not %d", when, got, n)
			}
		}
		time.Sleep(time.Hour)
		want(0, "while it is awake")
		sleep(9 * time.Second)
		want(0, "after a nap that no link notices")
		sleep(8 * time.Hour)
		want(1, "after a night")
		want(1, "a while later")
		mu.Lock()
		unreadable = true
		mu.Unlock()
		want(1, "while nothing can be read")
		mu.Lock()
		unreadable = false
		mu.Unlock()
		sleep(time.Minute)
		want(2, "after the next sleep")
	})
}

func TestSinceStart(t *testing.T) {
	first, err := sinceStart()
	if err != nil || first <= 0 {
		t.Fatal(first, err)
	}
	time.Sleep(20 * time.Millisecond)
	if then, _ := sinceStart(); then <= first {
		t.Errorf("%v, then %v", first, then)
	}
}
