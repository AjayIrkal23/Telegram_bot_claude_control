package main

import (
	"context"
	"encoding/json"
	"errors"
	"net/http"
	"os"
	"slices"
	"sync"
	"sync/atomic"
	"testing"
	"testing/synctest"
	"time"
)

const myAccount = "https://acme-v02.api.letsencrypt.org/acme/acct/1"

func TestOnlyThisPCMayHaveACertificate(t *testing.T) {
	issue := func(value string) caaRecord { return caaRecord{"issue", value} }
	mine := issue("letsencrypt.org; validationmethods=tls-alpn-01; accounturi=" + myAccount)
	for name, tc := range map[string]struct {
		records []caaRecord
		want    bool
	}{
		"no entry":                   {nil, false},
		"its own account":            {[]caaRecord{mine}, true},
		"and one that allows nobody": {[]caaRecord{mine, issue(";")}, true},
		"a tag in capitals":          {[]caaRecord{{"Issue", mine.value}, {"iodef", "mailto:a@b"}}, true},
		"another account":            {[]caaRecord{issue("letsencrypt.org; accounturi=" + myAccount + "2")}, false},
		"every account":              {[]caaRecord{issue("letsencrypt.org")}, false},
		"another issuer beside it":   {[]caaRecord{mine, issue("digicert.com")}, false},
		"only for wildcards":         {[]caaRecord{{"issuewild", mine.value}}, false},
		"nobody at all":              {[]caaRecord{issue(";")}, false},
	} {
		if got := onlyOurs(tc.records, myAccount); got != tc.want {
			t.Errorf("%s: %v", name, got)
		}
	}
}

func TestAskingForCAA(t *testing.T) {
	own := []caaRecord{{"issue", "letsencrypt.org; accounturi=" + myAccount}}
	above := []caaRecord{{"issue", "digicert.com"}}
	server := aDNS(t, map[string][]caaRecord{"pc.docketrun.in": own, "docketrun.in": above, "quiet.docketrun.in": nil, "long.docketrun.in": own})
	for name, want := range map[string][]caaRecord{
		"pc.docketrun.in":      own,
		"quiet.docketrun.in":   above, // no entry of its own: the one above counts
		"nowhere.docketrun.in": above, // nor has a name that does not exist
		"long.docketrun.in":    own,   // asked again over TCP
		"nothing.example.org":  nil,
	} {
		got, err := lookupCAA(t.Context(), server, name)
		if err != nil || !slices.Equal(got, want) {
			t.Errorf("%s: %v, %v", name, got, err)
		}
	}
	if got, err := lookupCAA(t.Context(), server, "bad.docketrun.in"); err == nil {
		t.Errorf("a server that fails: %v", got)
	}
}

func TestTheDNSIsAskedAtTheStartAndOnceADay(t *testing.T) {
	synctest.Test(t, func(t *testing.T) {
		start := time.Now()
		var asked []time.Duration
		var said []bool
		account := func(context.Context) (string, error) { return myAccount, nil }
		lookup := func(context.Context) ([]caaRecord, error) {
			asked = append(asked, time.Since(start))
			if len(asked) < 9 || len(asked) == 10 {
				return nil, errors.New("no answer")
			}
			return []caaRecord{{"issue", "letsencrypt.org; accounturi=" + myAccount}}, nil
		}
		ctx, cancel := context.WithCancel(t.Context())
		go watchCAA(ctx, account, lookup, func(only bool) { said = append(said, only) })
		time.Sleep(27*time.Hour + 30*time.Minute)
		cancel()
		synctest.Wait()
		want := []time.Duration{0, 1, 3, 7, 15, 31, 63, 123, 183, 1623, 1624}
		for i := range want {
			want[i] *= time.Minute
		}
		if !slices.Equal(asked, want) || !slices.Equal(said, []bool{true, true}) {
			t.Errorf("asked after %v, said %v", asked, said)
		}
	})
}

