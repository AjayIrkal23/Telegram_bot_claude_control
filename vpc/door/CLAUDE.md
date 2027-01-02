# `vpc/door/`: the way into this PC

`vpc-door` is a child of the agent. It keeps six idle links at the front on the server (`front/`), so that no port is open here, and serves every visitor
who comes through one: TLS with the certificate of this PC, the page, and the way to the agent's socket. Everything that a stranger sends arrives here
first. Contracts 3 and 4 of the specification hold the protocol, the paths and the headers.

## Traps

- **stdout belongs to the agent**: only `{"links": n}` lines (with `"why"` while the front refuses the join) and `{"caa": bool}` (`report.go`).
  Everything else goes to stderr. When stdin closes, the door ends.
- **The list of PCs changes while the door runs.** Where `agent.json` names `pcs`, `page` or `manifest`, those files of vpc-root hold the origins, the
  CSP hosts, `/config.json` and the manifest (`kept.go`), looked at with each request; an installed `web_root` has no `config.json`. A file that is of
  no use keeps the last good one. `/ws/peer` takes only the own host as `Origin`; the limits on who has not shown who he is are the agent's.
- **The CAA question is written by hand** (`caa.go`), Go's resolver cannot ask it. A test door asks only the DNS that its settings name in `dns`, never
  the one of the PC.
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
- **Only `certs.keep` orders a certificate**, never a handshake: any stranger could start one, with five failures an hour allowed. It orders only while a link
  stands, because Let's Encrypt comes through one, and goes on trying to save a certificate that a full disk did not take: the next start would order again,
  and there are five a week.
- **One trouble with the front is one line in the journal**, until a link stands again. Errors name the local port, another one at each try; `links.note` takes
  it out. Whoever adds something that changes to such an error fills the journal: six links fail every few seconds.
- **Do not put `autocert.Manager` back.** It takes a certificate that the PC's clock does not believe in for none and orders another, and its renewal timer
  stands still while the PC sleeps. `cert.go` serves what lies on the disk whatever the clock says and looks every 10 s whether it runs out; `order.go` asks
  Let's Encrypt for the time before it orders. Only `autocert.DirCache` is used, so the files keep their names and `--account` works on them.
- **A sleep is noticed by `/proc/uptime`** going on while Go's clock stood (`wake.go`), and is treated like `SIGHUP`. The time of day is no measure: it can
  be set. A network that changes at the PC without a sleep is noticed when the links have been silent for 60 s.
- **512 visitors, 16 of one address**, and the last quarter of the places only for addresses that the agent names over stdin (contracts 7). When strangers
  have filled theirs, the address with most gives one up (`visitors.room`). A test that needs more than 16 visitors comes from several addresses.
- `net/http` writes a line with the address of everybody who breaks off a handshake. `onlyPanics` keeps those out of the journal.

## Tests

`go vet ./... && go test -race -p 2 ./...`

They build this program and `../../front` and talk to them over local ports; with `-race` the programs are built with it too. `times_test.go` and
`slow_test.go` join the same parts in memory and run in fake time. A test there hangs when a goroutine waits for a mutex of `net/http` while time should pass:
either the mutex is kept free (an answer passed on by `ReverseProxy` needs a first piece and a pause before it may stall) or the case belongs on real
sockets. `authority_test.go` is a small stand-in for Let's Encrypt.
