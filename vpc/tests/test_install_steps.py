"""What the steps write: settings, the takeover of the old bot, the page files, the extension, the packages."""
import json
from types import SimpleNamespace

import pytest

from installfakes import BUILD, JOIN, KEY, TOKEN, Bench, answers
from vpc.install.steps import desktop, packages, page


@pytest.fixture
def bench(tmp_path, monkeypatch):
    return Bench(tmp_path, monkeypatch)


def _env(bench, path="/home/u/.config/claude-rc-bot/bot.env") -> dict:
    return dict(line.split("=", 1) for line in bench.path(path).read_text().splitlines() if "=" in line)


def _json(bench, path) -> dict:
    return json.loads(bench.path(path).read_text())


def test_the_old_env_is_taken_over_whole_but_for_pcs(bench):
    bench.old_bot()
    assert bench.run("new").ok
    env = _env(bench)
    assert "PCS" not in env and env["EXTRA"] == "" and env["TELEGRAM_BOT_TOKEN"] == TOKEN
    assert env["PC_NAME"] == "girni" and env["FACE_GUARD_URL"] == "" and env["PROJECTS_ROOT"] == "/home/u/CODE"
    assert bench.path("/home/u/.config/claude-rc-bot/bot.env").stat().st_mode & 0o777 == 0o600
    assert _env(bench, "/home/u/old-bot/.env")["PCS"] == "a,b"                     # its folder is never touched


def test_the_settings_of_an_app_pc(bench):
    assert bench.run("new").ok
    agent, root = _json(bench, "/home/u/.config/vpc/agent.json"), _json(bench, "/etc/vpc/root.json")
    assert agent["front"]["key"] == KEY and agent["front"]["join"] == JOIN and agent["host"] == "pc.example"
    assert agent["acme"]["directory"].startswith("https://acme-v02.") and agent["projects_roots"] == ["/home/u/CODE"]
    assert root["origins"] == ["https://pc.example"] and root["owner_ids"] == [42] and root["bot_ids"] == [123456]
    assert _env(bench, "/etc/vpc/bot.env") == {"TELEGRAM_BOT_TOKEN": TOKEN}
    for path in ("/etc/vpc/root.json", "/etc/vpc/bot.env", "/home/u/.config/vpc/agent.json"):
        assert bench.path(path).stat().st_mode & 0o777 == 0o600, path


def test_what_a_file_holds_stays_and_only_missing_keys_are_added(bench):
    assert bench.run("new").ok
    bench.installed()
    agent = bench.path("/home/u/.config/vpc/agent.json")
    agent.write_text(json.dumps(_json(bench, "/home/u/.config/vpc/agent.json") | {"mine": 1, "origins": ["x"]}))
    bench.put("/home/u/.config/claude-rc-bot/bot.env", "CLAUDE_CMD=my-claude\n", 0o600)
    assert bench.run("update", {}).ok
    assert _json(bench, "/home/u/.config/vpc/agent.json")["mine"] == 1
    assert _json(bench, "/home/u/.config/vpc/agent.json")["origins"] == ["x"]
    assert _env(bench)["CLAUDE_CMD"] == "my-claude"


@pytest.mark.parametrize("shared, expected", [
    ({"who": "no"}, {"screen_view_first": False, "screen_notice": False, "updates": "allow"}),
    ({"who": "yes"}, {"screen_view_first": True, "screen_notice": True, "updates": "list_only"}),
    ({"who": "yes", "notice": False}, {"screen_view_first": True, "screen_notice": False, "updates": "list_only"}),
])
def test_a_shared_pc_gets_careful_switches(bench, shared, expected):
    assert bench.run("new", answers(shared=shared)).ok
    assert _json(bench, "/etc/vpc/root.json")["switches"] == expected


def test_staging_takes_the_test_certificates(bench):
    assert bench.run("new", answers(staging=True)).ok
    assert "staging" in _json(bench, "/home/u/.config/vpc/agent.json")["acme"]["directory"]
    assert _json(bench, "/etc/vpc/setup.json")["staging"] is True


def test_the_page_files_are_made_from_the_peers(bench):
    bench.facts["peers"] = {
        "mine.example": {"name": "mercy", "page": "mine", "root_pub": "p", "shared": False},
        "theirs.example": {"name": "boss", "page": "theirs", "others": [{"host": "third.example", "name": "t"}]},
    }
    assert bench.run("new").ok
    pcs = _json(bench, "/etc/vpc/pcs.json")
    assert pcs["origins"] == ["https://theirs.example", "https://pc.example"]
    assert [p["host"] for p in pcs["peers"]] == ["mine.example", "theirs.example"]
    assert pcs["others"] == [{"host": "third.example", "name": "t"}]
    assert _json(bench, "/etc/vpc/manifest.webmanifest") == {"name": "girni"}
    assert bench.path("/etc/vpc/page.json").stat().st_mode & 0o777 == 0o644


