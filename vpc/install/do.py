"""One step of a run (contracts 28.2): what is done, how it is put back, and what of it must never be shown."""
from dataclasses import dataclass, field

HIDDEN = "•••"
LATER = "\x00later:"            # a secret that the window hands over when its step comes (after a power cut)


@dataclass(frozen=True)
class Do:
    say: str                                  # what he reads: "Installing 12 packages"
    root: bool = False
    run: tuple[str, ...] = ()                 # an argument list, only as the user
    write: tuple[str, int, str] | None = None  # path, mode, text
    call: str = ""                            # a name of calls.py
    args: dict = field(default_factory=dict)
    secret: tuple[str, ...] = ()              # the keys of `args` that no log shows ("text": the text of `write`)
    back: "tuple[Do, ...]" = ()
    timeout: int = 60
    soft: bool = False                        # a failure is a note (a server, Telegram, a peer), never a reason
    otherwise: "tuple[Do, ...]" = ()          # run when the step answers that the old bot has to come back

    def masked(self) -> dict:
        """As it is written to the journal and shown by --dry-run."""
        args = {key: HIDDEN if key in self.secret else value for key, value in self.args.items()}
        write = self.write
        if write and "text" in self.secret:
            write = (write[0], write[1], HIDDEN)
        out = {"say": self.say, "root": self.root, "run": list(self.run), "write": list(write) if write else None,
               "call": self.call, "args": args, "secret": list(self.secret), "timeout": self.timeout,
               "soft": self.soft}
        if self.back:
            out["back"] = [one.masked() for one in self.back]
        return out

    def show(self) -> str:
        """One line for --dry-run: what it would touch."""
        shown = self.masked()
        what = " ".join(shown["run"]) or (f"write {shown['write'][0]} {shown['write'][1]:o}" if shown["write"] else "")
        what = what or f"{shown['call']} " + " ".join(f"{k}={v}" for k, v in shown["args"].items() if k != "text")
        return f"{'root' if self.root else 'you '}  {self.say}: {what}".rstrip()


def from_json(data: dict) -> Do:
    """A step of the journal (the way back after a power cut)."""
    write = data.get("write")
    return Do(say=data.get("say", ""), root=bool(data.get("root")), run=tuple(data.get("run") or ()),
              write=tuple(write) if write else None, call=data.get("call", ""), args=dict(data.get("args") or {}),
              secret=tuple(data.get("secret") or ()), timeout=data.get("timeout", 60), soft=bool(data.get("soft")),
              back=tuple(from_json(one) for one in data.get("back") or ()))
