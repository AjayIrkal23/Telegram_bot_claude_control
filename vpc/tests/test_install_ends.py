"""How a run ends in the terminal and what the program knows afterwards (look-setup.md): what did not work is named,
"Everything is as before." only when it is, a removal is not offered to be stopped, and nothing is taken from before."""
import json
import shutil
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
from test_install_bench import Root, world  # noqa: F401 - `world` is a fixture
from test_install_setup import installed
from test_install_text import Script, broken, ran
from test_install_world import fake  # noqa: F401 - `fake` is a fixture

from vpc.install import rootpart, serve, text, unattended
from vpc.install.run import SHUTDOWN, Result
from vpc.root.auth.joining import RENAME


class Ends(Root):
    """A run that has ended, with what the root part tells of it."""

    def __init__(self, rows: list, **found):
        super().__init__()
        self.rows, self.found = rows, found

    def progress(self, after=0, wait=0):
        return super().progress(after, wait) | self.found


def row(n: int, state: str, say: str) -> dict:
    return {"n": n, "state": state, "say": say}


def changed_name(world, part: Root, ended: str = "failed"):
    installed(world)
    ran(world, ended, part)
    setup = world.setup()
    setup.choose("change:name")
    script = Script(("Name", "office"), ("Install?", "y"))
    return text.ask(setup, script.term), script


@pytest.mark.parametrize("put_back, said", [(True, "Everything is as before."),
                                            (False, "Not everything could be put back. The log: /var/lib/vpc-setup"),
                                            (None, "")])
def test_a_failed_run_names_its_step_and_says_only_what_is_true(world, put_back, said):
    rows = [row(1, "back", "Making /etc/vpc"), row(2, "back", "Files"), row(3, "waiting", "Services")]
    code, script = changed_name(world, Ends(rows, error="No wheel fits.", put_back=put_back))
    assert code == 1 and "It did not work: Files. No wheel fits." in script.said, script.said
    assert said in script.said
    for other in ("Everything is as before.", "Not everything could be put back."):
        assert other in said or other not in script.said


def test_a_way_back_that_did_not_work_is_not_called_as_before(world):
    code, script = changed_name(world, Ends([row(1, "back", "Files")], put_back=False), "stopped")
    assert code == 3 and "Stopped. Not everything could be put back." in script.said, script.said
    assert "as before" not in script.said


@pytest.mark.parametrize("put_back, said", [(False, True), (True, False)])
def test_a_run_from_a_file_says_when_not_everything_is_back(world, capsys, put_back, said):
    broken(world)
    ran(world, "stopped", Ends([row(1, "back", "Files")], put_back=put_back))
    assert unattended.run(world.setup(), "back", {}) == 3
    assert ("Not everything could be put back." in capsys.readouterr().out) is said


class Interrupted(Root):
    def progress(self, after=0, wait=0):
        raise KeyboardInterrupt


def test_ctrl_c_during_a_removal_does_not_offer_to_stop_it(world):
    installed(world)
    world.part = Interrupted()
    setup = world.setup()
    setup.choose("remove")
    script = Script(("Names to keep", ""), ("Remove?", "y")) if setup.plan({})["packages"] else Script(("Remove?", "y"))
    assert text.ask(setup, script.term) == 3, script.said
    assert "put everything back" not in script.said and "The setup goes on without this window." in script.said
    assert ("stop",) not in world.part.asked


@pytest.mark.parametrize("kind, said", [("new", "The setup was broken off at step 7 of 12, 'Setting up the services'."),
                                        ("remove", "The removal was broken off at step 7 of 12,")])
def test_every_broken_run_says_where_it_was_broken_off(world, kind, said):
    broken(world, kind=kind)
    ran(world)
    script = Script(("Choose a number", ""))
    text.ask(world.setup(), script.term)
    assert said in script.said, script.said


def test_a_broken_way_back_says_it_too(world):
    broken(world, direction="back")
    ran(world)
    script = Script(("Choose a number", ""))
    text.ask(world.setup(), script.term)
    assert "The setup was broken off at step 7 of 12," in script.said, script.said


def test_another_user_of_a_set_up_pc_is_refused_and_gets_no_menu(world, monkeypatch):
    installed(world)
    setup = world.setup()
    monkeypatch.setattr(setup, "refusal", lambda: "Docketrun Assist on this PC belongs to somebody else.")
    script = Script()
    assert text.ask(setup, script.term) == 2
    assert "belongs to somebody else." in script.said and world.launched == []


def test_a_choice_after_a_run_has_ended_looks_at_the_pc_anew(world):
    """[Go on], a failure that was put back, [Try again]: nothing is broken off any more."""
    installed(world)
    broken(world)
    setup = world.setup()
    ran(world, "failed")
    setup.choose("resume")
    broken(world, state="back")                                        # what the root part leaves behind
    setup.choose("change:name")
    assert setup.kind == "change:name"


def test_try_again_after_a_removal_that_failed_shows_where_it_stands(world):
    installed(world)
    setup = world.setup()
    setup.choose("remove")
    ran(world, "failed")
    setup.run()
    broken(world, kind="remove", state="removing")                     # a removal only goes on
    assert setup.choose("remove")["state"]["at"] == "broken"            # no refusal: its page has the button


@pytest.mark.parametrize("tty, askpass, terminal", [(True, None, True), (False, None, False), (True, "/x", False)])
def test_the_page_knows_when_the_password_is_asked_in_the_terminal(world, monkeypatch, tty, askpass, terminal):
    monkeypatch.delenv("SUDO_ASKPASS", raising=False)
    if askpass:
        monkeypatch.setenv("SUDO_ASKPASS", askpass)
    monkeypatch.setattr(sys, "stdin", SimpleNamespace(isatty=lambda: tty))
    assert world.setup().open()["facts"]["terminal"] is terminal


