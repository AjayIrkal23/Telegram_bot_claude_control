package main

import (
	"context"
	"os"
	"strings"
	"time"
)

// The links of a PC that has slept are dead at the other end, and nothing says so here for up to a minute. The door therefore looks itself.

// sinceStart is the time since the PC started, its sleeps included.
func sinceStart() (time.Duration, error) {
	data, err := os.ReadFile("/proc/uptime")
	if err != nil {
		return 0, err
	}
	seconds, _, _ := strings.Cut(string(data), " ")
	return time.ParseDuration(seconds + "s")
}

// watchSleep calls woke after every sleep. The clock of Go stands still during one, the time since the start goes on; the time of day is no use for this,
// somebody may set it.
func watchSleep(ctx context.Context, since func() (time.Duration, error), woke func()) {
	last, then := time.Duration(0), time.Time{} // of the last look that worked
	for {
		if up, err := since(); err == nil {
			now := time.Now()
			if !then.IsZero() && up-last-now.Sub(then) > 10*time.Second {
				woke()
			}
			last, then = up, now
		}
		select {
		case <-time.After(3 * time.Second):
		case <-ctx.Done():
			return
		}
	}
}