def _alone_beside(theirs_shared: bool) -> dict:
    """The page files (real `vpc.common.page`) of a PC that only he uses, beside a PC whose page it has accepted."""
    w = SimpleNamespace(name="desk", host="desk.example", shared=False, copies=True, bot_username="")
    peer = {"name": "lab", "page": "theirs", "shared": theirs_shared, "root_pub": "p"}
    release = SimpleNamespace(files={}, build=BUILD, changes=[])
    found = page.contents(w, {"peers": {"lab.example": peer}}, release)
    return {path.rsplit("/", 1)[1]: json.loads(text) for path, text in found.items()}


def test_the_pc_whose_page_does_not_list_the_others_has_its_name_on_the_phone():
    files = _alone_beside(theirs_shared=False)                                      # as vpc-root writes them
    assert files["manifest.webmanifest"]["name"] == "Docketrun Assist desk"
    assert files["page.json"]["home"] == "lab.example"


def test_a_pc_that_only_he_uses_never_accepts_the_page_of_a_shared_one():
    files = _alone_beside(theirs_shared=True)           # it was shared itself until `--change shared`
    assert files["pcs.json"]["origins"] == ["https://desk.example"]
    assert files["manifest.webmanifest"]["name"] == "Docketrun Assist" and files["page.json"]["home"] is None


@pytest.mark.parametrize("facts, names", [
    ({"desktop": None}, []),
    ({"desktop": "gnome", "session": "x11"}, []),
    ({"desktop": "gnome", "session": "wayland", "gnome": "42.9"}, ["gnome-42"]),
    ({"desktop": "gnome", "session": "wayland", "gnome": "48.1"}, []),
])
def test_the_extension_comes_only_on_wayland_and_for_this_gnome(bench, facts, names):
    bench.facts.update(facts)
    todo = desktop.do(answers(), {**bench.facts, "kind": "new"}, bench.release)
    assert [do.args["from"].rsplit("/", 1)[1] for do in todo] == names


NO_BACK = {     # a root step without a way back, and why it needs none
    "admin": "a message to the root service, and from there to servers and peers",
    "boot_mark": "a mark for vpc-setup-boot: the exchange between the two marks has the way back",
    "deb": "lies in /opt/vpc.new, whose folder goes as a whole",
    "tree": "lies in /opt/vpc.new, whose folder goes as a whole",
    "gone": "the version before the version before, after everything has worked",
    "state": "the last step of --bot-back: nothing comes after it",
    "tell": "a message to him at the very end",
    "service enable": "what ran before is enabled already: a unit that is new here has 'disable' on its way back",
    "service restart": "the way back of the first step starts it anew from the files that are back",
    "service daemon-reload": "putting a unit back reads the units again by itself",
}
CHANGING = ("name", "address", "server", "join", "bot", "shared")


@pytest.mark.parametrize("form", ["app", "bot"])
@pytest.mark.parametrize("kind", ["new", "update", "repair", "back", "golive", "bot-back",
                                  *(f"change:{what}" for what in CHANGING)])
def test_each_root_step_has_its_way_back_or_needs_none(bench, kind, form):
    if kind == "new":
        bench.old_bot()
        told = answers() if form == "app" else answers(server={"no_address": True}, front=None, pin=None)
    else:
        bench.installed(form, **({"staging": True} if kind == "golive" else {}))
        told = {}
    todo = bench.plan(kind, told)
    for do in (one for one in todo if one.root and not one.back):
        what = f"service {do.args['do']}" if do.call == "service" else do.call
        assert what in NO_BACK, do.say
        assert what != "tree" or do.args["to"].startswith("/opt/vpc.new"), do.say
        assert what != "gone" or do.args["path"].endswith(".older"), do.say
        assert what != "state" or do is todo[-1], do.say


def test_the_packages_by_kind_of_pc():
    always = "python3-venv python3-cryptography tmux curl iw git".split()
    assert packages.names(False, {"desktop": "gnome"}) == always
    assert packages.names(True, {"desktop": None}) == always + ["lsof", "ffmpeg", "poppler-utils", "rfkill"]
    desk = packages.names(True, {"desktop": "gnome", "ubuntu": "24.04", "ipmi": True})
    assert {"ipmitool", "libspeexdsp1", "gir1.2-wnck-3.0"} <= set(desk)
    assert "gir1.2-wnck-3.0" not in packages.names(True, {"desktop": "gnome", "ubuntu": "26.04"})
