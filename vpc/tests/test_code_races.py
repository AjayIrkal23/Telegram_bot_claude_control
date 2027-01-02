"""Twenty savings at once (contracts 23.1), as from a phone that sends again and a computer beside it: one wins, the others hear
that it changed, and nothing half is left."""
from test_code_world import do, scenario


async def at_once(w, act: str, many: list[dict]) -> list[dict]:
    """All of them are on their way before the first answer is read."""
    numbers = []
    for args in many:
        w.b.number += 1
        numbers.append(w.b.number)
        await w.b.send(t="req", id=w.b.number, act=act, args=args)
    return [await w.b.until(lambda m, n=number: m["t"] == "res" and m["id"] == n, 30) for number in numbers]


@scenario
async def test_twenty_savings_over_one_version(w, tmp_path):
    folder = tmp_path / "p"
    folder.mkdir()
    path = folder / "a.ts"
    path.write_text("one\n")
    opened = await do(w, "code.open", path=str(path))
    answers = await at_once(w, "code.save", [{"path": str(path), "text": f"text {i}\n", "sha256": opened["sha256"]} for i in range(20)])
    won = [i for i, answer in enumerate(answers) if answer["ok"]]
    assert len(won) == 1 and {answer["code"] for answer in answers if not answer["ok"]} == {"busy"}
    assert path.read_text() == f"text {won[0]}\n" and [p.name for p in folder.iterdir()] == ["a.ts"]


@scenario
async def test_twenty_new_files_of_one_name(w, tmp_path):
    folder = tmp_path / "p"
    folder.mkdir()
    path = folder / "new.ts"
    answers = await at_once(w, "code.save", [{"path": str(path), "text": f"text {i}\n", "sha256": ""} for i in range(20)])
    won = [i for i, answer in enumerate(answers) if answer["ok"]]
    assert len(won) == 1 and {answer["code"] for answer in answers if not answer["ok"]} == {"busy"}
    assert path.read_text() == f"text {won[0]}\n" and [p.name for p in folder.iterdir()] == ["new.ts"]