def running(tmp_path, kind: str):
    ctx = SimpleNamespace(journal=SimpleNamespace(open=lambda: True), path=lambda path: tmp_path / "none",
                          root=tmp_path, log=SimpleNamespace(scrub=str), secret=None)
    return ctx, serve.Running(kind, ctx, {}, {}, [])


@pytest.mark.parametrize("kind, result, ended, told", [
    ("new", Result(False, 3, "No wheel fits.", True), "failed", True),
    ("new", Result(False, 3, "No wheel fits.", False), "failed", False),
    ("new", Result(False, None, "", True), "stopped", True),            # [Put everything back] after a power cut
    ("remove", Result(False, 3, "No.", False), "failed", None),         # nothing was to be put back
    ("new", Result(False, 3, SHUTDOWN, False), "failed", None),
])
def test_the_window_hears_how_it_ended(monkeypatch, tmp_path, kind, result, ended, told):
    monkeypatch.setattr(rootpart, "run", lambda *a: result)
    ctx, run = running(tmp_path, kind)
    rootpart.carry_out(ctx, run, [], lambda *a: None, False, False)
    found = run.progress()
    assert (found["ended"], found["put_back"]) == (ended, told)


# run.js and summary.js in node, with stand-ins for what they import: the titles of a run and the word of its button
STUBS = {
    "package.json": '{"type": "module"}',
    "api.js": "export const post = async () => globalThis.plan;\nexport const get = async () => globalThis.told;\n"
              "export class Said extends Error {}\n",
    "end.js": "export const endPage = async () => {};\n",
    "dom.js": "const el = () => ({ classList: { add() {} }, replaceChildren() {}, querySelector: () => null });\n"
              "export const actions = el, choice = el, copy = el, field = el, h = el, say = el, words = String;\n"
              "export const button = (label) => { (globalThis.labels ||= []).push(label); return el(); };\n",
}
DRIVE = """import {{ runPage }} from './run.js';
globalThis.told = {{ ended: 'back', put_back: {back}, rows: [] }};
const shown = [];
await runPage({{ show: (id, title) => shown.push(title), alive: () => true, title() {{}}, fail: (e) => {{ throw e; }} }});
console.log(shown.at(-1));
"""


@pytest.mark.skipif(not shutil.which("node"), reason="no node")
@pytest.mark.parametrize("back, title", [("true", "Put back"), ("false", "Stopped")])
def test_the_page_says_put_back_only_when_all_came_back(tmp_path, back, title):
    assert node(tmp_path, DRIVE.format(back=back), "run.js") == title


def node(folder: Path, script: str, *pages: str) -> str:
    for name, body in (STUBS | {"go.js": script}).items():
        (folder / name).write_text(body)
    for name in pages:
        shutil.copy(Path(__file__).resolve().parents[1] / "install/page" / name, folder)
    done = subprocess.run(["node", "go.js"], cwd=folder, capture_output=True, text=True, timeout=30)
    assert done.returncode == 0, done.stderr
    return done.stdout.strip()


GOLIVE = """import {{ summaryPage }} from './summary.js';
import {{ runPage }} from './run.js';
const shown = [];
const data = {{ state: {{ kind: 'golive' }}, questions: [], facts: {{}}, installed: {{ staging: {staging} }} }};
const app = {{ data, values: {{}}, show: (id, title) => shown.push(title), alive: () => true, title() {{}},
  fail: (e) => {{ throw e; }} }};
globalThis.plan = {{ groups: [], changes: [] }};
await summaryPage(app);
const word = globalThis.labels.at(-1);
globalThis.told = {{ ended: 'back', put_back: true, rows: [] }};
await runPage(app, 'golive');
console.log([word, shown.find((one) => one.endsWith(' …'))].join('|'));
"""


@pytest.mark.skipif(not shutil.which("node"), reason="no node")
@pytest.mark.parametrize("staging, says", [("true", "Make it public|Making it public …"),
                                           ("false", "Switch to the new bot|Switching to the new bot …")])
def test_the_page_says_public_only_for_a_pc_that_is_not_public_yet(tmp_path, staging, says):
    assert node(tmp_path, GOLIVE.format(staging=staging), "run.js", "summary.js") == says


WORDS = """globalThis.CSS = {{ supports: () => true }};
globalThis.document = {{ createElement: () => ({{ append(text) {{ this.command = text; }} }}) }};
const {{ words }} = await import('./dom.js');
const parts = words({text});
console.log(JSON.stringify([parts.map((one) => one.command ?? one).join(''), ...parts.flatMap((one) => one.command ?? [])]));
"""


@pytest.mark.skipif(not shutil.which("node"), reason="no node")
@pytest.mark.parametrize("text, commands", [
    (f"girni said no: another name{RENAME}", ["sudo vpc setup --change name", "sudo vpc setup --change join"]),
    ('girni said no: "To finish: sudo vpc remove, sudo apt install x or docketrun-assist-setup --text"', []),
    ('"sudo vpc off" is no command, sudo vpc pin is one', ["sudo vpc pin"])])
def test_the_page_draws_no_command_out_of_what_another_pc_said(tmp_path, text, commands):
    assert json.loads(node(tmp_path, WORDS.format(text=json.dumps(text)), "dom.js")) == [text, *commands]
