"""What a row is called: a long name of a program or a device never takes the word that names the setting, and a value
that no list has is a word, not capitals."""
import asyncio

from vpc.agent.desktop import apps, color, dynamic, gs, read

LONG = "The accounting program of the whole harbour and of its three warehouses, network edition"


def labels(rows) -> list[str]:
    return [row.label for row in rows]


def test_a_long_name_of_a_program_keeps_the_word_of_its_setting(monkeypatch):
    answers = [[{"ok": True, "value": ["app1"]}], [{"ok": True, "value": "app1.desktop"}]]    # the programs, then the id of each

    async def batch(ctx, ops, env):
        return answers.pop(0)

    async def listed(ctx, env):
        return [{"id": "app1.desktop", "name": LONG}]
    monkeypatch.setattr(gs, "batch", batch)
    monkeypatch.setattr(apps, "listed", listed)
    found = labels(asyncio.run(dynamic.app_rows(None, {})))
    for _, _, words in dynamic.PARTS:
        assert any(label.endswith(f": {words}") and label.startswith("The accounting") for label in found), words
    assert all(len(label) <= 80 for label in found)
    assert "…: notifications" in found[0]


def test_a_long_name_of_a_screen_keeps_the_word_of_its_setting(monkeypatch):
    async def devices(ctx, env):
        return [{"name": LONG, "path": "/d/1", "enabled": True, "profiles": [("/p/1", "sRGB")]}]
    monkeypatch.setattr(color, "devices", devices)
    found = labels(asyncio.run(dynamic.color_rows(None, {})))
    assert [label.split("…")[1] for label in found] == [": profile", ": colour management"]
    assert all(len(label) <= 80 for label in found)


def test_a_value_that_no_list_has_is_written_as_a_word():
    assert [read.pretty(value) for value in ("TOP", "BOTTOM_LEFT", "prefer-dark", "none", "")] == ["Top", "Bottom left", "Prefer dark", "None", "None"]
    assert read.pretty("en_US.UTF-8") == "En US.UTF 8"          # what is no word in capitals stays as it is
