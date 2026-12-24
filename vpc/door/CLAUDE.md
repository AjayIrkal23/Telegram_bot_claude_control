# `vpc/door/`: the way into this PC

`vpc-door` is a child of the agent. It keeps six idle links at the front on the server (`front/`), so that no port is open here, and serves every visitor
who comes through one: TLS with the certificate of this PC, the page, and the way to the agent's socket. Everything that a stranger sends arrives here
first. Contracts 3 and 4 of the specification hold the protocol, the paths and the headers.

## Traps

- **stdout belongs to the agent**: only `{"links": n}` lines. Everything else goes to stderr. When stdin closes, the door ends.
- **A pong is written before the next line is read.** The front relies on that to tell the last pong from the first byte for a visitor.
- **Two layers of TLS.** A `visitor` is the connection inside the link. The HTTP server puts the visitor's own TLS on it; time limits that it sets reach the
  TCP connection through both.
- **The other end has gone, the last words have not.** The agent says why it hangs up (close codes of contracts 5.5) while the browser may still be sending.
  `agentSocket` therefore turns every error of the agent into a normal end and swallows what the visitor still sends for 5 seconds. Left to itself,
  `httputil.ReverseProxy` cuts him off and the code is lost.
- **net/http waits for ever for the rest of a refused upload** when the proxy is reading it at that moment: it removes the time limit first. `movingBody.drop`
  reads the rest itself.
- **The queue in front of the agent has 32 places, and an upload holds one until its end.** `AT_ONCE` in `vpc/agent/transfer.py` (8) has to stay well below
  that. Without the queue one stranger with eight connections made nine of ten requests to the agent fail, the owner's sockets among them.
- **No `http.ServeMux`**: it answers `/tg` and `//x` with redirects. Whatever is not listed is 404, so a new file of the page beside `index.html` needs a
  line in `webFile`.
- **No `Last-Modified`**: after a step back to an older version the browser would keep its newer files.
- **A packed copy (`.br`, `.gz`) is sent without a look at the plain file.** Whoever changes a script, a style or a page after the build has to pack it anew
  or delete its copies, else browsers go on getting the old one.
- **Only `certs.keep` orders a certificate**, never a handshake. autocert would let any stranger start an order, with five failures an hour allowed.
- **64 visitors, and the front lets one address have 64.** `visitors.toGo` makes the greediest address give a place up, so that a single stranger cannot lock
  the owner out.
- `net/http` writes a line with the address of everybody who breaks off a handshake. `onlyPanics` keeps those out of the journal.

## Tests

`go vet ./... && go test -race -p 2 ./...`

They build this program and `../../front` and talk to them over local ports; with `-race` the programs are built with it too. `times_test.go` and
`slow_test.go` join the same parts in memory and run in fake time. A test there hangs when a goroutine waits for a mutex of `net/http` while time should pass:
such a case belongs on real sockets. `authority_test.go` is a small stand-in for Let's Encrypt.
