# `vpc/`: the app Docketrun Assist

One app for each of his PCs, beside the bot of the folder above. A phone in Telegram, or a browser, reaches a PC through the door
(`door/`, Go) and the front on his server (`../front/`, Go). `agent/` is the service of the user, `root/` the service that decides who
may do what and runs what needs root; `common/` holds what both use (the registry of actions, the list of PCs, masks, files).
`screen/` and `talk/` are programs of their own, `web/` is the page, `install/` with `release.py`, `deb/` and `systemd/` the setup,
`server/` the owner's tools for the front. Folders with traps of their own have a `CLAUDE.md`.

## Decisions that the code does not explain

- **The specification of the project fixes names, ids, levels and texts** (its contracts, the numbers in the code comments). One that is
  wrong is reported, not changed or worked around. `test_common_registry_doc.py` reads its tables 10.3, 10.4, 16, 17 and 27.6.
- **`root/` and `install/` use the standard library and `cryptography` 3.4.8**, the one of Ubuntu: what runs as root takes nothing from
  a package index. Everything runs on Python 3.10 to 3.14.
- **No code asks for the name of a PC, and none reads `pcs.json`** of this folder: it is the list of the tests. An installed PC has
  `/etc/vpc/pcs.json`, which `vpc-root` writes (read it through `common/pcs.py`).
- **A new action** stands in `common/actions/`, has `by: "A"` (a handler of an area of the agent) or `"R"` (a verb of root), and a test of
  its package names it: `test_whole.py` fails otherwise. A browser that only signed in is refused everything that `LOOK_ONLY` of the
  registry does not name.
- **A source file has at most 250 lines.** No test is deleted, skipped or loosened to get green.

## How it is tested

From the folder above, with the venv of this folder; name the files of the area, never the whole suite (it fills the memory):

- `vpc/.venv/bin/python -m pytest -q vpc/tests/test_<area>_*.py`; `tests/conftest.py` hides the settings of the PC that runs them, and
  its fixture `tmux` is a server of the test's own.
- Python 3.10: the same files under `/usr/bin/python3` with `requirements.txt` and `cryptography==3.4.8`.
- The whole registry: `vpc/tests/test_whole.py` with `test_common_registry*.py`.
- Through all layers (needs Go; real front, door, `vpc-root` and agent): `tests/e2e/test_skeleton.py`, `test_login_whole.py`,
  `test_login_attacks.py` (two minutes), `tests/e2e/test_talk*.py`.
- Root alone: `tests/fixtures/rootlab.py` is a real `vpc-root` in the test's process; two of them are two PCs (`test_peer_root_*.py`).
- The chat drawn and every button pressed: `.venv/bin/python -m pytest -q vpc/tests/chatlook` (the bot's venv).
- Page: `vpc/web/check.sh <area>`. Go: `go vet ./... && go test -p 2 ./...` in `front/` and `vpc/door/`.
- Setup on whole machines: `tests/machines/CLAUDE.md`.

A test client that does not read its socket is cut by the agent's ping after half a minute: open a phone when it is used.
