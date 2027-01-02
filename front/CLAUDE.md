# `front/`: the program on the server

`vpc-front` runs in a container on the Docketrun server, behind its Traefik, which passes TCP on by server name. It reads the name in a visitor's
first TLS message and copies his encrypted bytes to a link that the PC of that name keeps open (`vpc/door`). TLS ends on the PC: a key, a certificate
or a readable byte of a visitor has no business here, and neither has his address in a log.

The protocol between front and door is contracts 3 of the specification. The two are updated at different times, so a new front has to get on with the
door that runs on the PCs now, and the other way round.

## Traps

- **Endings.** When one direction ends, also with an error, the other gets 5 seconds to finish, and what the visitor still sends is read and thrown away.
  Closing at once looks simpler and loses the end of an answer: the kernel destroys what is on its way when a socket with unread bytes is closed.
- **A pong after the open line.** Ping and visitor can pass each other on the way. The front counts the pongs that it is owed and takes them off before the
  first byte for the visitor. That works because the door writes a pong before it reads its next line.
- **The newest link that owes no pong goes first, and one whose pong is more than 500 ms late goes to nobody.** After a change in its network a PC has up to
  six links here that are dead without anybody having heard of it. So a new link makes the older ones answer, within the 10 s that a visitor would give them
  and not the 60 s of silence. The app comes back with more sockets at once than there are links: who got a dead one sat on it for 10 s and was hung up
  on, so he waits instead, for the next link or for that pong (`pool.go` `best`, `answered`).
- **A silent link is exchanged once** (`move.go`). Before the PC is back nobody knows that its links are dead. A visitor who has heard nothing for 2 s
  gets his open line and hello again, on an idle link on which the PC has been heard since (the other links are asked for that). Only while he has said
  nothing beyond his hello: in TLS he says no more before the answer, so nothing can happen twice. A link that the PC closes is a refusal (its limits per
  address) and is not exchanged.
- **Two counts per address.** Visitors count at once; PCs only when they fail. The owner at home shares one address with his PC, and a crowd of visitors
  there must not keep the PC's links out. 16 open connections of one address for one PC is also his own limit (contracts 7), as at the door.
- **The key is hashed as text**: `PC_KEYS` holds what `printf %s "$key" | sha256sum` says, not the hash of the 32 bytes that the 64 digits stand for.
- **Two kinds of names** (contracts 27.2). Those of `PC_KEYS` take only their key. With `JOIN_KEYS` a PC also comes in under `nameFor(key, DOMAIN)`
  alone, with limits of its own (`names.go`; neither count of new names holds in the first 10 minutes after a start). Only a line whose join secret is
  right is ever told why (`{"ok":false,"why"}`), and that is no failure of its address; everything else is closed without a word (`greet.go`).
  `vpc/install/line.py` computes the same name.
- **Socket buffers are small on purpose** (32 KB in each direction). The container has 256 MB and the kernel counts its buffers in; Traefik stands on the
  same machine, so small ones cost no speed. With 16 KB the kernel drops whole packets and uploads stand still.
- **Every PC gets its certificate through here**, by TLS-ALPN-01. Traefik answers that challenge itself when one of its certificate resolvers uses
  `tlsChallenge`, and then no door gets a certificate (the fix then is `allowACMEByPass` on its HTTPS entry point).
- **Alpine, not `scratch`**: Coolify asks `/healthz` with `wget` inside the container.
- Only the standard library. The parser of the ClientHello is Go's own TLS server, stopped before it answers.

## Tests

`go vet ./... && go test -race -p 2 ./... && ./check-image.sh`

`times_test.go`, `stream_test.go`, `ends_test.go`, `fair_test.go`, `probe_test.go`, `move_test.go`, `keep_test.go` and parts of `names_test.go` and `names_rules_test.go` run in
fake time with the real limits, on connections in memory (`memconn_test.go`, a copy lies in `vpc/door`). Their bubble panics when a goroutine is left behind, so a test there
also is a test for leaks. A PC there answers pings for ever: give a read that may never end a deadline, or a broken front hangs the run.
`crowd_test.go` uses real sockets and counts goroutines and files; nothing in this package may run in parallel with it. `main_test.go` starts the program
itself (the test binary with `VPC_FRONT_IS_ME`). `check-image.sh` needs docker. Fuzz with `-fuzzminimizetime 20x`: without it `FuzzHello` spends its time on
making the first find smaller and tries nothing new.
