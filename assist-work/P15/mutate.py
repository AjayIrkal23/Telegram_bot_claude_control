"""Breaks what is safety, one place at a time, in a scratch copy, and says which test sees it."""
import pathlib, shutil, subprocess, sys
SRC, DST = pathlib.Path("/home/mercy/.cache/bot-next"), pathlib.Path.home() / ".cache/assist-work/P15/mut"
if DST.exists(): shutil.rmtree(DST)
DST.mkdir(parents=True)
subprocess.run(["rsync", "-a", "--exclude", "web/node_modules", "--exclude", ".venv", "--exclude", ".git", "--exclude", "web/dist", f"{SRC}/vpc", f"{SRC}/chatfiles.py", str(DST)], check=True)
A = "vpc/agent/"
CASES = [
 ("any host may get the files", A+"transfercopy.py", 'host, up = self.others.get(query.get("to", "")), ', 'host, up = self.others.get(query.get("to", ""), query.get("to")), ', "copy_refused"),
 ("a token may be an address", A+"transfercopy.py", "not all(TOKEN.fullmatch(one) for one in up)", "False", "copy_refused"),
 ("a redirect is followed", A+"transferpush.py", "allow_redirects=False", "allow_redirects=True", "copy_refused"),
 ("the certificate is not checked", A+"transfercopy.py", "ssl=ssl.create_default_context(cafile=ca)", "ssl=False", "copy_refused"),
 ("a lock does not end a copy", A+"transfer.py", "            self.copies.end(device)\n", "", "copy_refused"),
 ("the copy belongs to any device", A+"transfercopy.py", "(copy.ctx.device, copy.to, copy.of) != (token.ctx.device, query[\"to\"], of)", "False", "copy"),
 ("a wrong sum keeps its name", A+"transferup.py", "if total.hex() != want:", "if False:", "sum"),
 ("as root a wrong sum goes through", A+"transferup.py", "total.at == whole and total.hex() != want:", "False:", "sum"),
 ("damaged parts stay", A+"transferup.py", "await in_thread(drop_part, place)", "pass", "sum"),
 ("a link at the place of the file is followed", A+"transferdown.py", " | os.O_NOFOLLOW", "", "range"),
 ("a download goes on in another version", A+"transferdown.py", "same = token.mark in (None, mark) and ", "same = ", "range"),
 ("a second download over the same address", A+"transferdown.py", "if token.through and not (part and part[0]):", "if False:", "range"),
 ("five at once", A+"transfer.py", "len(mine) >= EACH or ", "", "range"),
 ("the idle lock leaves downloads", A+"transfer.py", 'not running and one.what == "up"', "not running", "range"),
 ("an address lives for ever", A+"transfer.py", "token.until = self.app.clock.mono() + BROKEN", 'token.until = float("inf")', "range"),
 ("any file can be deleted", A+"transferbook.py", 'path.endswith(".vpc-part") and ', "", "book"),
 ("arguments of root actions are kept", A+"signed.py", None, None, "book"),
 ("the list is open while it is locked", A+"areas/transfers.py", None, None, "list"),
 ("the source changes while it is sent", A+"transferpush.py", "if (found.st_size, found.st_mtime_ns) != (self.size, self.time):", "if False:", "copy"),
 ("a stopped copy goes on over there", A+"transferarrive.py", 'if copy["id"] in self.stopped:', "if False:", "copy_refused"),
 ("a stranger writes into the book", A+"transferarrive.py", 'or query.get("from") not in self.others', "", "copy"),
]
only = sys.argv[1:]
for what, file, old, new, tests in CASES:
    if old is None or (only and not any(o in what for o in only)): continue
    path = DST / file; text = path.read_text()
    if text.count(old) != 1: print(f"??   {what}: found {text.count(old)} times"); continue
    path.write_text(text.replace(old, new))
    names = [f"vpc/tests/test_transfer_{tests}.py"] + ([f"vpc/tests/test_transfer_copy_refused.py"] if tests == "copy" else [])
    run = subprocess.run([str(SRC / "vpc/.venv/bin/python"), "-m", "pytest", *names, "-q", "-x", "-p", "no:cacheprovider"], cwd=DST, capture_output=True, text=True, timeout=300)
    path.write_text(text)
    failed = [line for line in run.stdout.splitlines() if line.startswith("FAILED")]
    print(("seen " if run.returncode == 1 and failed else "MISSED") + f" {what}: {failed[0][:150] if failed else run.stdout.splitlines()[-1][:150]}", flush=True)
shutil.rmtree(DST)
