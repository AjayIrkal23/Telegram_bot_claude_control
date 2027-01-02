"""The setup in a terminal: the same questions in the same order, going back, the summary, the run, the end."""
import json

from test_install_bench import PIN, Root, world  # noqa: F401 - `world` is a fixture
from test_install_setup import installed
from test_install_world import JOIN, TOKEN, fake, write  # noqa: F401 - `fake` is a fixture

from vpc.install import probes, text
from vpc.install.terminal import Back, Terminal


class Script:
    """He at the keyboard: each prompt has to hold the words that are expected, and gets the answer."""

    def __init__(self, *steps):
        self.steps, self.shown, self.prompts = list(steps), [], []
        self.term = Terminal(read=self.ask, secret=self.ask, write=lambda *a: self.shown.append(" ".join(a)),
                             columns=80, colour=False)

    def ask(self, prompt: str) -> str:
        self.prompts.append(prompt)
        assert self.steps, f"nothing was expected any more, but he is asked: {prompt}"
        wanted, answer = self.steps.pop(0)
        assert wanted in prompt, f"expected '{wanted}', asked '{prompt}'"
        if isinstance(answer, BaseException):
            raise answer
        return answer

    @property
    def said(self) -> str:
        return "\n".join(self.shown + self.prompts)


def ran(world, ended: str = "ok", part: Root | None = None) -> None:
    """The stand-in's run is over, as the root part tells it."""
    world.part = part or world.part
    world.part.ended, world.part.at = ended, "done" if ended == "ok" else "failed"


def new_pc(line: str, summary: str = "y"):
    """The answers of a first setup in the order of the questions, until the summary."""
    return [("Invitation", ""), ("Name", "studio"), ("Choose a number", ""), ("Line of your server", line),
            ("Token of the bot", TOKEN), ("Is that somebody else", ""), ("Numbers to keep", ""), ("PIN,", PIN),
            ("PIN, or Enter", PIN), ("Choose a number", ""), ("Install?", summary)]


def with_start(world, setup, script):
    """He scans the code while the terminal waits. Its seconds pass at once, so that a Start that is not seen ends
    the test instead of waiting a minute."""
    now = [0.0]

    def tap(seconds):
        now[0] += 20 * seconds
        world.telegram.tell(f"/start setup-{setup.nonce}", 7)
        world.telegram.before = (None, -9.0)
    script.term.sleep, script.term.clock = tap, lambda: now[0]
    return script


def test_a_new_setup_asks_in_order_runs_and_says_what_is_left(world):
    ran(world)
    setup = world.setup()
    script = with_start(world, setup, Script(*new_pc(world.line())))
    assert text.ask(setup, script.term) == 0, script.said
    assert script.steps == [] and [one.kind for one in world.launched] == ["new"]
    answers = world.launched[0].answers
    assert (answers["name"], answers["pin"], answers["owner"]) == ("studio", PIN, 7)
    for words in ("Set up Docketrun Assist on this PC", "This is what will be done.",
                  "Your PC asks for your password once.", "✓ Making /etc/vpc", "studio is set up.",
                  "✓ The bot answers.", "What is left for you:"):
        assert words in script.said, words
    assert script.said.count("is the owner. The bot answers nobody else.") == 1
    assert not any(secret in script.said for secret in (TOKEN, PIN, JOIN, world.line()))
    assert ("end",) in world.part.asked


def test_no_at_the_summary_changes_nothing(world):
    setup = world.setup()
    script = with_start(world, setup, Script(*new_pc(world.line(), summary="n")))
    assert text.ask(setup, script.term) == 3, script.said
    assert world.launched == [] and script.shown[-1] == text.NOTHING


def test_a_number_at_the_summary_goes_back_to_that_part(world):
    ran(world)
    setup = world.setup()
    steps = new_pc(world.line(), summary="1") + [("Name [studio]", "office"), ("Install?", "y")]
    script = with_start(world, setup, Script(*steps))
    assert text.ask(setup, script.term) == 0, script.said
    assert script.steps == [] and world.launched[0].answers["name"] == "office"


def test_less_than_goes_back_and_a_question_mark_tells_more(world):
    setup = world.setup()
    script = Script(("Invitation", ""), ("Name", "?"), ("Name", "studio"), ("Choose a number", "<"),
                    ("Name [studio]", KeyboardInterrupt()))
    assert text.ask(setup, script.term) == 3, script.said
    assert "Short, as you say it: office, laptop, girni." in script.shown
    assert script.shown[-1] == text.NOTHING and world.launched == []


def test_a_pc_that_cannot_be_set_up_says_why_and_asks_nothing(world):
    write(world.root, "etc/os-release", 'ID=debian\nVERSION_ID="12"\nPRETTY_NAME="Debian 12"\n')
    script = Script()
    assert text.ask(world.setup(), script.term) == 2
    assert "This PC has Debian 12" in script.said


def test_what_was_chosen_with_an_argument_is_asked_at_once(world):
    installed(world)
    ran(world)
    setup = world.setup()
    setup.choose("change:name")
    script = Script(("Name", "office"), ("Install?", "y"))
    assert text.ask(setup, script.term) == 0, script.said
    assert [(one.kind, one.answers) for one in world.launched] == [("change:name", {"name": "office"})]


