package main

import (
	"errors"
	"fmt"
)

// What the door tells the agent: one JSON object per line on stdout.

// refusal is why the front does not take a PC whose join secret is right (contracts 27.2).
type refusal string

func (r refusal) Error() string { return "the front refuses this PC: " + string(r) }

func (r refusal) known() bool { return r == "limit" || r == "full" || r == "blocked" }

var errHungUp = errors.New("the front hung up: does it know this key?")

// heard keeps the reason that the front gives. An end without one takes it back: the front is another now, or its settings are. l.mu is held.
func (l *links) heard(err error) {
	var why refusal
	if !errors.As(err, &why) && err != errHungUp || why == l.why {
		return
	}
	l.why = why
	l.say()
}

// say writes how many links wait and, while none does, why. `vpc status` shows both. l.mu is held.
func (l *links) say() {
	if l.why == "" || l.idle > 0 {
		fmt.Fprintf(l.out, "{\"links\": %d}\n", l.idle)
		return
	}
	fmt.Fprintf(l.out, "{\"links\": 0, \"why\": %q}\n", string(l.why))
}

// caa tells whether the DNS lets only this PC have a certificate for its name.
func (l *links) caa(only bool) {
	l.mu.Lock()
	defer l.mu.Unlock()
	fmt.Fprintf(l.out, "{\"caa\": %t}\n", only)
}
