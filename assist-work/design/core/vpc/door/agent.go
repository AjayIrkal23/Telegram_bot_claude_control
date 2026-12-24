package main

import (
	"context"
	"io"
	"log"
	"net"
	"net/http"
	"net/http/httputil"
	"strings"
	"time"
)

// agentProxy passes sockets, downloads and uploads on to the agent.
func agentProxy(dial func(context.Context) (net.Conn, error)) *httputil.ReverseProxy {
	return &httputil.ReverseProxy{
		Rewrite: func(p *httputil.ProxyRequest) {
			p.Out.URL.Scheme, p.Out.URL.Host, p.Out.URL.RawPath = "http", "agent", ""
			p.Out.Trailer = nil // headers that come after the body, past the next lines
			if p.Out.Method != http.MethodPut {
				p.Out.Body, p.Out.ContentLength = nil, 0
			}
			h := p.Out.Header
			for name := range h {
				if len(name) >= 6 && strings.EqualFold(name[:6], "X-Vpc-") {
					delete(h, name)
				}
			}
			h.Set("X-Vpc-Addr", p.In.RemoteAddr)
			if strings.HasPrefix(p.Out.URL.Path, "/ws/") {
				h.Del("Sec-Websocket-Extensions") // no compression: a small message can unpack to a huge one
			} else {
				h.Del("Connection") // only the sockets may turn a request into something else
				h.Del("Upgrade")
			}
		},
		Transport: &queue{make(chan struct{}, 32), &http.Transport{
			DialContext: func(ctx context.Context, _, _ string) (net.Conn, error) {
				conn, err := dial(ctx)
				if err != nil {
					return nil, err
				}
				return agentConn{conn}, nil
			},
			DisableKeepAlives:     true, // a new connection costs nothing here, and an old one could just be closing
			DisableCompression:    true,
			ResponseHeaderTimeout: stall,
		}},
		ModifyResponse: func(r *http.Response) error {
			for _, name := range []string{"Strict-Transport-Security", "X-Content-Type-Options", "Referrer-Policy", "Content-Security-Policy",
				"Access-Control-Allow-Origin", "Vary", "X-Frame-Options", "Server"} {
				r.Header.Del(name) // the door sets these itself or does not want them
			}
			if strings.HasPrefix(r.Request.URL.Path, "/dl/") && r.StatusCode < 300 && !strings.HasPrefix(r.Header.Get("Content-Disposition"), "attachment") {
				r.Header.Set("Content-Disposition", "attachment") // a file from the PC, shown as a page of ours, could use the key of the device
			}
			if socket, ok := r.Body.(io.ReadWriteCloser); ok && r.StatusCode == http.StatusSwitchingProtocols {
				r.Body = &agentSocket{socket, r.Request.Context().Value(connKey{}).(net.Conn)}
			}
			return nil
		},
		ErrorHandler: func(w http.ResponseWriter, _ *http.Request, _ error) { // the error could name a path with a token
			http.Error(w, "the agent does not answer", http.StatusBadGateway)
		},
		ErrorLog: log.New(io.Discard, "", 0),
	}
}

// queue lets only some downloads and uploads at a time wait for the agent's answer. A stranger can ask for thousands a second with tokens that he made up; the
// kernel keeps 128 connections for the agent and refuses the rest, also the owner's sockets. Those pass beside the queue: each is a visitor of its own, and
// there are only 64. What has been answered does not count, so that nobody holds a place by reading slowly.
type queue struct {
	places chan struct{}
	agent  http.RoundTripper
}

func (q *queue) RoundTrip(r *http.Request) (*http.Response, error) {
	if !strings.HasPrefix(r.URL.Path, "/ws/") {
		select {
		case q.places <- struct{}{}:
			defer func() { <-q.places }()
		case <-r.Context().Done():
			return nil, r.Context().Err()
		}
	}
	return q.agent.RoundTrip(r)
}

// agentConn is a connection to the agent that is never broken for the one who writes. An error there means that the agent takes nothing more; what it has said
// before, or that it said nothing, is for the one who reads. net/http by itself drops an answer that comes before the end of an upload.
type agentConn struct{ net.Conn }

func (c agentConn) Write(p []byte) (int, error) {
	c.Conn.Write(p)
	return len(p), nil
}

// agentSocket is the agent's end of a WebSocket. When the agent hangs up, its last words still have to reach the visitor: what he goes on sending is thrown
// away, and he has a few seconds to hang up too. A socket may be quiet for as long as it likes; only a piece that nobody takes ends it.
type agentSocket struct {
	io.ReadWriteCloser
	visitor net.Conn
}

func (s *agentSocket) Read(p []byte) (int, error) {
	n, err := s.ReadWriteCloser.Read(p)
	s.visitor.SetWriteDeadline(time.Now().Add(stall)) // the proxy writes to him what it has read here, before it reads again
	if err != nil {
		s.visitor.SetReadDeadline(time.Now().Add(linger))
		err = io.EOF // also when the agent closed with unread bytes: the proxy would cut the visitor off at once for any other error
	}
	return n, err
}
