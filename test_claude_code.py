"""What claude shows and asks in its pane (the link, the trust prompt, the pickers of another account) and its trust file."""
import asyncio
import json
import threading
from pathlib import Path

import pytest

import sessions

TRUST_PROMPT_CMD = ["sh", "-c", "printf 'Trust %s? [y/N] ' \"$PWD\"; read a; [ \"$a\" = y ] || exit 1; "
                                 "echo 'Continue at https://claude.ai/code?environment=env_T'; sleep 60"]


def test_wait_for_url_answers_remote_control_trust_prompt(tmp_path: Path):
    """claude ≥2.1.294 remote-control asks `Trust <dir>? [y/N]` in an untrusted folder instead of
    exiting: tapping the folder is the consent, so answer y instead of hanging 30 s at the prompt."""
    async def run():
        s = await sessions.start(tmp_path, TRUST_PROMPT_CMD)
        assert await sessions.wait_for_url(s.name, 10) == "https://claude.ai/code?environment=env_T"

    asyncio.run(run())


# claude 2.1.339's two pickers for a chat started under another login, as the bot's journal captured them
# (cursor starts on Exit, then on Go Back; arrows stop at the ends, they do not wrap)
OWNER_DIALOG_TUI = ["bash", "-c", r"""
s=1; i=0
draw() { clear; echo '❯ Stop this here'; echo '▔▔▔▔▔▔▔▔'
  if [ $s = 1 ]; then echo '  This session belongs to another account'; echo '  Started as    another account'
    echo '  Logged in as  me@x.com'; o=('Exit Claude Code' 'Change login' 'Copy to me@x.com and continue')
  else echo '  Copy this session to me@x.com?'
    echo '  Continuing this conversation in a new account shares its history, including the files that Claude read, with that account.'
    o=('Continue' 'Go Back'); fi
  for k in "${!o[@]}"; do p=' '; [ $k = $i ] && p='❯'; echo "  $p ${o[$k]}    "; done
  [ $s = 1 ] && echo '  Enter to confirm · Esc to exit' || echo '  Enter to confirm · Esc to cancel'; }
draw
while IFS= read -rsn1 c; do
  if [ "$c" = $'\e' ]; then read -rsn2 r
    [ "$r" = '[A' ] && [ $i -gt 0 ] && i=$((i - 1)); [ "$r" = '[B' ] && [ $i -lt $((${#o[@]} - 1)) ] && i=$((i + 1))
  elif [ -z "$c" ]; then
    if [ $s = 1 ]; then [ $i = 2 ] || exit 1; s=2; i=1
    elif [ $i = 0 ]; then echo '/remote-control is active · https://claude.ai/code/session_COPY'; sleep 60
    else s=1; i=0; fi
  fi; draw
done"""]


def test_wait_for_url_copies_a_chat_from_another_account(tmp_path: Path):
    """A chat started under another login asks which account to use, then to confirm the copy: the bot
    picks "Copy to <current login> and continue", then Continue (never Exit, Change login or Go Back)."""
    async def run():
        s = await sessions.start(tmp_path, OWNER_DIALOG_TUI, interactive=True)
        assert await sessions.wait_for_url(s.name, 10, sessions.RC_URL_RE) == "https://claude.ai/code/session_COPY"

    asyncio.run(run())


def test_wait_for_url_turns_remote_control_on_in_the_copy(tmp_path: Path):
    """claude 2.1.356: small letters in the footer, and the copy opens without Remote Control."""
    script = OWNER_DIALOG_TUI[2].replace("Enter to confirm", "enter to confirm").replace(
        "echo '/remote-control is active · https://claude.ai/code/session_COPY'; sleep 60",
        "clear; echo 'Copied to me@x.com.'; echo '❯ '; echo '  bypass permissions on'; read -r a; "
        "[ \"$a\" = /remote-control ] && ANSWER; sleep 60")  # with a name behind it claude sends the name as a message
    line = "echo '/remote-control is active · https://claude.ai/code/session_ON'"
    window = ("{ echo '  This session is available in the Claude mobile app and at https://claude.ai/code/session_ON.'; "
              "echo '  ❯ Continue'; echo '  enter to select · esc to close'; read -rsn1 c; [ \"$c\" = $'\\e' ] && echo closed; }")

    async def run(folder: Path, answer: str):
        folder.mkdir()
        s = await sessions.start(folder, ["bash", "-c", script.replace("ANSWER", answer)], interactive=True)
        assert await sessions.wait_for_url(s.name, 20, sessions.RC_URL_RE) == "https://claude.ai/code/session_ON"
        await asyncio.sleep(0.5)
        return await sessions.output(s.name)

    async def both():
        out = await asyncio.gather(run(tmp_path / "line", line), run(tmp_path / "window", window))
        assert "closed" in out[1]  # the window is shut, so that his next message reaches the chat

    asyncio.run(both())


