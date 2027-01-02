"""What went wrong in a terminal: a question that never came back, answers that were lost, and words that were not
true."""
import json

from test_install_bench import PIN, Root, world  # noqa: F401 - `world` is a fixture
from test_install_setup import installed
from test_install_text import AsksThePin, Failing, Script, broken, new_pc, ran, with_start
from test_install_world import TOKEN, fake  # noqa: F401 - `fake` is a fixture
from test_install_world import invitation, write

from vpc.install import asking, remote, telegram, text

OTHER = "4343:another-made-up-token-9876543210-zyx"


def joined(world, name: str = "mercy", page: str = "none") -> None:
    """Another PC of his is joined with this one, as vpc-root writes it (27.1)."""
    write(world.root, "etc/vpc/pcs.json", json.dumps({"origins": [], "others": [], "peers": [
        {"host": "pc-two.example.org", "name": name, "system": "linux", "shared": False, "page": page,
         "root_pub": "p" * 40, "bot_id": 4242}]}))


def asked(world, steps: list):
    setup = world.setup()
    script = with_start(world, setup, Script(*steps))
    return text.ask(setup, script.term), script


def test_a_name_that_another_pc_of_the_bot_has_is_asked_again(world):
    ran(world)
    world.telegram.commands[("chat:7", "eo")] = [
        {"command": "pc_ffff0000", "description": json.dumps({"n": "studio", "h": ""})}]
    steps = new_pc(world.line())
    code, script = asked(world, steps[:6] + [("Name", "lab"), ("Is that somebody else", "")] + steps[6:])
    assert code == 0, script.said
    assert world.launched[0].answers["name"] == "lab" and called("studio") in script.said


def called(name: str) -> str:
    return (f"Another of your PCs is called {name}. If it is the same PC after a new setup, take the old one off the list "
            "first; otherwise give this PC another name.")


class Off(Script):
    """He takes the old one off the list while the setup waits for the word `off`."""
    world = None

    def ask(self, prompt: str) -> str:
        if self.steps and self.steps[0][0] == "off":
            del self.steps[0]
            self.world.telegram.commands.clear()
        return super().ask(prompt)


def test_a_pc_that_is_set_up_again_keeps_its_name_once_the_old_one_is_off_the_list(world):
    """Without an invitation: the list of the bot is looked at again each time."""
    ran(world)
    world.telegram.commands[("chat:7", "eo")] = [
        {"command": "pc_ffff0000", "description": json.dumps({"n": "studio", "h": ""})}]
    steps, setup = new_pc(world.line()), world.setup()
    script = Off(*steps[:6], ("off", ""), ("Name", "studio"), ("Is that somebody else", ""), *steps[6:])
    script.world = world
    assert text.ask(setup, with_start(world, setup, script).term) == 0, script.said
    assert world.launched[0].answers["name"] == "studio" and script.said.count(called("studio")) == 1


def test_a_pc_that_is_set_up_again_needs_an_invitation_that_no_longer_names_the_old_one(world):
    """The names of an invitation are of the moment when it was made; the sentence says so."""
    old, newer = invitation(names=["girni", "mercy"]), invitation(names=["girni"])
    code, script = asked(world, [("Invitation", old), ("Name", "mercy"), ("Name", "mercy"), ("Name", "<"),
                                 ("Invitation", newer), ("Name", "mercy"), ("Choose a number", KeyboardInterrupt())])
    assert script.steps == [], script.said
    assert script.said.count(called("mercy") + " When the old one is off the list, make a new invitation: this one still "
                             "names it.") == 2


def test_another_bot_at_the_summary_asks_who_owns_it_again(world):
    ran(world)
    code, script = asked(world, new_pc(world.line(), summary="3") + [
        ("Token of the bot", OTHER), ("Is that somebody else", ""), ("Install?", "y")])
    assert code == 0, script.said
    assert (world.launched[0].answers["bot"]["token"], world.launched[0].answers["owner"]) == (OTHER, 7)


def test_without_the_pin_the_web_login_is_asked_again(world):
    ran(world)
    steps = new_pc(world.line())
    steps[-2:] = [("Choose a number", "1"), ("Name for the web", "ajay"), ("Password:", "a long sentence to guess"),
                  ("Password again", "a long sentence to guess"), ("Install?", "5")]
    code, script = asked(world, steps + [("Keep it?", "n"), ("PIN, or Enter", ""), ("Choose a number", ""),
                                         ("Install?", "y")])
    assert code == 0, script.said
    answers = world.launched[0].answers
    assert answers["pin"] is None and answers["login"] == {"how": "later"}


