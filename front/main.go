// vpc-front stands on the server. It reads the name that a visitor asks for and passes his bytes on to that PC. TLS ends on the PC, so nothing that
// goes through here can be read here.
package main

import (
	"context"
	"fmt"
	"io"
	"log"
	"maps"
	"net"
	"net/http"
	"os"
	"os/signal"
	"slices"
	"strings"
	"syscall"
	"time"
)

const reportEvery = 10 * time.Minute

func main() {
	cfg, err := readConfig(os.Getenv)
	if err != nil {
		log.Fatal(err)
	}
	ctx, stop := signal.NotifyContext(context.Background(), syscall.SIGTERM, os.Interrupt)
	defer stop()
	listen := net.ListenConfig{KeepAliveConfig: net.KeepAliveConfig{Enable: true, Idle: 30 * time.Second, Interval: 15 * time.Second, Count: 4}}
	ln, err := listen.Listen(ctx, "tcp", cfg.listen)
	if err != nil {
		log.Fatal(err)
	}
	health, err := listen.Listen(ctx, "tcp", cfg.health)
	if err != nil {
		log.Fatal(err)
	}
	log.Printf("listening on %s, health on %s", ln.Addr(), health.Addr())

	f := cfg.front()
	ended := make(chan error, 2)
	go func() { ended <- f.serve(ln) }()
	go func() { ended <- healthServer().Serve(health) }()
	report := time.NewTicker(reportEvery)
	defer report.Stop()
	for {
		select {
		case <-report.C:
			log.Print(f.report())
		case err := <-ended:
			log.Fatal(err)
		case <-ctx.Done(): // the PCs see their links end at once and dial the front that comes next
			return
		}
	}
}

func healthServer() *http.Server {
	mux := http.NewServeMux()
	mux.HandleFunc("GET /healthz", func(w http.ResponseWriter, _ *http.Request) { io.WriteString(w, "ok") })
	return &http.Server{Handler: mux, ReadTimeout: 5 * time.Second, WriteTimeout: 5 * time.Second, ErrorLog: log.New(io.Discard, "", 0)}
}

// report is all that the front ever logs about its work: numbers since the last report, no address and no content.
func (f *front) report() string {
	var b strings.Builder
	fmt.Fprintf(&b, "visitors %d, refused %d, idle links", f.served.Swap(0), f.refused.Swap(0))
	for _, name := range slices.Sorted(maps.Keys(f.pools)) {
		fmt.Fprintf(&b, " %s=%d", name, f.pools[name].idleNow())
	}
	joined, idle := f.names.pools()
	for i, name := range joined {
		fmt.Fprintf(&b, " %s=%d", name, idle[i])
	}
	return b.String()
}
