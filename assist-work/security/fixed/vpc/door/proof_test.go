package main

import (
	"fmt"
	"testing"
)

// Four addresses with 16 connections each take every place: nobody is "greedy", so nobody gives way to the owner.
func TestProofFourAddresses(t *testing.T) {
	r := newRig(t)
	r.agent.handle = echo
	for i := range 64 {
		if _, ok := r.sitDown(fmt.Sprintf("203.0.113.%d:%d", i%4, 1000+i)); !ok {
			t.Fatalf("stranger %d was not let in", i+1)
		}
	}
	_, ok := r.sitDown("198.51.100.7:1")
	t.Logf("owner let in: %v", ok)
	if ok {
		t.Fatal("the owner got in")
	}
}
