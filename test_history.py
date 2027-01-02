"""The past chats of a folder, read from claude's files, and the command that resumes one."""
import json
import os
from pathlib import Path

import pytest

import agent
import history


def write_chat(projects: Path, folder: Path, sid: str, entries: list[dict], mtime: float) -> None:
    d = history.project_dir(folder, projects)
    d.mkdir(parents=True, exist_ok=True)
    f = d / f"{sid}.jsonl"
    f.write_text("".join(json.dumps(e, separators=(",", ":")) + "\n" for e in entries))  # compact, like claude
    os.utime(f, (mtime, mtime))


def prompt(folder: Path, content, **kw) -> dict:
    return {"type": "user", "cwd": str(folder), "message": {"role": "user", "content": content}, **kw}


def test_list_chats_titles_order_and_filters(tmp_path: Path):
    projects, folder = tmp_path / "projects", Path("/work/my proj")
    write_chat(projects, folder, "old", [prompt(folder, "fix   the\nbug")], 100)
    write_chat(projects, folder, "titled", [
        prompt(folder, "<command-name>/model</command-name>"),                    # command wrapper: skipped
        prompt(folder, [{"type": "text", "text": "first real prompt"}]),
        {"type": "ai-title", "aiTitle": "AI title"},
        {"type": "custom-title", "customTitle": "old name"},
        {"type": "custom-title", "customTitle": "My rename"},                       # latest rename wins
    ], 300)
    write_chat(projects, folder, "ai", [prompt(folder, "hello"), {"type": "ai-title", "aiTitle": "AI title"}], 200)
    write_chat(projects, folder, "stub", [{"type": "ai-title", "aiTitle": "no prompt"}], 400)   # nothing typed
    write_chat(projects, folder, "meta", [prompt(folder, "hidden", isMeta=True)], 500)
    write_chat(projects, folder, "other", [prompt(Path("/work/my-proj"), "same dir name")], 600)  # encoding clash
    (history.project_dir(folder, projects) / "broken.jsonl").write_text('{"type":"user","cwd":')
    chats = history.list_chats(folder, projects=projects)
    assert [(c.id, c.title) for c in chats] == [("titled", "My rename"), ("ai", "AI title"), ("old", "fix the bug")]
    assert [c.id for c in history.list_chats(folder, limit=2, projects=projects)] == ["titled", "ai"]
    assert history.list_chats(Path("/nowhere"), projects=projects) == []


def test_a_chat_file_that_goes_while_the_list_is_made(tmp_path: Path):
    """A link into nowhere stands for a file that is deleted between the look at the folder and the look at the file."""
    projects, folder = tmp_path / "projects", Path("/work/p")
    write_chat(projects, folder, "stays", [prompt(folder, "hello")], 100)
    (history.project_dir(folder, projects) / "gone.jsonl").symlink_to(tmp_path / "nowhere")
    assert [c.id for c in history.list_chats(folder, projects=projects)] == ["stays"]


def test_a_root_of_projects_that_is_a_link(tmp_path: Path):
    """claude notes where a folder really is; ~/CODE_FILES is a link on girni."""
    real = (tmp_path / "real" / "proj")
    real.mkdir(parents=True)
    (tmp_path / "link").symlink_to(tmp_path / "real")
    projects = tmp_path / "projects"
    write_chat(projects, real.resolve(), "a", [prompt(real.resolve(), "hi")], 100)
    assert [c.id for c in history.list_chats(tmp_path / "link" / "proj", projects=projects)] == ["a"]


def test_a_line_that_is_not_shaped_as_claude_writes_it_hides_nothing(tmp_path: Path):
    projects, folder = tmp_path / "projects", Path("/work/p")
    odd = {"type": "user", "cwd": str(folder), "message": "just text"}
    write_chat(projects, folder, "a", [odd, prompt(folder, "the real one")], 100)
    assert [c.title for c in history.list_chats(folder, projects=projects)] == ["the real one"]


def test_a_line_that_is_no_object_hides_nothing(tmp_path: Path):
    projects, folder = tmp_path / "projects", Path("/work/p")
    write_chat(projects, folder, "a", [['"type":"user"'], ["customTitle"], prompt(folder, "the real one")], 100)
    file = history.project_dir(folder, projects) / "a.jsonl"
    file.write_text('["x",{"type":"user"}]\n' + file.read_text())
    assert [c.title for c in history.list_chats(folder, projects=projects)] == ["the real one"]


@pytest.mark.parametrize("folder, named", [
    ("/w/🚀 rocket", "-w----rocket"),                                     # claude counts an emoji as two characters
    ("/w/日本 é", "-w-----"), ("/" + "b" * 199, "-" + "b" * 199),          # 200 characters are not cut yet
    ("/" + "b" * 200, "-" + "b" * 199 + "-kypj3v")])                       # longer: cut, and a hash of the whole path behind it
def test_the_folder_as_the_real_claude_names_it(tmp_path: Path, folder, named):
    """Looked up with claude 2.1.358 on 24 December 2026. The hash is not rebuilt here: what stands in the chat says which folder it is of."""
    write = tmp_path / "projects" / named
    write.mkdir(parents=True)
    for sid, of in (("mine", folder), ("other", folder + "x")):
        (write / f"{sid}.jsonl").write_text(json.dumps(prompt(Path(of), "hello"), separators=(",", ":")) + "\n")
    assert [c.id for c in history.list_chats(Path(folder), projects=tmp_path / "projects")] == ["mine"]


def test_resume_cmd_keeps_flags_drops_remote_control_subcommand(monkeypatch):
    monkeypatch.setenv("CLAUDE_CMD", "claude remote-control --spawn same-dir --permission-mode bypassPermissions")
    assert agent.resume_cmd("abc", "My Proj") == ["claude", "--permission-mode", "bypassPermissions",
                                                  "--resume", "abc", "--remote-control=My Proj"]
    monkeypatch.setenv("CLAUDE_CMD", "claude remote-control --spawn=worktree")
    assert agent.resume_cmd("abc", "p") == ["claude", "--resume", "abc", "--remote-control=p"]
