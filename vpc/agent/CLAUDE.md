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
- **Answers and events of vpc-root come over one connection, and their order counts.** `RootClient._read` gives whoever waits for an answer one turn of the
  loop before it reads the next line. Wait with `call` or `within`, not with `wait_for` around `send`: up to Python 3.11 that takes a second turn, and a
  lock that came in the same piece is then over before the login or the check in front of it, which opens the session again.
- **The door cuts everybody when it ends**, also what it has not passed on yet. Whatever stops it says goodbye through `App._said` first.
- **A way back is a name.** `restore` of `ctx.guard` has to be a function of a module: after a crash only `module:function` is left of it.
- **Unlocking and locking take turns** (`Relock.turn`). Without that, a lock that ends late deletes the note of an unlock that came after it, and the
  desktop stays open. A lock that waited asks again when it has its turn (`dispatch.run(still=)`). An unlock whose browser is gone cannot ask its session
  whether it was locked meanwhile, because no lock reaches that one any more: `Relock._under_way` knows it.
- **A disk that takes nothing** leaves `Saved` as it was. So an unlock that cannot be noted is refused, and a lock never waits for the disk.
- **What goes out with every login must be sendable.** One NaN in a preference, a job or the `caps` of an area makes `dump` refuse `ready`, and no
  device gets in.
- **`_Meter` in `outbox.py` reaches into aiohttp** (`_payload_parser`, `_reader`), because aiohttp gathers a whole message before it hands it over. A new
  version of aiohttp needs `test_at_most_8_kib_before_the_login`.
- **An area that blocks the event loop stops everything**, also the clock of a change. Files and libraries that wait belong into a thread. After 20 s
  without a sign from the loop (`watchdog.py`) systemd kills the agent and starts it again, and the start takes back what was not kept.
- **The waits of the core follow `app.clock`**, which a test moves; the pings of the sockets and the pauses between readings are real time.
- **Terminals and screens end with their rpc connection**, because vpc-root says only for that one when the unlock is over.
- **Use puts the idle lock off, so nothing that a page does by itself may count as use** (`session.used`). An action counts when it leaves an audit line;
  the exceptions stand in `dispatch.py` (`PASTES`, `QUEUE`), and what a terminal answers by itself in `sockets.py` (`ANSWERS`). A page that asks for a
  logged action on a timer or out of a queue would keep an unattended computer unlocked for hours.
- **A preference (`vpc.prefs.set`) reaches the page only after the unlock**, because he may type a password into a saved command or a key of his own. What a
  locked page needs stands in `WHILE_LOCKED` in `session.py` and once more in `web/src/core/net/state.ts`, where the page forgets the rest at the lock.
- **`known.py` tells the door as well** for which addresses places are kept, over the door's stdin: the door sees no login and forgets the list when it ends.
- **Paste only through `Tmux.paste`**: tmux 3.2a dies of a paste into a pane that has ended, and every session with it.
- **An error of tmux does not mean that there are no terminals.** Only the sentences of `NOTHING` in `term/tmux.py` do.
- **The folder of a terminal goes through `env -C`**, never through the `-c` of tmux, which reads it as a format.
- **A topic is read again after an action of its area** (`Topics.reread`, which wraps the handlers of the areas); a stream that failed starts anew
  after 10 s, so a stream has to be fit to begin again. What vpc-root runs itself wakes no topic.
- **`needs_unlock` and `may_see` (`access.py`) are two questions.** The first is what a locked Telegram page is shown unasked (changes, questions of
  the PC); `may_see` adds a browser that only signed in with the password, which watches level L and is shown nothing else.
- **A `req` or `root` with a `rid` that changes something is finished even when its line breaks** (`answers.py`). A new action without an audit line
  that only looks belongs in `QUERIES` there; a test goes over the registry.
- **A socket that has said nothing may be cut for a newcomer** (`places.py`), when all places are taken. Whoever has proven itself calls
  `ws.trusted()`, which also lifts the 8 KiB; `app.peers.serve` has to do that after the first right `mac`.

## Files on their way (`transfer*.py`, contracts 15 and 22.6)

- **The checksum stands in two languages**: `vpc/common/files/checksum.py` (the agent has it through `transfersum.py`, vpc-root compares with it too)
  and `web/src/areas/files/transfers/lib/sum.ts`. Both test the same bytes against the same result; change neither alone.
- **`X-Offset` other than what is there is answered with the size, not with an error.** An empty body with offset 0 is therefore the question how much came.
- **An upload as root is checked by vpc-root**, on its disk, also what an earlier try brought, and it answers `checked: true`. For a file that comes in
  one go the agent counts too and holds the last piece back until the sum fits; after a break it has not seen the first part.
- **A copy to the other PC goes only to a host of `pcs.json`.** The page gives the name of the PC and the bare tokens; `transferpush.py` puts the address
  together. An address that comes from a page would send his files to a stranger.
- **A password in the arguments of a signed action must not get into a row, a job or a log.** `signed.py` hands arguments on for two actions only, and
  `test_transfer_book.py` watches over it.
- **aiohttp cancels the writer of a request body without waiting for it**, so a thread that reads a file for a body owns its own duplicate of the
  descriptor (`transferpush._read`).
- **An upload whose answer got lost is asked for again**: `transferagain.py` says "saved" once more to who has its address and its sum. Without that the
  page takes its own file for somebody else's.
- **vpc-root refuses an audit detail with more than `act`, `args` and `code`.** The stand-in of `World` checks each line with the real `ops.log`.

## Tests

`vpc/.venv/bin/python -m pytest vpc/tests/test_agent_core_*.py -q`. `test_agent_core_world.py` holds a `World`: the real agent on private sockets, a
vpc-root that answers as the contracts say, and a browser; the tests of an area can use it too (`World(areas={"files": module})`).
`vpc/tests/e2e/test_skeleton.py` joins the real front, door, vpc-root and agent.
