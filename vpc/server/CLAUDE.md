# `vpc/server/`: the owner's tools for the app on the server

`keys.py` makes and changes the keys in `~/.config/vpc-front` of the PC where the server was set up (install.md 2 of the specification).
`update_front.py` puts `front/` and those settings on the one app `vpc-front` of Coolify. Neither goes into the release (`release.py`).

## Traps

- **A real call changes production.** `update_front.py --go` and `--back` only after the owner's word for that deploy; without them nothing
  is sent. The tests talk to stand-ins (`--api`, `--front`, `--state`, `--token-file`), never to the server.
- **Nothing secret on screen**, also in errors: Coolify's error text can repeat what was sent, so only its status code is printed.
- **`keys.py` keeps what stands there** and only adds; `--init` is the one call that makes a certificate, because every PC pins it.
- Tests: `vpc/tests/test_server_keys.py` (runs the real front with what `keys.py` writes) and `test_server_update_front.py`.
