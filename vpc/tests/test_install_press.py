"""The real pages in a browser against web.py and Setup, on a made-up PC: the ways through them that a scripted
stand-in cannot show, because what the program forgets or keeps has to meet what the page does."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest
from test_install_bench import world  # noqa: F401 - `world` is a fixture
from test_install_text import ran
from test_install_world import TOKEN, fake, invitation  # noqa: F401 - `fake` is a fixture

from vpc.install import session, telegram, web

VPC = Path(__file__).resolve().parents[1]
OTHER = "4343:another-made-up-token-9876543210-zyx"
pytestmark = pytest.mark.skipif(not (shutil.which("node") and (VPC / "web/node_modules/playwright").is_dir()),
                                reason="no browser for the pages here")


def pressed(world, tmp_path, way: str, *invitations: str) -> None:
    setup = world.setup()
    app = session.App(setup, tmp_path, setup.release.build, seat=":0")
    server = web.server(app)
    node = subprocess.Popen(["node", str(VPC / "tests/data/setup_press.mjs"), app.new_key(), way, world.line(), TOKEN,
                             OTHER, *invitations], cwd=VPC / "web", stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE, text=True)
    try:
        for said in node.stdout:                                    # `tap <link of the bot>` or `off`
            if said.strip() == "off":
                world.telegram.commands.clear()
            else:
                world.telegram.tell(f"/start {said.strip().rpartition('=')[2]}", 7)
                world.telegram.before = (None, -9.0)
            node.stdin.write("ok\n")
            node.stdin.flush()
        assert node.wait(60) == 0, node.stderr.read()
    finally:
        node.kill()
        node.wait()
        for stream in (node.stdin, node.stdout, node.stderr):
            stream.close()
        server.shutdown()
        server.server_close()


def test_another_bot_after_the_owner_shows_its_link_and_a_silent_moment_is_tried_again(world, tmp_path, monkeypatch):
    real, failed = telegram.start_seen, []

    def once(*args):
        if not failed:
            failed.append(1)
            raise telegram.Refused(0)
        return real(*args)
    monkeypatch.setattr(telegram, "start_seen", once)
    pressed(world, tmp_path, "anotherBot")


@pytest.mark.parametrize("way", ["takenName", "againAlone"])
def test_a_taken_name_is_changed_on_the_page_of_the_owner_or_free_once_the_old_pc_is_off_the_list(world, tmp_path, way):
    world.telegram.commands[("chat:7", "eo")] = [
        {"command": "pc_ffff0000", "description": json.dumps({"n": "studio", "h": ""})}]
    pressed(world, tmp_path, way)


def test_a_name_of_the_invitation_is_free_with_one_that_was_made_after_the_old_pc_was_taken_off(world, tmp_path):
    pressed(world, tmp_path, "againInvited", invitation(names=["girni", "mercy"]), invitation(names=["girni"]))


def test_back_keeps_what_was_typed(world, tmp_path):
    pressed(world, tmp_path, "backKeeps")


def test_a_double_click_on_install_starts_one_run(world, tmp_path):
    ran(world)
    pressed(world, tmp_path, "installTwice")
    assert [one.kind for one in world.launched] == ["new"]


def test_a_webhook_that_was_taken_away_is_named_when_the_program_has_ended(world, tmp_path):
    world.telegram.hook = "https://hooks.example.com/x"
    pressed(world, tmp_path, "webhook")
