# `vpc/agent/system/`: what the PC does and what runs on it

One module a subject; `areas/system.py` is only the table. Nothing here runs without a subscriber but `course.py`, which reads
`/proc/stat` every 6 s from the agent's start so that the overview's curve is full. Add no second one.

## Traps

- **A difference needs two samples** (`sampler.py`): one shared last sample for all viewers, again within 0.8 s, two samples 1 s apart after 5 s
  without one. The overview asks `procs` with `top`, which reuses a sample for 3.9 s: reading every program's `stat` is the largest cost here.
  So a program that has not run for 4 s is read again after 5 s only (`procs._take`), and a share is over the time since its own last reading.
  After an action that changes what a row shows, call `procs.reread(pid)`.
- **A protection verdict costs a walk of the whole process table** (20 ms), so `procinfo.verdicts` asks at most every 10 s and at once for a search.
  The list may lack a shield for that long; the signal itself asks anew.
- **`loginctl list-sessions --output=json` prints a table** on systemd 259: the plain list is read, first column.
- **Never connect to Docker's socket to see whether it runs**: socket activation would start a stopped Docker. `containers.running()` comes before
  every use of the socket, also for a page that is still open.
- **Linux keeps priority and disk class for each thread**: with the program's number alone only its first thread changes (`signals._threads`).
- **`exec` keeps number and start of a program**, so `procinfo` compares the kernel's name as well and reads the rest again after 30 s.
- **The list of unit files costs 2 s on girni**: it is kept, and read again as soon as one of `services.FOLDERS` changes.
- **A service can switch the PC off** (`systemd-poweroff.service`; the user's `systemd-exit.service` ends the desktop): refusing targets is not
  enough, `services._ends_all` looks at what a unit pulls in, at its `SuccessAction` and at what it stands `Before` (`nvidia-suspend.service`
  pulls in nothing). The user's `gnome-session*` units end the desktop by their own command: the table in `common/protect_rules.py` names them.
- **`/proc/net/dev`, not the two files under `/sys`**: each read of those asks the driver again, 7 ms on girni's server port.
- **pm2 is only called while its daemon lives**, else the command starts a daemon of its own; its answer holds every environment variable.
- **apt's dry run costs seconds of processor time** (6 s on mercy): `updates` keeps it until apt's lists or dpkg's state change. It
  runs in a task of its own, because `agent/topics.py` gives a read up after 30 s and that would end apt each time.
- **journalctl counts `-n` before `--grep`**: a follow with a search would only look at the last 200 lines. `journal.py` searches the
  journal as a page first and follows behind it (17 to 29 s on girni for a rare word). The place to go on from comes from the same filters: up to
  systemd 255 `--after-cursor` leaves out one line when the cursor's own line does not fit them.
- **A follow's journalctl can die** on a rotated or damaged file (`Failed to iterate through journal`, seen on girni): it is started
  again behind the last line.

## Tests

`vpc/.venv/bin/python -m pytest vpc/tests/test_system_*.py -q`. `tests/data/system/fakes.py` has a `ctx` whose unnamed commands fail the test.
No test signals a program it did not start, and none runs a power, service, container or package command.
