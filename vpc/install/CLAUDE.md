# `vpc/install/`: the setup

`main.py` runs as him and asks, in a page of its own or in the terminal. What changes the PC is done by `rootpart.py`, as root, in a unit
of its own. `plan.py` says what a kind of run does (pure), `run.py` carries it out. `release.py` (through `vpc/release.sh`) packs what is
installed below `/opt/vpc`; the units are in `vpc/systemd/`, the package scripts in `vpc/deb/`.

## Traps

- **Never run a setup on a PC that is in use**: it changes units, `/etc`, `/opt/vpc` and the bot. `main.py --dry-run` changes nothing.
- **The root part takes answers, never steps.** It makes the plan from its own copy and checks each step against `calls.py`, which names
  what may be called and where each call may write. A new step goes there too.
- **The way back of a step is in the journal before the step runs** (`journal.py`), and every call may be done twice: a run is cut off by
  errors, shutdowns and power cuts, and either goes on or puts back. A removal only goes on, and deletes its own program last.
- **A file is written beside its place, synced and renamed** (`fileops.py`).
- **No secret in an argument, the environment, the journal or the log.** The password is asked once; kind and answers go in by stdin.
- **The release ships only the root modules that the bot and the app reach** (`release.modules`): the root of the repository also holds
  simulators of the tests. A new module is shipped once something imports it.
- **An older build only removes or goes back**; anything else needs a person who confirms it (28.6).
- Standard library and `cryptography` 3.4.8 only.

## Tests

`vpc/.venv/bin/python -m pytest -q vpc/tests/test_install_*.py vpc/tests/test_release.py`, with the stand-ins of `tests/installfakes*.py`;
`VPC_SLOW=1` also builds the page and the door. What only a whole machine shows runs in `tests/machines/` (its own `CLAUDE.md`).
A way back is tested on the PC of `tests/test_install_truth.py`: its `systemctl` does what the real one does (`start` of what
runs does nothing, a boot starts what is enabled), which the simple stand-in does not.
