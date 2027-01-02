// vpc-door is the way into this PC. It keeps links at the front on the server, so that no port is open here, and serves every visitor who comes through one
// with the TLS certificate of this PC, the files of the page and three sockets, a download and an upload that belong to the agent.
package main

import (
	"context"
	"crypto/tls"
	"flag"
	"fmt"
	"log"
	"net"
	"os"
	"os/signal"
	"path/filepath"
	"syscall"
)

func main() {
	hangUp := make(chan os.Signal, 1)
	signal.Notify(hangUp, syscall.SIGHUP) // first of all: without this the signal ends the program
	log.SetFlags(0)                       // the journal has the time
	log.SetPrefix("vpc-door: ")
	home, _ := os.UserHomeDir()
	settings := flag.String("config", filepath.Join(home, ".config/vpc/agent.json"), "settings of this PC")
	account := flag.Bool("account", false, "print the address of the account at Let's Encrypt, for the CAA entry, and end")
	testCert := flag.String("test-cert", "", "for tests: a certificate in place of one from Let's Encrypt")
	testKey := flag.String("test-key", "", "for tests: its key")
	frontAddr := flag.String("front-addr", "", "for tests: the front, in place of the one in the settings")
	flag.Parse()

	c, err := readConfig(*settings)
	if err != nil {
		log.Fatal(err)
	}
	if *frontAddr != "" {
		c.Front.Addr = *frontAddr
	}
	ctx, stop := signal.NotifyContext(context.Background(), syscall.SIGTERM, os.Interrupt)
	defer stop()
	if *account {
		url, err := accountURL(ctx, c)
		if err != nil {
			log.Fatal(err)
		}
		fmt.Println(url)
		return
	}

	web, err := newWeb(c, func(ctx context.Context) (net.Conn, error) {
		return new(net.Dialer).DialContext(ctx, "unix", c.agentSocket)
	})
	if err != nil {
		log.Fatal(err)
	}
	guests := newVisitors()
	links := newLinks(c, guests.add, os.Stdout)
	var secure *tls.Config
	if *testCert != "" {
		cert, err := tls.LoadX509KeyPair(*testCert, *testKey)
		if err != nil {
			log.Fatal(err)
		}
		secure = &tls.Config{Certificates: []tls.Certificate{cert}}
	} else {
		certs := newCerts(c)
		secure = certs.tlsConfig()
		go certs.keep(ctx, links.standing)
		if c.dns != nil {
			go watchCAA(ctx, certs.accountAddress, func(ctx context.Context) ([]caaRecord, error) { return lookupCAA(ctx, c.dns(), c.Host) }, links.caa)
		}
	}
	go func() { log.Fatal(web.server(secure).ServeTLS(guests, "", "")) }()
	go func() { // the agent holds this pipe: when it ends, however it ends, the door closes
		guests.hear(os.Stdin)
		stop()
	}()
	go watchSleep(ctx, sinceStart, func() {
		select {
		case hangUp <- syscall.SIGHUP: // after a sleep the same as after a change of the network
		default:
		}
	})

	for ctx.Err() == nil {
		// One round lasts until the network has changed or the PC has slept. Then nothing of the old one stays: no link, no visitor, no pause before
		// the next try. Go asks the DNS anew for every connection, so there is no answer to forget.
		round, end := context.WithCancel(ctx)
		ended := make(chan struct{})
		go func() {
			links.run(round)
			close(ended)
		}()
		select {
		case <-hangUp:
		case <-ctx.Done():
		}
		end()
		<-ended
		guests.hangUp()
	}
}
