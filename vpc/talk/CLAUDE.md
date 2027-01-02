# `vpc/talk/`: talking with the people at a PC

One child `main.py` for each conversation (SPEC talk 5.6), under `/usr/bin/python3`. `session.py` (phases, and the one
place that opens the microphone), `session_line.py` (socket or direct line: `wire.py`, `line.py`), `notice.py`, `tone.py`,
`chain.py` (GStreamer) with `chain_ref.py` and `echo.py`. `wire`, `echo` and `chain_ref` import no `gi`.

## Decisions

- **The microphone is open only after the tone, while the notice stands and while the app gives signs of life.** Every
  new opening rings again, also after "Switch the microphone on": through the live screen that button can be pressed
  from afar. "Closed" is an ended recording.
- **The notice is `transient`**: GNOME says nothing when Super+N and Escape hide a banner, but it takes a transient
  notice away then and reports it closed, so it is sent again. Do not send it by the clock instead: every new notice
  slides in anew. Its number goes to the agent, which takes it away after a crash (GNOME keeps it).
- **The sockets of the devices are watched by the agent** (`areas/talk_child.py`): the sound server changes a socket
  under the device's name, which this program cannot see.
- **The times here are `CLOCK_BOOTTIME`**: `time.monotonic` stands while the PC sleeps.
- **Echo by `libspeexdsp` through ctypes**, with a hold-back: GStreamer's `webrtcdsp` took only 7 dB away, and
  PulseAudio's `module-echo-cancel` puts devices into the sound server that others use.
- **No `media.role` on any stream**: some PCs silence every other program for the role "phone".
- **Two names are watched**, `org.gnome.Shell` and `org.freedesktop.Notifications`: a shell that starts anew loses its
  notices without a word, while the notification name stays with a helper (`gjs`).

## Traps

- **GNOME 42 and a notice**: changed in place (`replaces_id`) it loses its buttons, and after a banner is closed the
  next one is drawn only when another notice arrives. So the old one is closed first, then a new one is sent. It draws
  no banner while another critical one stands, and none for the one sent again after a "Clear" in the open calendar
  (SPEC talk 8). A stand-in shows none of this: look at a real GNOME.
- **The title of a notice is plain text in the banner and markup on the lock screen** of GNOME 42: escaped it shows
  `&amp;` in one, and a bare `&` or `<` leaves it empty on the other. So it never holds `&`, `<` or `>`. The lock screen
  cuts it after about 24 characters: the fact stands first, the name behind it. The second line is markup everywhere.
- **The sound server moves a stream without a word**: the microphone is checked for each buffer, the loudspeaker every
  500 ms. `pulsesink.current-device` is empty until the first packet.
- **The sound server keeps a mute by program name** (`module-stream-restore`) and puts it on the next stream: a silent
  tone would still "end". `mute=false` lifts it for a `pulsesink`; for `pulsesrc` only the property at the first buffer.
- **The canceller is causal**: its reference runs 20 ms ahead (`LEAD`). Without the hold-back the echo limit is missed
  with a real loudspeaker.
- **The canceller learns one lag between microphone and reference**; when it moves, echo comes through for seconds.
  Two things moved it on a busy PC. `pulsesrc` keeps 40 ms: whatever follows it stays behind the `queue`, or a late
  answer of the sound server costs sound. And `pulsesink` follows changed time stamps only when the difference of
  40 ms has lasted 1 s (`discont-wait`), so `chain_ref` waits as long, and a move back writes over what was placed.
  When the whole PC stands still for longer than 40 ms, sound is lost all the same, and the time stamps tell it up to a
  second later: a late frame is the sign that is there at once (`Echo.lost`).
- **The canceller can put out more than the microphone heard**, and the level control raises that by up to 30 dB: after a
  lost piece of sound (6 ms are enough), and with a pure tone, from which it cannot learn a room. So loud output alone
  does not open the hold-back; the microphone has to be louder than the echo can be.
- **An idle null sink renders in blocks of 2 s**: the test worlds play silence into each sink.

## Tests

`vpc/tests/test_talk_*.py`; `test_talk_world.py` has the private sound server and desktop, in which the recordings are
read from the server, never from the child. Those of 30 and 60 seconds take as long. The real sound is never touched.
The echo is measured with a voice: a pure tone gave 24 to 55 dB with the same code, because Chromium's noise removal cuts
its pulses short and the canceller learns no room from it.
