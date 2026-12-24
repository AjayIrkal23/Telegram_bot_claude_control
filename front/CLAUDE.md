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
- **The newest link goes first.** After a change in its network a PC has up to six links here that are dead and still count as idle for a minute.
- **Two counts per address.** Visitors count at once; PCs only when they fail. The owner at home shares one address with his PC, and a crowd of visitors
  there must not keep the PC's links out.
- **The key is hashed as text**: `PC_KEYS` holds what `printf %s "$key" | sha256sum` says, not the hash of the 32 bytes that the 64 digits stand for.
- **Socket buffers are small on purpose** (64 KB). The container has 256 MB and the kernel counts its buffers in; Traefik stands on the same machine, so
  small ones cost no speed.
- **Alpine, not `scratch`**: Coolify asks `/healthz` with `wget` inside the container.
- Only the standard library. The parser of the ClientHello is Go's own TLS server, stopped before it answers.

## Tests

`go vet ./... && go test -race -p 2 ./... && ./check-image.sh`

`times_test.go`, `stream_test.go` and `ends_test.go` run in fake time with the real limits, on connections in memory (`memconn_test.go`, a copy lies in
`vpc/door`). Their bubble panics when a goroutine is left behind, so a test there also is a test for leaks. `crowd_test.go` uses real sockets and counts
goroutines and files; nothing in this package may run in parallel with it.
