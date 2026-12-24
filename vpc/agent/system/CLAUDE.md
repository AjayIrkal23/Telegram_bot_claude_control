# `vpc/agent/system/`: what the PC does and what runs on it

One module a subject; `areas/system.py` is only the table. Nothing here runs without a subscriber: no background task, no timer.

## Traps

- **A difference needs two samples** (`sampler.py`): one shared last sample for all viewers, again within 0.8 s, two samples 1 s apart after 5 s
  without one. The overview asks `procs` with `top`, which reuses a sample for 3.9 s: reading every program's `stat` is the largest cost here.
- **A protection verdict costs a walk of the whole process table** (20 ms), so `procinfo.verdicts` asks at most every 10 s and at once for a search.
  The list may lack a shield for that long; the signal itself asks anew.
- **`loginctl list-sessions --output=json` prints a table** on systemd 259: the plain list is read, first column.
- **Never connect to Docker's socket to see whether it runs**: socket activation would start a stopped Docker. `/var/run/docker.pid` is asked.
- **`/proc/net/dev`, not the two files under `/sys`**: each read of those asks the driver again, 7 ms on girni's server port.
- **pm2 is only called while its daemon lives**, else the command starts a daemon of its own; its answer holds every environment variable.
- **apt's dry run costs seconds of processor time** (6 s on mercy): `updates` keeps it until apt's lists or dpkg's state change.

## Tests

`vpc/.venv/bin/python -m pytest vpc/tests/test_system_*.py -q`. `tests/data/system/fakes.py` has a `ctx` whose unnamed commands fail the test.
No test signals a program it did not start, and none runs a power, service, container or package command.
