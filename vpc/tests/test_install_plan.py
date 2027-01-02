"""Every kind of run is a list that is compared with install.md 1 and 5 (contracts 28.2)."""
import json

import pytest

from installfakes import BUILD, PASSWORD, PIN, TOKEN, Bench, answers
from vpc.install import plan

HOME, REL = "/home/u/", f"/var/lib/vpc-setup/release-{BUILD}"
APP, NEW, VENV = "/opt/vpc", "/opt/vpc.new", "~/.local/share/vpc/venv"


def short(do) -> str:
    a = do.args
    if do.write:
        what = f"write {do.write[0]}"
    elif do.call in ("stage", "apt", "apt_gone", "pin", "kept", "purge", "state", "tell", "linger", "board", "dress",
                     "releases_gone"):
        what = do.call
    elif do.call == "check":
        what = f"check {a['id']}" + (" before" if a.get("when") else "")
    elif do.call in ("service", "user_service"):
        what = f"{a['name']} {a['do']}"
    elif do.call == "admin":
        what = f"admin {a['cmd']}"
    else:
        what = f"{do.call} {a.get('path') or a.get('to') or a.get('name') or a.get('at')}"
    return what.replace(HOME, "~/")


FOLDERS = ["folder /etc/vpc", "folder /var/lib/vpc", "folder /var/log/vpc", "state"]     # 0: the run's own beginning
BEFORE = [*(f"check {one} before" for one in ("root", "agent", "page", "bot")), "vpc-root none"]
FILES = [f"folder {NEW}", f"tree {NEW}", f"tree {NEW}/install", f"tree {NEW}/requirements-app.txt",
         f"tree {NEW}/requirements-bot.txt", f"tree {NEW}/release.json"]                                    # 3
DEB = f"deb {NEW}/release/docketrun-assist_2026.12.25.1_amd64.deb"
MAKE_VENV = ["folder ~/.local/share/vpc", f"venv {VENV}.new"]                                               # 4
BOOT = ["write /usr/local/lib/vpc-setup-boot", "unit vpc-setup-boot.service", "vpc-setup-boot enable"]
EXCHANGE = ["boot_mark exchange", f"swap {APP}", f"swap {VENV}", "boot_mark done", "write /usr/local/bin/vpc"]
SETTINGS = ["folder ~/.config/claude-rc-bot", "folder ~/.config/vpc", "settings ~/.config/claude-rc-bot/bot.env",
            "write /etc/vpc/pcs.json", "write /etc/vpc/page.json", "write /etc/vpc/manifest.webmanifest",
            "settings /etc/vpc/root.json", "settings /etc/vpc/bot.env", "settings ~/.config/vpc/agent.json"]  # 5
PINS = ["gone ~/.config/vpc/setup-front.json", "pin"]                                                        # 6
START = ["vpc-root enable", "vpc-root restart", "vpc-agent enable", "vpc-agent restart"]
UNITS = ["unit vpc-root.service", "user_unit vpc-agent.service"]                                             # 7
EXTENSION = ["extension virtual-pc@docketrun"]                                                               # 8
BOT = ["unit claude-rc-bot.service", "claude-rc-bot enable", "claude-rc-bot restart", "check bot", "dress",
       "claude-rc-bot restart", "check bot"]   # 9; after the dressing it starts once more, so its own menu is the last
VERIFY = [f"check {one}" for one in ("root", "agent", "front", "cert", "page", "screen")]                    # 10
OLDER = [f"gone {APP}.older", f"gone {VENV}.older"]
END = ["state", "tell"]


def _list(bench, kind, told=None):
    return [short(do) for do in bench.plan(kind, told)]


@pytest.fixture
def bench(tmp_path, monkeypatch):
    return Bench(tmp_path, monkeypatch)


def test_a_new_setup_next_to_an_old_bot(bench):
    bench.old_bot()
    assert _list(bench, "new") == [
        "stage", "keep /etc/systemd/system/claude-rc-bot.service", *FOLDERS, "apt", *FILES, DEB, *MAKE_VENV, *BOOT,
        *EXCHANGE, *SETTINGS, *PINS, UNITS[0], "linger", UNITS[1], *START, *EXTENSION, "claude-rc-bot stop", *BOT,
        *VERIFY,
        "admin login_set", "admin setup", *END]


