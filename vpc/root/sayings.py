"""What vpc-root has to say (contracts 16): each event as one message with its buttons. `Notices` sends them."""
import hashlib
import html
from urllib.parse import quote

from .config import APP

LOGIN, PCS = ("access", "app", "login"), ("access", "pcs", "pcs")      # kind, view and tag of those notifications
LOGIN_OFF, DOOR = "sudo vpc login off switches the web login off", "sudo vpc off shuts the whole app"
# each button that our bot has to answer, as it is typed at the PC instead; {} is what its data names after the PC.
# "Not me" under the question needs both: a lock leaves a browser that signed in looking, `login off` a stranger waiting
AT_THE_PC = {
    "remove": "sudo vpc remove {} removes this browser", "notme": LOGIN_OFF,
    "loginoff": "sudo vpc login off switches the password off", "closedoor": DOOR,
    "deny": f"{LOGIN_OFF}, {DOOR}", "lock": "sudo vpc lock locks this PC"}


def at_the_pc(payload: dict, takes_passes: bool) -> dict:
    """The message without those buttons and with one sentence in their place, for a chat that the bot of before reads.
    A button that opens the app stays, and OK, which that bot knows too."""
    rows = payload.get("reply_markup", {}).get("inline_keyboard", [])
    ours = [one["callback_data"].split(":") for row in rows for one in row
            if one.get("callback_data", "").startswith("vpc:")]
    if not ours:
        return dict(payload)
    left = [[one for one in row if not one.get("callback_data", "").startswith("vpc:")] for row in rows]
    says = AT_THE_PC | ({"notme": DOOR, "deny": DOOR} if takes_passes else {})     # their password is another PC's
    done = payload["text"].endswith(" was switched off.")          # login_changed: then nothing is left to switch off
    parts = [says[kind].format(*more[:1]) for _, kind, _, *more in ours if not (done and says[kind] == LOGIN_OFF)]
    sentence = f"At the PC: {', '.join(parts)}."
    return {**payload, "text": f"{payload['text']}\n{html.escape(sentence)}",
            "reply_markup": {"inline_keyboard": [row for row in left if row]}}


def tag(pc: str) -> str:
    """The PC in the data of a button, exactly as the bot's views.tag makes it."""
    return pc if len(pc.encode()) <= 12 and ":" not in pc else hashlib.sha1(pc.encode()).hexdigest()[:10]


def _button(text: str, data: str) -> dict:
    return {"text": text, "callback_data": data}


class Sayings:
    def paired(self, label: str, platform: str) -> None:
        self.say(f"New device: {label} ({platform}) can now control {self.config.pc}.",
                 push=("access", "paired", "paired"))

    def web_added(self, label: str, device: str) -> None:
        self.say(f"{label} is connected.", False, _button("Remove", f"vpc:remove:{tag(self.config.pc)}:{device}"),
                 push=("access", "paired", "paired"))

    def lockout(self, text: str) -> None:
        self.say(text, push=("access", "paired", "lockout"))

    def _app(self, text: str, view: str) -> dict:
        url = f"https://{self.config.host}/tg/?pc={quote(self.config.pc)}&view={view}"
        return {"text": text, "web_app": {"url": url}}

    def signed_in(self, entry: dict) -> None:         # a new browser; five an hour, then one line that says so
        now = self.clock.now()
        times = self._times["signed_in"] = [*(t for t in self._times.get("signed_in", []) if now - t < 3600), now]
        if len(times) <= 6:
            can = "and control with the PIN" if self.core.login.first == "pin" else "not control"
            # one that was connected before keeps what it may do (25.3)
            may = "It controls this PC as before." if entry.get("control") else f"It can look, {can}."
            text = f"{entry['browser']} signed in at {self.config.pc} with your password. {may}"
            button = _button("Not me", f"vpc:notme:{tag(self.config.pc)}:{entry['id']}:{entry['login']['round']}")
            more = f"More browsers signed in, the last one {entry['browser']}. Look at Paired devices."
            self.say(text if len(times) < 6 else more, False, button, push=("access", "paired", "signed"))

    def login_changed(self, change: dict) -> None:       # {what: set | changed | switched off, round}
        button = _button("Not me", f"vpc:notme:{tag(self.config.pc)}::{change['round']}")
        self.say(f"The web login of {self.config.pc} was {change['what']}.", False, button, push=LOGIN)

    def guessing(self) -> None:
        self.say(f"Somebody is trying passwords at {self.config.host}: {self.core.guesses.wrong_hour()} wrong "
                 "ones within an hour. Nobody got in. Your own browsers still get in. Nothing has to be done.", False,
                 self._app("Web login", "app"),
                 _button("Switch the password off", f"vpc:loginoff:{tag(self.config.pc)}"),
                 _button("Close the browser door", f"vpc:closedoor:{tag(self.config.pc)}"), push=LOGIN)

    def login_ended(self, name: str) -> None:
        self.say(f"The web login of {self.config.pc} has ended, because {name} belongs to it now.", push=LOGIN)

    def pin_set(self, change: dict) -> None:
        self.say(f"The PIN of {self.config.pc} was {change['what']}.", push=("access", "app", "pin"))

    def pc_joined(self, name: str, host: str) -> None:
        self.say(f"{name} is one of your PCs now.", False, self._app("Take it off", "pcs"), push=PCS)

    def pc_left(self, name: str) -> None:
        self.say(f"{name} was removed at that PC.", True, push=PCS)

    def pc_renamed(self, old: str, new: str) -> None:
        self._enough("pc_renamed")      # its own word: a PC that changes its name all the time must not fill the chat
        self.say(f"{old} calls itself {new} now. If that was not you, take it off the list.", push=PCS)

    def locked_by(self, name: str) -> None:
        """A PC that others use locked this one (27.4): with the way to shut it out, behind the unlock."""
        self.say(f"{name} locked your PCs.", False, self._app(f"Take {name} off the list", "pcs"),
                 push=("away", "pcs", "pcs"))

    def reverted(self, what: str, stuck: bool = False) -> None:
        """A change of vpc-root or of the agent went back by itself, or (stuck) could not be put back."""
        end = "could not be put back. Look at it." if stuck else "went back after 60\u00a0s."    # no line ends before "s"
        self.say(f"{what[:200]} on {self.config.pc} {end}", silent=True, push=("change", "activity", "change"))

    def code_changed(self) -> None:
        state = self.core.store.state
        if state["announced"] and state["code"] == state["announced"]:      # the setup said that this build comes
            self.core.store.edit_quietly("state", lambda new: new.update(announced=""))
            return
        self.say(f"The code of {APP} on {self.config.pc} changed.", push=("access", "activity", "code"))

    def damaged(self, names: list[str]) -> None:
        """Notes of ours that could not be read; what they held is closed (store.py)."""
        # A joining after a lost list saves the new PC alone, and browsers then forget the others.
        mend = (f" Before you join a PC again, mend {self.core.store.path('peers')}.broken, put it back as peers.json "
                "and run: sudo systemctl restart vpc-root." if "peers" in names else "")
        self.say(f"Notes of {APP} on {self.config.pc} were damaged ({', '.join(names)}). What they held is "
                 f"closed. At the PC: sudo vpc status, then sudo vpc on, sudo vpc pin or sudo vpc pair.{mend}",
                 push=("access", "activity", "code"))
