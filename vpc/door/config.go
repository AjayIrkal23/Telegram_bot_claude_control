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
		Join       string // lets a name in that the server's list does not hold (27.2); a secret like the key
	}
	Origins  []string
	Acme     struct{ Email, Directory string }
	WebRoot  string `json:"web_root"`
	StateDir string `json:"state_dir"` // only in test mode
	DNS      string `json:"dns"`       // only in test mode: the DNS that is asked for the CAA entry
	// The files that vpc-root writes anew when the list of PCs changes (27.1). Where one is not named, what the settings and web_root say holds.
	PCsFile      string `json:"pcs"`
	PageFile     string `json:"page"`
	ManifestFile string `json:"manifest"`

	certDir             string // the certificate and the account at Let's Encrypt
	agentSocket         string
	pin                 []byte   // SHA-256 of the front's certificate
	hosts               []string // of all PCs in the config.json of web_root
	pcs, page, manifest *kept    // nil where the settings name no file
	dns                 func() string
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
	if c.PCsFile != "" {
		c.pcs = &kept{path: c.PCsFile, list: pageOrigins}
	}
	if c.PageFile != "" {
		c.page = &kept{path: c.PageFile, list: pageHosts}
	}
	if c.ManifestFile != "" {
		c.manifest = &kept{path: c.ManifestFile, list: aManifest}
	}
	return c, c.readHosts()
}

// findFolders sets the paths of contracts 2. A test gives its programs a folder of their own instead, and asks no DNS but the one that it names.
func (c *config) findFolders() error {
	if c.StateDir != "" && os.Getenv("VPC_TEST") == "1" && os.Geteuid() != 0 {
		c.certDir, c.agentSocket = filepath.Join(c.StateDir, "certs"), filepath.Join(c.StateDir, "agent.sock")
		if c.DNS != "" {
			c.dns = func() string { return c.DNS }
		}
		return nil
	}
	c.dns = systemDNS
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

// readHosts takes the names of all PCs from the config.json of web_root. Where page.json is named, that one counts, and an installed PC has no other.
func (c *config) readHosts() error {
	path := filepath.Join(c.WebRoot, "config.json")
	data, err := os.ReadFile(path)
	if err == nil {
		if c.hosts, err = pageHosts(data); err != nil {
			err = fmt.Errorf("%s: %w", path, err)
		}
	}
	if c.PageFile == "" {
		return err
	}
	if c.hosts == nil {
		c.hosts = []string{c.Host}
	}
	return nil
}

// origins are the pages whose sockets, uploads and downloads this PC takes.
func (c *config) origins() []string {
	if _, listed, _ := c.pcs.get(); listed != nil {
		return listed
	}
	return c.Origins
}

// policy is the Content-Security-Policy of a page that only the given sites may show in a frame.
func (c *config) policy(ancestors string) string {
	_, hosts, _ := c.page.get()
	if hosts == nil {
		hosts = c.hosts
	}
	return "default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; media-src 'self' blob:; " +
		"font-src 'self'; connect-src 'self' https://" + strings.Join(hosts, " https://") + " wss://" + strings.Join(hosts, " wss://") + "; " +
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