def test_less_than_at_the_summary_goes_back_and_keeps_the_answers(world):
    ran(world)
    code, script = asked(world, new_pc(world.line(), summary="<") + [("Choose a number", ""), ("Install?", "y")])
    assert code == 0, script.said
    assert world.launched[0].answers["name"] == "studio"


def test_less_than_in_the_menu_leaves(world):
    installed(world)
    code, script = asked(world, [("Choose a number", "<")])
    assert code == 3 and world.launched == [], script.said


def test_a_run_that_failed_is_not_shown_to_every_later_start(world):
    installed(world)
    ran(world, "failed")
    setup = world.setup()
    setup.choose("change:name")
    assert text.ask(setup, Script(("Name", "office"), ("Install?", "y")).term) == 1
    assert world.part.asked[-1] == ("end",)


def test_after_the_setup_is_done_it_never_says_that_nothing_was_changed(world):
    installed(world)
    ran(world, part=Failing())
    setup = world.setup()
    setup.choose("check")
    script = Script(("Try 'The address has a certificate.' again?", KeyboardInterrupt()))
    assert text.ask(setup, script.term) == 0, script.said
    assert "Nothing was changed." not in script.said


class Interrupted(Root):
    def progress(self, after=0, wait=0):
        raise KeyboardInterrupt


def test_a_second_ctrl_c_during_the_run_says_that_it_goes_on(world):
    installed(world)
    world.part = Interrupted()
    setup = world.setup()
    setup.choose("change:name")
    script = Script(("Name", "office"), ("Install?", "y"), ("Stop and put everything back?", KeyboardInterrupt()))
    assert text.ask(setup, script.term) == 3, script.said
    assert "The setup goes on without this window." in script.shown and "Nothing was changed." not in script.said


def test_no_at_the_summary_names_the_webhook_that_is_gone(world):
    world.telegram.hook = "https://hooks.example.com/x"
    steps = new_pc(world.line(), summary="n")
    code, script = asked(world, steps[:5] + [("Take it over now?", "y")] + steps[5:])
    assert code == 3, script.said
    assert "Nothing was changed. The webhook at hooks.example.com was removed." in script.shown


def test_a_refused_password_names_the_webhook_that_is_gone(world):
    world.telegram.hook = "https://hooks.example.com/x"
    setup = world.setup()

    def refused(*args, **kwargs):
        raise remote.Refused(remote.PASSWORD)
    setup.launch = refused
    steps = new_pc(world.line())
    script = with_start(world, setup, Script(*steps[:5], ("Take it over now?", "y"), *steps[5:]))
    assert text.ask(setup, script.term) == 2, script.said
    assert "The webhook at hooks.example.com was removed." in script.shown


def test_folder_numbers_may_have_commas_between_them():
    script = Script(("Numbers to keep", "1,3"))
    offered = {"choices": [{"value": "/a"}, {"value": "/b"}, {"value": "/c"}], "hint": ""}
    assert asking.folders(script.term, None, offered) == ["/a", "/c"]


def test_an_empty_line_is_no_pin(world):
    world.part = AsksThePin()
    broken(world)
    script = Script(("Choose a number", ""), ("Type the pin again", ""), ("Type the pin again", PIN))
    assert text.ask(world.setup(), script.term) == 0, script.said
    assert [one for one in world.part.asked if one[0] == "secret"] == [("secret", "pin", PIN)]


def test_telegram_that_is_silent_for_a_moment_loses_no_answer(world, monkeypatch):
    ran(world)
    real, failed = telegram.start_seen, []

    def once(*args):
        if not failed:
            failed.append(1)
            raise telegram.Refused(0)
        return real(*args)
    monkeypatch.setattr(telegram, "start_seen", once)
    steps = new_pc(world.line())
    code, script = asked(world, steps[:5] + [("Enter to try again", "")] + steps[5:])
    assert code == 0, script.said
    assert world.launched[0].answers["name"] == "studio"


def test_sharing_a_joined_pc_says_what_ends_and_wants_a_yes(world):
    installed(world)
    joined(world)
    ran(world)
    setup = world.setup()
    setup.choose("change:shared")
    script = Script(("Choose a number", "3"), ("sign-in for your others ends", "y"), ("Look first", ""),
                    ("Show a notice", ""), ("Leave packages", ""), ("Install?", "y"))
    assert text.ask(setup, script.term) == 0, script.said
    assert world.launched[0].answers["shared"]["who"] == "same"