def test_the_menu_of_a_pc_that_is_set_up_checks_everything_and_leaves(world):
    installed(world)
    ran(world)
    setup = world.setup()
    rows = setup.open()["installed"]["menu"]
    check = next(str(number) for number, row in enumerate(rows, 1) if row["what"] == "check")
    script = Script(("Choose a number", check))
    assert text.ask(setup, script.term) == 0, script.said
    assert "studio is set up." in script.said and [one.kind for one in world.launched] == ["check"]
    leave = Script(("Choose a number", ""))
    assert text.ask(world.setup(), leave.term) == 0, leave.said
    assert len(world.launched) == 1


def test_a_run_that_fails_says_which_step_and_that_all_is_as_before(world):
    installed(world)
    ran(world, "failed")
    world.part.rows = [{"n": 1, "state": "failed", "say": "Making /etc/vpc"}]
    setup = world.setup()
    setup.choose("change:name")
    script = Script(("Name", "office"), ("Install?", "y"))
    assert text.ask(setup, script.term) == 1, script.said
    assert "It did not work: Making /etc/vpc." in script.said and "Everything is as before." in script.said
    ran(world, "stopped")
    stopped = world.setup()
    stopped.choose("change:name")
    assert text.ask(stopped, Script(("Name", "office"), ("Install?", "y")).term) == 3


def test_an_update_waits_until_nothing_runs_that_it_would_cut_off(world, monkeypatch):
    installed(world)
    ran(world)
    running, waits = [["2 downloads"], ["2 downloads"]], []
    monkeypatch.setattr(probes.Probes, "running", lambda self: running.pop() if running else [])
    setup = world.setup()
    setup.choose("update")
    script = Script(("Choose a number", ""), ("Update?", "y"))
    script.term.sleep = waits.append
    assert text.ask(setup, script.term) == 0, script.said
    assert "These will stop: 2 downloads." in script.shown and waits == [3]


def broken(world, **more):
    write(world.root, "var/lib/vpc-setup/state.json", json.dumps(
        {"kind": "new", "step": 7, "of": 12, "say": "Setting up the services", "state": "broken", "direction": "on"}
        | more))
    write(world.root, "var/lib/vpc-setup/journal", "")          # a run that has not ended keeps it (28.2)


def test_a_setup_that_was_broken_off_goes_on_or_is_put_back(world):
    broken(world)
    ran(world, "stopped")
    script = Script(("Choose a number", "2"))
    assert text.ask(world.setup(), script.term) == 3, script.said
    assert [(one.kind, one.answers) for one in world.launched] == [("resume", {"back": True})]
    assert "broken off at step 7 of 12, 'Setting up the services'" in script.said
    ran(world)
    script = Script(("Choose a number", ""))
    assert text.ask(world.setup(), script.term) == 0, script.said
    assert world.launched[-1].answers == {}


class AsksThePin(Root):
    """A run after a power cut: it has the answers but not the PIN."""

    def __init__(self):
        super().__init__()
        self.asks = "pin"

    def secret(self, id, value):  # noqa: A002
        super().secret(id, value)
        self.ended, self.at = "ok", "done"


def test_a_run_that_lost_the_pin_asks_for_it_without_an_echo(world):
    world.part = AsksThePin()
    broken(world)
    script = Script(("Choose a number", ""), ("Type the pin again", PIN))
    assert text.ask(world.setup(), script.term) == 0, script.said
    assert ("secret", "pin", PIN) in world.part.asked and PIN not in script.said


class Failing(Root):
    def tests(self):
        return {"rows": [{"id": "cert", "say": "The address has a certificate.", "state": "fails", "why": "Not yet."},
                         {"id": "phone", "say": "Connect your phone.", "state": "waits"}]}


def test_the_end_offers_to_try_a_line_again_and_shows_the_code_for_the_phone(world):
    installed(world)
    ran(world, part=Failing())
    setup = world.setup()
    setup.choose("check")
    script = Script(("Try 'The address has a certificate.' again?", "y"))
    assert text.ask(setup, script.term) == 0, script.said
    assert "✕ The address has a certificate. Not yet." in script.said and "✓ cert" in script.said
    assert "Code: AAAAABBBBBCCCCCDDDDDEEEEEF" in script.said and "▀" in script.said


def test_the_terminal_reads_yes_and_a_choice_and_keeps_the_code_off_a_narrow_screen():
    out: list[str] = []
    answers = iter(["", "Y", "9", "2"])
    term = Terminal(read=lambda _prompt: next(answers), write=out.append, columns=40, colour=False)
    assert term.yes("Sure?") is False and term.yes("Sure?") is True
    assert term.pick(["a", "b"]) == 1
    term.qr(["1" * 25] * 25)
    assert not any("█" in one for one in out)
    wide = Terminal(write=out.append, columns=80, colour=True)
    wide.qr(["1" * 25] * 25)
    assert out[-2].startswith("\x1b[30;107m") and "█" in "".join(out)


def test_a_less_than_is_going_back():
    term = Terminal(read=lambda _prompt: "<", write=lambda _line: None)
    try:
        term.line("Name:")
    except Back:
        return
    raise AssertionError("< did not go back")
