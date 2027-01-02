package main

import (
	"cmp"
	"crypto/sha256"
	"crypto/tls"
	"encoding/base64"
	"encoding/hex"
	"errors"
	"fmt"
	"regexp"
	"strconv"
	"strings"
)

// hostName is what the door accepts as its own name too.
var hostName = regexp.MustCompile(`^[a-z0-9-]+(\.[a-z0-9-]+)+$`)

// config is what the environment says (contracts 2 and 27.2). An error names the variable and never its value.
type config struct {
	keys               map[string][sha256.Size]byte // name of a PC -> SHA-256 of its key, the key taken as text
	join               [][sha256.Size]byte          // of the join secrets, taken as text
	domain             string                       // below which the names of joined PCs stand
	perAddress, perDay int                          // new joined names in an hour from one address, and in a day from all
	blocked            map[string]bool
	needProxy          bool
	cert               tls.Certificate
	listen, health     string
}

// front builds what the settings say.
func (c config) front() *front {
	f := newFront(c.keys, c.cert)
	f.blocked, f.needProxy = c.blocked, c.needProxy
	if len(c.join) > 0 {
		f.names = newNames(c.join, c.domain, c.perAddress, c.perDay)
	}
	return f
}

func readConfig(env func(string) string) (config, error) {
	c := config{
		keys:    map[string][sha256.Size]byte{},
		blocked: map[string]bool{},
		domain:  strings.ToLower(env("DOMAIN")),
		listen:  cmp.Or(env("LISTEN"), ":8443"),
		health:  cmp.Or(env("HEALTH_LISTEN"), ":8080"),
	}
	if err := c.readJoin(env); err != nil {
		return c, err
	}
	for entry := range strings.SplitSeq(env("PC_KEYS"), ",") {
		if env("PC_KEYS") == "" && len(c.join) > 0 { // every PC comes in with the join secret
			break
		}
		name, sum, _ := strings.Cut(strings.TrimSpace(entry), "=")
		name = strings.ToLower(name)
		key, err := keyHash(sum)
		if !hostName.MatchString(name) || err != nil {
			return c, errors.New("PC_KEYS is not <host name>=<64 hex>,<host name>=<64 hex>")
		}
		if key == sha256.Sum256(nil) { // anybody could be that PC with no key at all, and get a certificate in its name
			return c, errors.New("PC_KEYS holds the hash of an empty key: making the key has failed")
		}
		if _, twice := c.keys[name]; twice {
			return c, errors.New("PC_KEYS names a PC twice")
		}
		for _, other := range c.keys {
			if other == key { // the shared PC could take the visitors of the other one, and get a certificate in its name
				return c, errors.New("PC_KEYS gives two PCs the same key")
			}
		}
		c.keys[name] = key
	}
	for entry := range strings.SplitSeq(env("BLOCKED_HOSTS"), ",") {
		if name := strings.ToLower(strings.TrimSpace(entry)); name != "" {
			if !hostName.MatchString(name) {
				return c, errors.New("BLOCKED_HOSTS is not a list of host names with commas")
			}
			c.blocked[name] = true
		}
	}
	switch env("NEED_PROXY") {
	case "1":
		c.needProxy = true
	case "", "0":
	default:
		return c, errors.New("NEED_PROXY is not 1 or 0")
	}
	cert, err := base64.StdEncoding.DecodeString(env("LINK_CERT"))
	key, err2 := base64.StdEncoding.DecodeString(env("LINK_KEY"))
	if err != nil || err2 != nil {
		return c, errors.New("LINK_CERT and LINK_KEY must each be the base64 of a PEM file")
	}
	if c.cert, err = tls.X509KeyPair(cert, key); err != nil {
		return c, fmt.Errorf("LINK_CERT and LINK_KEY: %w", err)
	}
	return c, nil
}

// readJoin takes what lets a PC in that PC_KEYS does not name: one or two hashes, so that a new secret can stand beside the old one for a while.
func (c *config) readJoin(env func(string) string) (err error) {
	if c.perAddress, err = count(env("NAMES_PER_ADDRESS"), 5); err != nil {
		return errors.New("NAMES_PER_ADDRESS is not a number above 0")
	}
	if c.perDay, err = count(env("NAMES_PER_DAY"), 10); err != nil {
		return errors.New("NAMES_PER_DAY is not a number above 0")
	}
	if env("JOIN_KEYS") == "" {
		return nil
	}
	for entry := range strings.SplitSeq(env("JOIN_KEYS"), ",") {
		key, err := keyHash(strings.TrimSpace(entry))
		if err != nil || key == sha256.Sum256(nil) || len(c.join) == 2 {
			return errors.New("JOIN_KEYS is not one or two values of 64 hex, comma between them, none of them the hash of nothing")
		}
		c.join = append(c.join, key)
	}
	if !hostName.MatchString(c.domain) {
		return errors.New("JOIN_KEYS needs DOMAIN, the name below which the joined PCs stand")
	}
	return nil
}

func keyHash(text string) ([sha256.Size]byte, error) {
	raw, err := hex.DecodeString(text)
	if err != nil || len(raw) != sha256.Size {
		return [sha256.Size]byte{}, errors.New("not 64 hex")
	}
	return [sha256.Size]byte(raw), nil
}

func count(text string, preset int) (int, error) {
	if text == "" {
		return preset, nil
	}
	n, err := strconv.Atoi(text)
	if err != nil || n < 1 {
		return 0, errors.New("not above 0")
	}
	return n, nil
}