def test_a_new_setup_with_only_a_bot(bench):
    told = answers(server={"no_address": True}, front=None, pin=None, login={"how": "later"})
    assert _list(bench, "new", told) == [
        "stage", "folder /etc/vpc", "folder /var/lib/vpc", "state", "apt", *FILES, DEB, *MAKE_VENV, *BOOT, *EXCHANGE,
        "folder ~/.config/claude-rc-bot", "settings ~/.config/claude-rc-bot/bot.env", *BOT, *END]
    apt = next(do for do in bench.plan("new", told) if do.call == "apt")
    assert apt.args["names"] == "python3-venv python3-cryptography tmux curl iw git".split()


@pytest.mark.parametrize("kind", ["update", "repair"])
def test_an_update_builds_beside_and_exchanges(bench, kind):
    bench.installed()
    assert _list(bench, kind, {}) == [
        "stage", *FOLDERS, *BEFORE, "apt", *FILES, f"tree {NEW}/web", DEB, *MAKE_VENV, *BOOT, "admin setup",
        *EXCHANGE, *SETTINGS, *UNITS, *START, *EXTENSION, *BOT, *VERIFY, "admin setup", *OLDER, *END]


def test_back_is_an_update_from_the_version_before(bench):
    bench.installed()
    assert _list(bench, "back", {}) == [
        *FOLDERS, *BEFORE, "apt", *BOOT, "admin setup", *EXCHANGE, *SETTINGS, *UNITS, *START, *EXTENSION, *BOT,
        *VERIFY, "admin setup", *OLDER, *END]
    assert [do.args["with"] for do in bench.plan("back", {}) if do.call == "swap"] == ["before", "before"]


@pytest.mark.parametrize("kind", ["change:name", "change:bot", "change:shared"])
def test_a_change_writes_settings_and_starts_the_services_anew(bench, kind):
    bench.installed()
    # 27.1: after `shared` or a name the page rule is applied anew at once, and only a reload of vpc-root does that
    told = ["admin reload"] if kind != "change:bot" else []
    assert _list(bench, kind, {}) == ["stage", *FOLDERS, *BEFORE, *SETTINGS, *UNITS, *START, *EXTENSION, *BOT,
                                      *told, *VERIFY, *END]


@pytest.mark.parametrize("kind", ["update", "back", "repair", "change:address", "change:name"])
def test_the_page_check_is_told_the_build_that_the_run_puts_in(bench, kind):
    bench.installed()
    checks = [do.args for do in bench.plan(kind, {} if kind != "change:address" else None)
              if do.call == "check" and do.args["id"] == "page"]
    assert [args.get("when") for args in checks] == ["before", None]
    wanted = None if kind == "change:name" else BUILD               # a change copies nothing: the installed one stays
    assert [args.get("build") for args in checks] == [None, wanted]


def test_a_change_by_a_newer_program_leaves_the_build_of_the_page(bench):
    bench.installed(build="2026-01-01.1")                           # older than this program; the files stay
    shown = next(do.write[2] for do in bench.plan("change:name", {}) if do.say == "Writing /etc/vpc/page.json")
    assert json.loads(shown)["build"] == "2026-01-01.1"


def test_a_change_of_a_pc_with_the_bot_alone_tells_no_root_service(bench):
    bench.installed("bot")
    bench.facts["answers"]["server"] = {"no_address": True}
    assert not any(do.call == "admin" for do in bench.plan("change:shared", {}))


def test_a_change_of_the_server_leaves_the_bot(bench):
    bench.installed()
    assert _list(bench, "change:server", {}) == [
        "stage", *FOLDERS, *BEFORE, *SETTINGS, "admin reload", *UNITS, *START, *EXTENSION, *VERIFY, *END]


def test_a_change_of_the_joining_only_joins(bench):
    bench.installed()
    told = {"invite": 'line:{"join": "j", "pc": {"host": "other.example"}}'}
    assert _list(bench, "change:join", told) == [     # the bot starts again: it reads the new `at` (26.5)
        "stage", *FOLDERS, *BEFORE, *SETTINGS, *VERIFY, "admin join", "claude-rc-bot restart", *END]


def test_a_new_address_is_set_up_like_a_new_pc_and_forgets_its_browsers(bench):
    bench.installed()
    assert _list(bench, "change:address") == [
        "stage", *FOLDERS, *BEFORE, "apt", *FILES, DEB, *MAKE_VENV, *BOOT, *EXCHANGE, *SETTINGS, *PINS, *UNITS,
        *START, *EXTENSION, *BOT, *VERIFY, "admin login_set", "admin remove_browsers", *END]


