package main

import (
	"encoding/json"
	"errors"
	"fmt"
	"log"
	"os"
	"sync"
	"time"
)

// kept is a file that vpc-root writes anew when the list of PCs changes (contracts 27.1). Each new page and socket looks whether it has changed. What is
// missing, half written or no JSON keeps what was read before, and is named once in the journal.
type kept struct {
	path string
	list func([]byte) ([]string, error) // what the door itself takes from it, or why it is of no use

	mu    sync.Mutex
	at    time.Time // of the file that data came from
	size  int64
	data  []byte
	items []string
	bad   bool
}

// get answers the file as it was last read well, and nothing before that. A nil kept is a file that the settings do not name.
func (k *kept) get() (data []byte, items []string, at time.Time) {
	if k == nil {
		return nil, nil, time.Time{}
	}
	k.mu.Lock()
	defer k.mu.Unlock()
	info, err := os.Stat(k.path)
	if err == nil && k.data != nil && !k.bad && info.ModTime().Equal(k.at) && info.Size() == k.size {
		return k.data, k.items, k.at
	}
	var found []byte
	if err == nil {
		found, err = os.ReadFile(k.path)
	}
	if err == nil {
		items, err = k.list(found)
	}
	switch {
	case err == nil:
		k.at, k.size, k.data, k.items, k.bad = info.ModTime(), info.Size(), found, items, false
	case !k.bad:
		log.Printf("%s is of no use, what was there before holds: %v", k.path, err)
		k.bad = true
	}
	return k.data, k.items, k.at
}

// pageHosts takes the PCs that the page connects to from page.json or config.json. The names go into a header, so each has to look like a name.
func pageHosts(data []byte) ([]string, error) {
	var page struct{ PCs []struct{ Host string } }
	if err := json.Unmarshal(data, &page); err != nil {
		return nil, err
	}
	var hosts []string
	for _, pc := range page.PCs {
		if !hostName.MatchString(pc.Host) {
			return nil, fmt.Errorf("%q is no host name", pc.Host)
		}
		hosts = append(hosts, pc.Host)
	}
	if len(hosts) == 0 {
		return nil, errors.New("it names no PC")
	}
	return hosts, nil
}

// pageOrigins takes the pages that may come in from pcs.json. A list without any would shut everybody out, so it is of no use.
func pageOrigins(data []byte) ([]string, error) {
	var list struct{ Origins []string }
	if err := json.Unmarshal(data, &list); err != nil {
		return nil, err
	}
	if len(list.Origins) == 0 {
		return nil, errors.New("it names no page")
	}
	return list.Origins, nil
}

func aManifest(data []byte) ([]string, error) {
	var manifest map[string]any
	err := json.Unmarshal(data, &manifest)
	if err == nil && manifest == nil {
		err = errors.New("it is no manifest")
	}
	return nil, err
}
