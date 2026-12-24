"""The pages about files, with sample data."""
import time
import files_views as F
import views as V
NOW = time.time()
app = lambda view: f"https://pc.docketrun.in/tg/?pc=mercy&view={view}"
no = lambda view: None
IN = {"key": "in", "label": "From Telegram"}
MER = [IN, {"key": "a", "label": "Downloads"}, {"key": "b", "label": "RLIPL"}, {"key": "c", "label": "docketrun-compute-redesign-deck"}]
def f(name, size, **m): return {"name": name, "size": size, "kind": "document", "at": NOW, "message": 1, "file_id": "x", **m}
def q(*files): return {"id": "0a1b2c3d", "files": list(files), "target": ["mercy", "in"]}
three = [f("IMG_2041.jpg", 5.2e6), f("notes.txt", 12e3), f("report.pdf", 9e6)]
three = [{**x, "size": int(x["size"])} for x in three]
def ok(x, name=None): return {**x, "saved": {"name": name or x["name"], "folder": "/home/mercy/Downloads/From Telegram", "size": x["size"]}}
film = f("film.mp4", 1_200_000_000)
def view(rows, **m): return {"until": NOW + 900, "id": "x", "label": "Downloads", "up": None, "page": 0, "pages": 3, "marked": {"n": 0, "bytes": 0}, "rows": rows, **m}
def row(n, t="file", s=0, m=False): return {"id": "a", "name": n, "type": t, "size": s, "marked": m}
FILES = [row("deck", "dir"), row("From Telegram", "dir"), row("invoice-2026-12.pdf", s=182_000), row("IMG_2041.jpg", s=5_200_000, m=True), row("Screen recording 2026-12-22 at 18.04.mp4", s=48_000_000, m=True), row("notes.txt", s=900), row("raisin-export.xlsx", s=1_250_000), row("Zoom_installer.deb", s=212_000_000)]
INFO = {"account": "owner@example.com (Max)", "logged_in": True, "github": "owner-gh", "sessions": 2, "free_gb": 19, "total_gb": 31, "busy": 12}
GROUPS = {
 "pc": [
  ("mercy, its app runs", {"page": V.pc_page("mercy", INFO, True, True)}),
  ("girni, its app runs", {"page": V.pc_page("girni", INFO, False, True)}),
  ("mercy without the app", {"page": V.pc_page("mercy", INFO, True)}),
 ],
 "in-1": [
  ("the first question", {"page": F.question("mercy", q(*three), [("mercy", MER), ("girni", [IN])], [], app, True)}),
  ("one file, girni off", {"page": F.question("mercy", q(three[2]), [("mercy", [IN])], [], app, False)}),
  ("without the app, girni slow", {"page": F.question("mercy", q(*three), [("mercy", [IN])], ["girni"], no, False)}),
  ("one is too large", {"page": F.question("mercy", q(*three, film), [("mercy", MER[:3]), ("girni", [IN])], [], app, False)}),
  ("only a large one", {"page": F.question("mercy", q(film), [("mercy", MER)], [], app, False)}),
  ("no PC answers", {"page": F.question("mercy", q(*three), [], [], no, False)}),
 ],
 "in-2": [
  ("on the way", {"page": F.progress("mercy", 2, 3, three[0])}),
  ("all there", {"page": F.result("mercy", q(*map(ok, three)), app)}),
  ("a name was taken", {"page": F.result("mercy", q(ok(three[0]), ok(three[1], "notes (2).txt")), app)}),
  ("girni went off", {"page": F.result("girni", q(ok(three[0]), {**three[1], "why": "girni does not answer."}, {**three[2], "why": "girni does not answer."}, film), app)}),
  ("disk nearly full", {"page": F.result("mercy", q(*[{**x, "why": "The disk of mercy is nearly full."} for x in three]), no)}),
  ("cancelled", {"page": F.cancelled()}),
 ],
 "out": [
  ("not allowed", {"page": F.closed("mercy", app("chat-files"))}),
  ("the places", {"page": F.folder("mercy", view([row(n, "dir") for n in ("Home", "Downloads", "From Telegram", "CODE_FILES")], id=None, label="", pages=1), True)}),
  ("a folder", {"page": F.folder("mercy", view(FILES, marked={"n": 2, "bytes": 53_200_000}), False)}),
  ("sending", {"page": F.sending("mercy")}),
  ("sent", {"page": F.sent("mercy", {"sent": 2, "too_large": [], "failed": [], "until": 1}, app("files"))}),
  ("not all", {"page": F.sent("mercy", {"sent": 2, "too_large": ["Zoom_installer.deb"], "failed": ["notes.txt"], "why": "The line to Telegram broke (TimeoutError).", "until": 1}, app("files"))}),
 ],
}