def test_golive_takes_the_real_certificate_and_does_steps_9_to_11(bench):
    bench.installed(staging=True)
    # the directory changes before the folder is emptied: a door that a boot starts after a power cut between the two
    # would else fill it with a test certificate again, which the run that goes on would leave there
    assert _list(bench, "golive", {}) == [
        "stage", *FOLDERS, "vpc-agent stop", "settings ~/.config/vpc/agent.json", "gone ~/.local/state/vpc/certs",
        "vpc-agent restart", *BOT, *VERIFY, *END]


def test_staging_leaves_bot_menu_board_and_peers_alone(bench):
    bench.old_bot()
    todo = _list(bench, "new", answers(staging=True, invite='line:{"join": "j"}'))
    assert not [step for step in todo if "claude-rc-bot" in step and "keep" not in step and "settings" not in step
                and "folder" not in step]
    assert not {"dress", "admin join", "tell", "board"} & set(todo) and "check bot" not in todo


GONE = [f"gone {path}" for path in (         # the cache is last of the user's: the removal runs out of it
    "~/docketrun-assist-setup.html", "~/.config/claude-rc-bot/bot.env", "~/.config/vpc", "~/.local/share/vpc",
    "~/.config/claude-rc-bot",                                  # only when empty, and only if the setup made it
    "~/.cache/docketrun-assist", "/usr/local/bin/vpc", NEW, f"{APP}.older", f"{APP}.before", APP)]
STOP = ["state", "claude-rc-bot stop", "vpc-root restart", "vpc-root end_terminals"]
LEAVE = ["admin leave", "board", "dress", "vpc-agent stop", "vpc-agent disable",
         "gone ~/.config/systemd/user/vpc-agent.service", "vpc-agent daemon-reload", "unit_off vpc-root.service",
         "unit_off claude-rc-bot.service", "put_back /etc/systemd/system/claude-rc-bot.service",
         "claude-rc-bot daemon-reload", "claude-rc-bot enable", "claude-rc-bot start", "linger", *EXTENSION]
KEPT = "gone /var/lib/vpc-setup/before"     # the second last step, beside the copies of the program
LAST = ["unit_off vpc-setup-boot.service", "gone /usr/local/lib/vpc-setup-boot"]


def test_a_removal_in_the_order_of_install_md_5(bench):
    bench.installed(folders_missing=[".config/claude-rc-bot"])
    assert _list(bench, "remove", {"purge": False}) == [
        *STOP, "kept", *LEAVE, *GONE, *LAST, "gone /etc/vpc", KEPT, "releases_gone"]
    assert _list(bench, "remove", {"purge": True, "packages": ["ffmpeg"]}) == [
        *STOP, *LEAVE, *GONE, *LAST, "apt_gone", "purge", "gone /etc/vpc", KEPT]


def test_the_package_removes_itself_unless_apt_is_the_one_removing(bench):
    bench.installed()
    bench.facts["registered"] = True
    assert [do.call for do in bench.plan("remove", {})][-3:] == ["apt_own", "gone", "releases_gone"]
    assert "apt_own" not in [do.call for do in bench.plan("remove", {"from_apt": True})]


def test_bot_back(bench):
    bench.installed()
    assert _list(bench, "bot-back", {}) == [
        "claude-rc-bot stop", "claude-rc-bot disable", "put_back /etc/systemd/system/claude-rc-bot.service",
        "claude-rc-bot daemon-reload", "claude-rc-bot enable", "claude-rc-bot restart", "check oldbot", "state"]


def test_the_plan_is_pure_and_names_no_secret_when_shown(bench):
    bench.old_bot()
    before = bench.tree()
    shown = "\n".join(do.show() for do in bench.plan("new"))
    assert bench.tree() == before and not (bench.fakes / "calls.log").exists()
    for secret in (TOKEN, PIN, PASSWORD, "front-key-secret", "join-secret-of-the-server"):
        assert secret not in shown, secret
    assert "apt names=" in shown and "swap path=/opt/vpc" in shown                  # --dry-run names what it touches


def test_the_summary_names_the_groups_and_never_a_secret(bench):
    bench.old_bot()
    groups = plan.groups(answers(), bench.facts, bench.plan("new"))
    assert [row["title"] for row in groups] == ["This PC", "Address", "Bot", "Folders", "PIN and login", "Packages",
                                                "Services"]
    assert PIN not in str(groups) and TOKEN not in str(groups) and PASSWORD not in str(groups)
    assert groups[0]["change"] == "name" and groups[1]["rows"] == ["https://pc.example"]


def test_an_unknown_kind_is_refused(bench):
    with pytest.raises(ValueError, match="no run of the kind"):
        bench.plan("format")
