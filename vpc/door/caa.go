package main

import (
	"context"
	"encoding/binary"
	"errors"
	"io"
	"math/rand/v2"
	"net"
	"os"
	"strings"
	"time"

	"golang.org/x/net/dns/dnsmessage"
)

// Whether the CAA entry of this PC's name lets only its own account at Let's Encrypt have a certificate for it (contracts 4, RFC 8659 and 8657). Until it
// does, whoever runs the server or its DNS could get one and show a forged page.

const (
	caaType   = dnsmessage.Type(257)
	lookDaily = 24 * time.Hour
	askAgain  = time.Minute // without an answer of the DNS, then doubling to an hour
)

type caaRecord struct{ tag, value string }

// watchCAA looks at the start and once a day, and tells what it finds. Without an account or without an answer it says nothing, so what was known stays.
func watchCAA(ctx context.Context, account func(context.Context) (string, error), lookup func(context.Context) ([]caaRecord, error), say func(bool)) {
	for pause := askAgain; ; {
		wait, next := pause, min(2*pause, time.Hour)
		if url, err := account(ctx); err == nil {
			if records, err := lookup(ctx); err == nil {
				say(onlyOurs(records, url))
				wait, next = lookDaily, askAgain
			}
		}
		pause = next
		select {
		case <-time.After(wait):
		case <-ctx.Done():
			return
		}
	}
}

// onlyOurs says whether the records let this account have a certificate and nobody else. An `issue` record without an issuer allows nobody.
func onlyOurs(records []caaRecord, account string) bool {
	ours := false
	for _, r := range records {
		if !strings.EqualFold(r.tag, "issue") {
			continue
		}
		parts := strings.Split(r.value, ";")
		issuer, named := strings.TrimSpace(parts[0]), ""
		for _, part := range parts[1:] {
			if name, value, ok := strings.Cut(part, "="); ok && strings.TrimSpace(name) == "accounturi" {
				named = strings.TrimSpace(value)
			}
		}
		switch {
		case issuer == "":
		case strings.EqualFold(issuer, "letsencrypt.org") && named == account:
			ours = true
		default:
			return false
		}
	}
	return ours
}

// lookupCAA answers the CAA records that count for a name: those of the name itself, else of the first name above it that has any.
func lookupCAA(ctx context.Context, server, name string) ([]caaRecord, error) {
	for name != "" {
		records, err := askCAA(ctx, server, name)
		if err != nil || len(records) > 0 {
			return records, err
		}
		_, name, _ = strings.Cut(name, ".")
	}
	return nil, nil
}

// askCAA asks one DNS server for one name. Go's own resolver cannot ask for CAA.
func askCAA(ctx context.Context, server, name string) ([]caaRecord, error) {
	question, err := dnsmessage.NewName(name + ".")
	if err != nil {
		return nil, err
	}
	id := uint16(rand.Uint32())
	b := dnsmessage.NewBuilder(nil, dnsmessage.Header{ID: id, RecursionDesired: true})
	if err := b.StartQuestions(); err != nil {
		return nil, err
	}
	if err := b.Question(dnsmessage.Question{Name: question, Type: caaType, Class: dnsmessage.ClassINET}); err != nil {
		return nil, err
	}
	query, err := b.Finish()
	if err != nil {
		return nil, err
	}
	records, truncated, err := exchange(ctx, "udp", server, id, query)
	if err == nil && truncated {
		records, _, err = exchange(ctx, "tcp", server, id, query)
	}
	return records, err
}

func exchange(ctx context.Context, network, server string, id uint16, query []byte) (records []caaRecord, truncated bool, err error) {
	ctx, cancel := context.WithTimeout(ctx, 5*time.Second)
	defer cancel()
	conn, err := new(net.Dialer).DialContext(ctx, network, server)
	if err != nil {
		return nil, false, err
	}
	defer conn.Close()
	deadline, _ := ctx.Deadline()
	conn.SetDeadline(deadline)
	if network == "tcp" { // each message has its length in front
		query = append(binary.BigEndian.AppendUint16(nil, uint16(len(query))), query...)
	}
	if _, err := conn.Write(query); err != nil {
		return nil, false, err
	}
	var answer []byte
	if network == "tcp" {
		var length [2]byte
		if _, err := io.ReadFull(conn, length[:]); err != nil {
			return nil, false, err
		}
		answer = make([]byte, binary.BigEndian.Uint16(length[:]))
		_, err = io.ReadFull(conn, answer)
	} else {
		answer = make([]byte, 4096)
		var n int
		n, err = conn.Read(answer)
		answer = answer[:n]
	}
	if err != nil {
		return nil, false, err
	}
	return readCAA(answer, id)
}

// readCAA takes the CAA records of an answer. A name that does not exist has none; every other trouble of the server is no answer.
func readCAA(answer []byte, id uint16) (records []caaRecord, truncated bool, err error) {
	var p dnsmessage.Parser
	h, err := p.Start(answer)
	if err != nil {
		return nil, false, err
	}
	if h.ID != id || !h.Response || h.RCode != dnsmessage.RCodeSuccess && h.RCode != dnsmessage.RCodeNameError {
		return nil, false, errors.New("the DNS gave no answer")
	}
	if h.Truncated {
		return nil, true, nil
	}
	if err := p.SkipAllQuestions(); err != nil {
		return nil, false, err
	}
	for {
		record, err := p.AnswerHeader()
		if errors.Is(err, dnsmessage.ErrSectionDone) {
			return records, false, nil
		}
		if err != nil {
			return nil, false, err
		}
		if record.Type != caaType {
			if err := p.SkipAnswer(); err != nil {
				return nil, false, err
			}
			continue
		}
		raw, err := p.UnknownResource()
		if err != nil {
			return nil, false, err
		}
		if d := raw.Data; len(d) >= 2 && len(d) >= 2+int(d[1]) { // flags, length of the tag, tag, value
			records = append(records, caaRecord{string(d[2 : 2+int(d[1])]), string(d[2+int(d[1]):])})
		}
	}
}

// systemDNS is the first name server of this PC, read at each look: it changes with the network.
func systemDNS() string {
	data, _ := os.ReadFile("/etc/resolv.conf")
	for line := range strings.Lines(string(data)) {
		if fields := strings.Fields(line); len(fields) > 1 && fields[0] == "nameserver" {
			return net.JoinHostPort(fields[1], "53")
		}
	}
	return "127.0.0.53:53"
}
