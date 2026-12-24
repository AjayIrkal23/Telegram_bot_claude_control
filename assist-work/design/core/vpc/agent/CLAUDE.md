# `vpc/agent/`: the service of the user

`vpc-agent` (`main.py`) speaks with the browser through the door, asks vpc-root before it does anything, and runs the areas (`areas/<name>.py`). What
an area gets and has to define stands at the top of `context.py`; the messages stand in contracts 4 to 18 of the specification. `app.py` joins the
parts and says what each event of vpc-root means for them.

## Traps

- **A lost connection cancels its handler** (`handler_cancellation`), and it may do so while the handler is already in its `finally`. What has to happen at
  the end stands before the first `await` there, or in a task of its own (`app.spawn`). An `await` in between leaves a screen counted as open for ever,
  and then the desktop is never locked again.
- **A thread cannot be cancelled.** `env.in_thread` waits for it. Closing a file under a thread that still writes to it hits whatever got the number next.
- **Signed actions keep their order** because `Signed.act` awaits nothing before it writes to vpc-root.
- **A way back is a name.** `restore` of `ctx.guard` has to be a function of a module: after a crash only `module:function` is left of it.
- **Unlocking and locking take turns** (`Relock.turn`). Without that, a lock that ends late deletes the note of an unlock that came after it, and the
  desktop stays open.
- **`_Meter` in `outbox.py` reaches into aiohttp** (`_payload_parser`, `_reader`), because aiohttp gathers a whole message before it hands it over. A new
  version of aiohttp needs `test_at_most_8_kib_before_the_login`.
- **An area that blocks the event loop stops everything**, also the clock of a change. Files and libraries that wait belong into a thread. After 20 s
  without a sign from the loop (`watchdog.py`) systemd kills the agent and starts it again, and the start takes back what was not kept.
- **The waits of the core follow `app.clock`**, which a test moves; the pings of the sockets and the pauses between readings are real time.
- **Terminals and screens end with their rpc connection**, because vpc-root says only for that one when the unlock is over.

## Tests

`vpc/.venv/bin/python -m pytest vpc/tests/test_agent_core_*.py -q`. `test_agent_core_world.py` holds a `World`: the real agent on private sockets, a
vpc-root that answers as the contracts say, and a browser; the tests of an area can use it too (`World(areas={"files": module})`).
`vpc/tests/e2e/test_skeleton.py` joins the real front, door, vpc-root and agent.