def test_picker_key_on_the_real_screens():
    confirm = ["▔▔▔▔", "  Copy this session to a@b.com?", ("  Continuing this conversation in a new account "
               "shares its history, including the files that Claude read, with that account."),
               "    Continue    ", "  ❯ Go Back                                   ", "  Enter to confirm · Esc to cancel"]
    assert sessions.picker_key(confirm) == "Up"
    assert sessions.picker_key(confirm[:3] + ["  ❯ Continue", "    Go Back"] + confirm[-1:]) == "Enter"
    owner = ["❯ Stop this here", "  This session belongs to another account", "  Started as    another account",
             "  Logged in as  a@b.com", "  ❯ Exit Claude Code", "    Change login",
             "    Copy to a@b.com and continue", "  Enter to confirm · Esc to exit"]
    assert sessions.picker_key(owner) == "Down"
    assert sessions.picker_key(owner + ["❯ "]) is None              # footer not last: a redrawn chat, hands off
    assert sessions.picker_key(owner[:4] + ["  ❯ Exit", "    Change login"] + owner[-1:]) is None  # no copy option
    # 2.1.356 writes the footer in small letters and has a fourth option (23 December 2026)
    newer = owner[:-1] + ["    Continue, and don't ask again for a@b.com → c@d.com", "  enter to confirm · esc to exit"]
    assert sessions.picker_key(newer) == "Down"
    assert sessions.picker_key(confirm[:-1] + ["  enter to confirm · esc to cancel"]) == "Up"


def test_wait_for_url_never_types_into_a_redrawn_chat(tmp_path: Path):
    """A resumed chat may quote the trust prompt in its history: only a prompt on the last line is answered."""
    tui = ["sh", "-c", "echo 'Trust /x? [y/N]'; echo '> '; read a; echo got:$a; sleep 60"]

    async def run():
        s = await sessions.start(tmp_path, tui, interactive=True)
        assert await sessions.wait_for_url(s.name, 2, sessions.RC_URL_RE) is None
        assert "got:" not in await sessions.output(s.name)

    asyncio.run(run())


def test_resumed_chat_link_ignores_links_in_redrawn_history(tmp_path: Path):
    """claude --resume redraws the old chat first: a claude.ai/code link quoted in it is not the live one."""
    tui = ["sh", "-c", "echo 'you: see https://claude.ai/code/session_OLD'; sleep 1; "
                       "echo '/remote-control is active · Continue here, or at https://claude.ai/code/session_LIVE'; "
                       "sleep 60"]

    async def run():
        s = await sessions.start(tmp_path, tui, interactive=True)
        assert await sessions.wait_for_url(s.name, 10, sessions.RC_URL_RE) == "https://claude.ai/code/session_LIVE"

    asyncio.run(run())


def test_trust_keeps_rest_of_config(tmp_path: Path):
    cfg = tmp_path / ".claude.json"
    cfg.write_text(json.dumps({"x": 1, "projects": {"/a": {"allowedTools": ["y"]}}}))
    cfg.chmod(0o600)
    sessions.trust(Path("/a"), cfg)
    sessions.trust(Path("/b"), cfg)
    data = json.loads(cfg.read_text())
    assert data["x"] == 1 and data["projects"]["/a"] == {"allowedTools": ["y"], "hasTrustDialogAccepted": True}
    assert data["projects"]["/b"] == {"hasTrustDialogAccepted": True}
    assert cfg.stat().st_mode & 0o777 == 0o600
    before = cfg.stat().st_mtime_ns
    sessions.trust(Path("/a"), cfg)                  # already trusted: file not rewritten
    assert cfg.stat().st_mtime_ns == before


def test_trust_concurrent_taps(tmp_path: Path):
    """Two folders tapped at once (bot threads, same pid) must both end up trusted."""
    cfg = tmp_path / ".claude.json"
    cfg.write_text(json.dumps({"big": "x" * 2_000_000}))
    errors = []

    def go(p):
        try:
            sessions.trust(Path(p), cfg)
        except Exception as e:  # noqa: BLE001 — collected and asserted below
            errors.append(e)

    threads = [threading.Thread(target=go, args=(f"/p{i}",)) for i in range(4)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert errors == []
    assert not list(tmp_path.glob("*.tmp"))


def test_trust_missing_or_broken_config(tmp_path: Path):
    cfg = tmp_path / ".claude.json"
    sessions.trust(Path("/a"), cfg)                  # no config yet: created, private
    assert json.loads(cfg.read_text())["projects"]["/a"]["hasTrustDialogAccepted"] is True
    assert cfg.stat().st_mode & 0o777 == 0o600
    cfg.write_text("{ not json")                     # never overwrite a file we can't parse
    with pytest.raises(RuntimeError):
        sessions.trust(Path("/b"), cfg, retries=2)
    assert cfg.read_text() == "{ not json"


@pytest.mark.parametrize("text", ["[]", '{"projects": []}', '{"projects": {"/a": 1}}'])
def test_trust_leaves_a_file_alone_that_is_not_what_claude_writes(tmp_path: Path, text):
    cfg = tmp_path / ".claude.json"
    cfg.write_text(text)
    with pytest.raises(RuntimeError, match="not what claude writes"):
        sessions.trust(Path("/a"), cfg)
    assert cfg.read_text() == text


def test_trust_means_the_real_folder_and_keeps_a_linked_config_a_link(tmp_path: Path):
    """claude looks a folder up by where it really is, and a ~/.claude.json that is a link has to stay one."""
    (tmp_path / "real" / "proj").mkdir(parents=True)
    (tmp_path / "link").symlink_to(tmp_path / "real")
    kept = tmp_path / "kept.json"
    kept.write_text("{}")
    cfg = tmp_path / ".claude.json"
    cfg.symlink_to(kept)
    sessions.trust(tmp_path / "link" / "proj", cfg)
    assert cfg.is_symlink() and list(json.loads(kept.read_text())["projects"]) == [str((tmp_path / "real" / "proj").resolve())]