func TestNothingIsSaidWithoutAnAccount(t *testing.T) {
	synctest.Test(t, func(t *testing.T) {
		var asked, said atomic.Int32
		ctx, cancel := context.WithCancel(t.Context())
		go watchCAA(ctx, func(context.Context) (string, error) { return "", errors.New("no account yet") },
			func(context.Context) ([]caaRecord, error) { asked.Add(1); return nil, nil }, func(bool) { said.Add(1) })
		time.Sleep(5 * time.Hour)
		cancel()
		synctest.Wait()
		if asked.Load() != 0 || said.Load() != 0 {
			t.Errorf("asked %d times, said %d times", asked.Load(), said.Load())
		}
	})
}

// The door itself: it takes the address of its account from the folder of the certificates and tells the agent.
func TestTheDoorTellsWhatItFound(t *testing.T) {
	good, _ := keyAndCert(t, time.Now().Add(-day), time.Now().Add(89*day))
	_, account := newKey(t)
	_, _, p := orderingPC(t, map[string][]byte{mercy: good, "acme_account+key": account, accountAddressFile: []byte(myAccount)})
	p.settings["dns"] = aDNS(t, map[string][]caaRecord{mercy: {{"issue", "letsencrypt.org; accounturi=" + myAccount}}})
	d := p.run(t)
	for {
		select {
		case line := <-d.lines:
			var m struct{ CAA *bool }
			if json.Unmarshal([]byte(line), &m) == nil && m.CAA != nil {
				if !*m.CAA {
					t.Errorf("the door says %s", line)
				}
				return
			}
		case <-time.After(10 * time.Second):
			t.Fatalf("the door says nothing about CAA: %s", d.log)
		}
	}
}

func TestTheAddressOfTheAccountIsKept(t *testing.T) {
	old, der := keyAndCert(t, time.Now().Add(-100*day), time.Now().Add(-10*day))
	f, a, p := orderingPC(t, map[string][]byte{mercy: old})
	replaced(t, f, p.run(t), der)
	if got, err := os.ReadFile(p.dir + "/state/certs/" + accountAddressFile); string(got) != a.URL+"/account/1" {
		t.Errorf("kept: %q, %v", got, err)
	}
}

// The pause after a failure was counted by the old clock: a jump of more than an hour, forth or back, ends it (contracts 29).
func TestAClockThatJumpsEndsTheWait(t *testing.T) {
	synctest.Test(t, func(t *testing.T) {
		start := time.Now()
		var mu sync.Mutex
		var at []time.Duration
		asked(func(*http.Request) (*http.Response, error) {
			mu.Lock()
			defer mu.Unlock()
			at = append(at, time.Since(start))
			return nil, errors.New("no way")
		}).instead(t)
		var off atomic.Int64
		c := newCerts(&config{Host: mercy, certDir: t.TempDir()})
		c.clock = func() time.Time { return time.Now().Round(0).Add(time.Duration(off.Load())) }
		ctx, cancel := context.WithCancel(t.Context())
		go c.keep(ctx, func() bool { return true })
		time.Sleep(230 * time.Second) // tries after 0, 15, 45, 105 and 225 s; the next would be due at 465
		off.Store(int64(2 * time.Hour))
		time.Sleep(21 * time.Second)        // one at 235, and after the new start of the pauses one at 250
		off.Store(int64(150 * time.Minute)) // half an hour is no jump: the next one at 280
		time.Sleep(40 * time.Second)
		off.Store(0) // set back
		time.Sleep(20 * time.Second)
		cancel()
		synctest.Wait()
		want := []time.Duration{0, 15, 45, 105, 225, 235, 250, 280, 300}
		for i := range want {
			want[i] *= time.Second
		}
		mu.Lock()
		defer mu.Unlock()
		if len(at) < len(want) || !slices.Equal(at[:len(want)], want) {
			t.Errorf("Let's Encrypt was asked after %v", at)
		}
	})
}
