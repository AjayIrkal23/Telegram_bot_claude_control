package main

import (
	"context"
	"io"
	"net/http"
	"strings"
	"testing"
	"testing/synctest"
	"time"
)

// Fake time again: transfers that take long, and transfers that stand still.

// drip gives each of its pieces after a pause.
type drip struct {
	pieces int
	piece  string
	pause  time.Duration
}

func (d *drip) Read(p []byte) (int, error) {
	if d.pieces == 0 {
		return 0, io.EOF
	}
	d.pieces--
	time.Sleep(d.pause)
	return copy(p, d.piece), nil
}

func (r *rig) patientClient(proto string) *http.Client {
	c := r.client(proto)
	c.Timeout = 0
	return c
}

func TestLongTransfers(t *testing.T) {
	piece := strings.Repeat("x", 100)
	for _, proto := range []string{"h2", "http/1.1"} {
		t.Run(proto+" down", func(t *testing.T) {
			inside(t, func(t *testing.T, r *rig) {
				r.agent.handle = func(w http.ResponseWriter, _ *http.Request) {
					for range 30 {
						time.Sleep(4 * time.Minute)
						io.WriteString(w, piece)
						w.(http.Flusher).Flush()
					}
				}
				res, err := r.patientClient(proto).Get(ours + "/dl/" + token)
				if err != nil {
					t.Fatal(err)
				}
				if got, err := io.ReadAll(res.Body); len(got) != 3000 || err != nil {
					t.Fatalf("%d bytes, %v", len(got), err)
				}
			})
		})
		t.Run(proto+" up", func(t *testing.T) {
			inside(t, func(t *testing.T, r *rig) {
				got := 0
				r.agent.handle = func(w http.ResponseWriter, req *http.Request) {
					all, _ := io.ReadAll(req.Body)
					got = len(all)
					time.Sleep(4 * time.Minute) // a large file is moved to its place
					io.WriteString(w, "saved")
				}
				req, _ := http.NewRequest("PUT", ours+"/up/"+token, &drip{30, piece, 4 * time.Minute})
				req.Header.Set("Origin", ours)
				res, err := r.patientClient(proto).Do(req)
				if err != nil {
					t.Fatal(err)
				}
				if answer, _ := io.ReadAll(res.Body); string(answer) != "saved" || got != 3000 {
					t.Fatalf("%q with %d bytes", answer, got)
				}
			})
		})
	}
}

// The visitor's side of HTTP/2 may be alive and still take nothing of one file. That must not hold the file and the agent for good.
func TestTransfersThatStandStill(t *testing.T) {
	for _, proto := range []string{"h2", "http/1.1"} {
		t.Run(proto+" down", func(t *testing.T) {
			inside(t, func(t *testing.T, r *rig) {
				ended := make(chan time.Time, 1)
				r.agent.handle = func(w http.ResponseWriter, req *http.Request) {
					// A first piece goes through before the visitor stops taking. ReverseProxy flushes once by a timer of its own; when that one meets a
					// write that stands, it waits for a mutex, and then fake time does not go on: one run in three hung here.
					io.WriteString(w, "beginning")
					w.(http.Flusher).Flush()
					time.Sleep(time.Second)
					for {
						if _, err := w.Write(make([]byte, 1<<16)); err != nil || req.Context().Err() != nil {
							ended <- time.Now()
							return
						}
					}
				}
				start := time.Now()
				res, err := r.patientClient(proto).Get(ours + "/dl/" + token)
				if err != nil {
					t.Fatal(err)
				}
				defer res.Body.Close()
				if d := (<-ended).Sub(start); d < 5*time.Minute || d > 5*time.Minute+10*time.Second {
					t.Errorf("ended after %v", d)
				}
			})
		})
		t.Run(proto+" up", func(t *testing.T) {
			inside(t, func(t *testing.T, r *rig) {
				var took time.Duration
				r.agent.handle = func(w http.ResponseWriter, req *http.Request) {
					start := time.Now()
					io.Copy(io.Discard, req.Body)
					took = time.Since(start)
				}
				stuck, more := io.Pipe()
				defer more.Close()
				ctx, cancel := context.WithTimeout(t.Context(), time.Hour)
				defer cancel()
				req, _ := http.NewRequestWithContext(ctx, "PUT", ours+"/up/"+token, io.MultiReader(strings.NewReader("beginning"), stuck))
				req.Header.Set("Origin", ours)
				if res, err := r.patientClient(proto).Do(req); err == nil {
					res.Body.Close()
				}
				synctest.Wait()
				if took < 5*time.Minute || took > 5*time.Minute+10*time.Second {
					t.Errorf("the agent was left waiting for %v", took)
				}
			})
		})
	}
}

func TestAgentThatDoesNotAnswer(t *testing.T) {
	for _, proto := range []string{"h2", "http/1.1"} {
		t.Run(proto, func(t *testing.T) {
			inside(t, func(t *testing.T, r *rig) {
				r.agent.handle = func(_ http.ResponseWriter, req *http.Request) { <-req.Context().Done() }
				start := time.Now()
				if res, err := r.patientClient(proto).Get(ours + "/dl/" + token); err == nil {
					res.Body.Close()
				}
				if d := time.Since(start); d != 5*time.Minute {
					t.Errorf("the visitor waited %v", d)
				}
			})
		})
	}
}

// Someone sends requests without end and reads no answer. Answers without a body count too.
func TestAnswersThatNobodyReads(t *testing.T) {
	inside(t, func(t *testing.T, r *rig) {
		v := r.visit("203.0.113.9:1", "http/1.1")
		defer v.NetConn().Close()
		start := time.Now()
		for {
			if _, err := io.WriteString(v, "OPTIONS /up/"+token+" HTTP/1.1\r\nHost: x\r\nOrigin: "+ours+"\r\n\r\n"); err != nil {
				break
			}
		}
		if d := time.Since(start); d < 5*time.Minute || d > 5*time.Minute+10*time.Second {
			t.Errorf("he was cut off after %v", d)
		}
	})
}
