package main

import (
	"cmp"
	"crypto/sha256"
	"crypto/tls"
	"encoding/base64"
	"encoding/hex"
	"errors"
	"fmt"
	"strings"
)

// config is what the environment says (contracts 2). An error names the variable and never its value.
type config struct {
	keys           map[string][sha256.Size]byte // name of a PC -> SHA-256 of its key, the key taken as text
	cert           tls.Certificate
	listen, health string
}

func readConfig(env func(string) string) (config, error) {
	c := config{
		keys:   map[string][sha256.Size]byte{},
		listen: cmp.Or(env("LISTEN"), ":8443"),
		health: cmp.Or(env("HEALTH_LISTEN"), ":8080"),
	}
	for entry := range strings.SplitSeq(env("PC_KEYS"), ",") {
		name, sum, _ := strings.Cut(strings.TrimSpace(entry), "=")
		name = strings.ToLower(name)
		key, err := hex.DecodeString(sum)
		if name == "" || err != nil || len(key) != sha256.Size {
			return c, errors.New("PC_KEYS is not name=<64 hex>,name=<64 hex>")
		}
		if _, twice := c.keys[name]; twice {
			return c, errors.New("PC_KEYS names a PC twice")
		}
		c.keys[name] = [sha256.Size]byte(key)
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
