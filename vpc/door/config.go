package main

import (
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"fmt"
	"os"
	"path/filepath"
	"regexp"
	"strconv"
	"strings"
)

// config is what the door needs of agent.json (contracts 2).
type config struct {
	Host  string
	Front struct {
		Addr       string
		CertSHA256 string `json:"cert_sha256"`
		Key        string
	}
	Origins  []string
	Acme     struct{ Email, Directory string }
	WebRoot  string `json:"web_root"`
	StateDir string `json:"state_dir"` // only in test mode

	certDir     string // the certificate and the account at Let's Encrypt
	agentSocket string
	pin         []byte   // SHA-256 of the front's certificate
	hosts       []string // of all PCs, which the page may connect to
}

var hostName = regexp.MustCompile(`^[a-z0-9-]+(\.[a-z0-9-]+)+$`)

func readConfig(path string) (*config, error) {
	c := &config{}
	if err := readJSON(path, c); err != nil {
		return nil, err
	}
	var err error
	if c.pin, err = hex.DecodeString(c.Front.CertSHA256); err != nil || len(c.pin) != sha256.Size {
		return nil, fmt.Errorf("%s: front.cert_sha256 is not 64 hex digits", path)
	}
	if !hostName.MatchString(c.Host) || c.Front.Addr == "" || c.Front.Key == "" || len(c.Origins) == 0 || c.WebRoot == "" {
		return nil, fmt.Errorf("%s: host, front.addr, front.key, origins and web_root are all needed", path)
	}
	if err := c.findFolders(); err != nil {
		return nil, err
	}
	return c, c.readHosts()
}

// findFolders sets the paths of contracts 2. A test gives its programs a folder of their own instead.
func (c *config) findFolders() error {
	if c.StateDir != "" && os.Getenv("VPC_TEST") == "1" && os.Geteuid() != 0 {
		c.certDir, c.agentSocket = filepath.Join(c.StateDir, "certs"), filepath.Join(c.StateDir, "agent.sock")
		return nil
	}
	home, err := os.UserHomeDir()
	if err != nil {
		return err
	}
	run := os.Getenv("XDG_RUNTIME_DIR")
	if run == "" {
		run = "/run/user/" + strconv.Itoa(os.Getuid())
	}
	c.certDir, c.agentSocket = filepath.Join(home, ".local/state/vpc/certs"), filepath.Join(run, "vpc/agent.sock")
	return nil
}

// readHosts takes the names of all PCs from the config.json of the page. They go into a header, so each has to look like a name.
func (c *config) readHosts() error {
	path := filepath.Join(c.WebRoot, "config.json")
	var page struct{ PCs []struct{ Host string } }
	if err := readJSON(path, &page); err != nil {
		return err
	}
	for _, pc := range page.PCs {
		if !hostName.MatchString(pc.Host) {
			return fmt.Errorf("%s: %q is no host name", path, pc.Host)
		}
		c.hosts = append(c.hosts, pc.Host)
	}
	if len(c.hosts) == 0 {
		return fmt.Errorf("%s names no PC", path)
	}
	return nil
}

// policy is the Content-Security-Policy of a page that only the given sites may show in a frame.
func (c *config) policy(ancestors string) string {
	return "default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; media-src 'self' blob:; " +
		"font-src 'self'; connect-src 'self' https://" + strings.Join(c.hosts, " https://") + " wss://" + strings.Join(c.hosts, " wss://") + "; " +
		"worker-src 'self' blob:; manifest-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors " + ancestors
}

func readJSON(path string, into any) error {
	data, err := os.ReadFile(path)
	if err != nil {
		return err
	}
	if err := json.Unmarshal(data, into); err != nil {
		return fmt.Errorf("%s: %w", path, err)
	}
	return nil
}
