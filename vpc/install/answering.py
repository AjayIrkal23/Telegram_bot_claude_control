"""The part of Setup that takes the answers: checks them, keeps what they settle, and waits for Start at Telegram."""
import json
import os
import secrets

from . import fileops, line, qr, questions, shown, telegram

FRONT = ".config/vpc/setup-front.json"
ASKED_AGAIN = ("pin", "password")
NOTHING = "Nothing was changed."


class Refused(Exception):
    """One sentence for him; `code` goes into the envelope."""

    def __init__(self, msg: str, code: str = "refused"):
        super().__init__(msg)
        self.code = code


class Answering:
    """Needs: root, facts, answers, front, token, seen, nonce, number, unhooked, remote, staging, kind, questions()."""

    def _private(self) -> dict:
        """facts() with what only this program knows (questions.check)."""
        return self.facts | self.seen | {"_root": str(self.root), "_front": self.front, "_token": self.token,
                                         "_kept_token": self._env_token(), "_number": self.number,
                                         "_staging": self.staging}      # a test setup takes no invitation (28.6)

    def _env_token(self) -> str:
        """The token of the bot that runs here; it is read for a check and never leaves."""
        env = (self.facts.get("bot") or {}).get("env")
        try:
            found = fileops.env_read(self.root / env.lstrip("/")) if env else {}
        except (OSError, UnicodeError):
            return ""
        return found.get("TELEGRAM_BOT_TOKEN", "").strip().strip("\"'")

    def check(self, id: str, value) -> dict:  # noqa: A002 - the name of contracts 30.4
        if self.remote and id in ASKED_AGAIN:          # a run that was broken off asks for it again
            self.remote.secret(id, value)
            return {"ok": True, "level": "ok", "text": "", "found": {}}
        value = shown.unmask(id, value, self.answers.get(id))
        if id == "owner" and isinstance(value, dict) and value.get("number") is None:
            self.number = str(1000 + secrets.randbelow(9000))
        front = self.front
        if id == "server" and isinstance(value, str) and "".join(value.split()).startswith(line.PREFIX):
            self._address(value)
        result = questions.check(id, value, self.answers, self._private())
        if id == "server" and not result["ok"] and "server" in self.answers:
            self.front = front                          # the address of the line that was taken before stays
        if id == "owner" and result["found"].get("sent"):
            self.seen["_sent"] = (value["id"], self.number)
        if result.get("questions"):
            result["questions"] = [shown.question(one, None) for one in result["questions"]]
        if result["ok"] and id in questions.ORDER:
            self._accept(id, value, result["found"])
            if id in ("invite", "shared", "from_shared", "server", "bot", "pin"):   # later questions depend on it
                result["questions"] = self.questions()
        return result

    def _accept(self, id: str, value, found: dict) -> None:
        value = found.get("value", value)
        if id == "invite":
            self._accept_invite(value, found)
            return
        if id == "server" and not isinstance(value, str):
            self.front = None
        if id == "bot":
            value = self._accept_bot(value, found)
        if id == "owner":
            value = found["owner"]["id"]
        self.answers[id] = value

    def _accept_invite(self, value, found: dict) -> None:
        self.seen["_invite_bot"] = found.get("bot_name")
        if not value:
            self.answers.pop("invite", None)
            return
        read = line.read(value)
        if read["kind"] == "server":
            self.answers["server"] = value
            self.answers.pop("invite", None)
        else:
            self.answers["invite"] = value
            if "front" not in read:
                return
            self.answers.setdefault("server", value)
        self._make_front(read)

    def _accept_bot(self, value: dict, found: dict) -> dict:
        if value.get("keep"):
            token = self._env_token()
        elif value.get("same"):
            token = (questions.invitation(self.answers) or {}).get("bot", "")
        else:
            token = value["token"].strip()
            value = value | {"token": token}
        if token != self.token:
            self.nonce, self.seen["_confirmed"] = "", set()
            self.answers.pop("owner", None)
        self.token, self.seen["_bot_name"] = token, found["username"]
        self.unhooked = found.get("unhooked") or self.unhooked
        self.answers |= {"bot_username": found["username"], "bot_id": int(token.partition(":")[0])}
        running = (self.facts.get("bot_says") or {}) if token == self._env_token() else {}
        self.seen["_owners"] = [telegram.who(token, one) for one in running.get("owners", [])]
        self.seen["_confirmed"] |= {one["id"] for one in self.seen["_owners"]}
        return value

    def _saved_front(self) -> dict | None:
        try:
            found = json.loads((self.root / self.facts["home"].lstrip("/") / FRONT).read_text("utf-8"))
            return {"host": str(found["host"]), "key": str(found["key"])}
        except (OSError, ValueError, KeyError, TypeError):
            return None

    def _address(self, text: str) -> None:
        """Made and kept before the check: the question then names the address that this PC gets, and every try asks
        the server for the same key. `--change server` keeps the address that the PC has (27.2)."""
        if self.kind == "change:server":
            try:
                found = json.loads((self.root / self.facts["home"].lstrip("/") / ".config/vpc/agent.json").read_text(
                    "utf-8"))
                self.front = {"host": str(found["host"]), "key": str(found["front"]["key"])}
                return
            except (OSError, ValueError, KeyError, TypeError):
                pass                                    # nothing to keep: as on a PC without an address
        try:
            self._make_front(line.read(text))
        except (ValueError, KeyError):                  # no line, or one without a server: the check says so
            pass

    def _make_front(self, read: dict) -> None:
        """Made at the first check of the address, so that a program that was closed proposes the same one again."""
        self.front = line.front_for(read, self.front)
        if os.getuid() != 0:                            # as root it writes nothing into his home itself
            fileops.write(self.root / self.facts["home"].lstrip("/") / FRONT, json.dumps(self.front).encode(), 0o600)

    def start(self, again: bool = False) -> dict:
        """The link for Start, and whether it was tapped."""
        if not self.token:
            raise Refused("First choose the bot.")
        if self.token == self._env_token():             # nothing is fetched while the bot here runs: it would miss it
            return {"state": "waiting", "link": "", "qr": [], "type_number": True}
        if again or not self.nonce:
            self.nonce = secrets.token_urlsafe(9)
        link = f"https://t.me/{self.seen.get('_bot_name')}?start=setup-{self.nonce}"
        out = {"link": link, "qr": qr.rows(link)}
        try:
            seen = telegram.start_seen(self.token, self.nonce)
        except telegram.Refused:
            raise Refused(telegram.NO_ANSWER) from None
        if not seen:
            return out | {"state": "waiting"}
        self.seen["_confirmed"].add(seen["id"])
        return out | {"state": "found", "owner": seen}
