"""The values that are checked against the outside (contracts 28.3, 28.4): the invitation, the address, the bot and
its owner. Every way ends in a sentence, also without a network."""
import hashlib
import re
import time

from vpc.root.auth import peername

from . import line, reach, telegram
from .answer import error, note, ok
from .questions import MAKE, SHARED_BOT, STAYS, WITHOUT, invitation, shared_of

GONE = "The bot in this invitation has a new token by now. Type it here, or make a new invitation."
WRONG_TOKEN = "Telegram does not know this token. Copy it again from BotFather."
FOREIGN = "Another program is answering for this bot. Stop it, or make a new token in BotFather (/revoke)."
COPY = ("Copy it on this PC itself: open the app there in a browser, or carry it on a stick or by your own mail. Not "
        "through the chat of the bot; what looks like an invitation is deleted there.")


def _when(until: int) -> str:
    moment, today = time.localtime(until), time.localtime()
    day = "today" if moment[:3] == today[:3] else \
        "tomorrow" if moment[:3] == time.localtime(time.time() + 86400)[:3] else time.strftime("%d %B", moment)
    return f"{day} {time.strftime('%H:%M', moment)}"


def invite(value, answers: dict, facts: dict) -> dict:
    if value in (None, ""):
        return ok()
    try:
        found = line.read(value)
    except ValueError as wrong:
        return error(str(wrong))
    if found["kind"] == "server":
        return ok("This is the line of your server.", as_="server")
    if facts.get("_staging") or (facts.get("installed") or {}).get("staging"):
        return error("A test setup (--staging) joins no other PC. Leave the invitation out, or set up without it.")
    name = found["from"]["name"]
    brings = [what for key, what in (("front", "the address of your server"), ("bot", "your bot"),
                                     ("login", "the web login")) if key in found]
    text = f"From {name}, valid until {_when(found['until'])}." + (f" It brings: {', '.join(brings)}." if brings else "")
    more = {"from": name, "advice": COPY}
    if "bot" in found:
        try:
            more["bot_name"] = telegram.me(found["bot"])["username"]
        except telegram.Refused as refused:
            if refused.code == 401:
                return note(f"{text} {GONE}", **more)
    return ok(text, **more)


def server(value, answers: dict, facts: dict) -> dict:
    had_app = (facts.get("installed") or {}).get("form") == "app"
    if isinstance(value, dict):
        if value.get("no_address"):
            return error(STAYS) if had_app else ok()
        kept = (facts.get("kept") or {}).get("host")
        if value.get("kept") and kept:
            return ok(f"✓ The address this PC had: https://{kept}", host=kept)
        return error("Paste the line of your server.")
    text = str(value or "").strip()
    if not text:
        return error(STAYS) if had_app else note(" ".join(WITHOUT), passed=False, box="no_address")
    return _line(text, facts) if text.startswith(line.PREFIX) else _address(text)


def _line(text: str, facts: dict) -> dict:
    try:
        found = line.read(text)
    except ValueError as wrong:
        return error(str(wrong))
    if "front" not in found:
        return error("This invitation brings no server. Paste the line of your server here.")
    front = facts.get("_front") or line.front_for(found)
    host, pc = front["host"], found.get("pc") or {}
    named_only = bool(pc) and "key" not in pc          # a name that was given by hand, for a key that is made here
    if named_only and host != (facts.get("kept") or {}).get("host") and reach.config_of(host):
        return error(f"{host} belongs to a PC that is running. Take the line without a name.")
    answer = reach.link(found["front"]["addr"], host, front["key"], found["join"], found["front"]["cert_sha256"])
    if answer["state"] == "ok":
        text = f"✓ Your server answers. This PC gets the address https://{host}"
        if not pc:
            text += ". The name belongs to a key of this PC, so nobody else can take it."
        return ok(text, host=host)
    if answer["state"] == "cert":
        return error(reach.OTHER)
    if answer["state"] == "down":
        at = found["front"]["addr"].rpartition(":")[0]
        return error(reach.DOWN.format(at) if reach.online() else reach.NO_NETWORK)
    why = answer["why"]
    if named_only and not why:
        command = f"python3 vpc/server/keys.py --pc-hash {host}={hashlib.sha256(front['key'].encode()).hexdigest()}"
        return error(f"At the PC with the keys of your server: {command}, then a deploy of the server's app.",
                     command=command, host=host)
    if why == "limit":
        return note(reach.REFUSED[why], host=host)
    return error(reach.REFUSED[why] + ("" if why else " Get a new line: in the app, Your PCs, Add a PC."))


def _address(text: str) -> dict:
    """An address alone opens nothing; the sentence says what is there."""
    host = re.sub(r"^[a-z]+://", "", text.lower()).split("/")[0]
    if not line.DOMAIN.fullmatch(host):
        return error("That is no address. Paste the line of your server: it begins with vpc1.")
    config = reach.config_of(host)
    if config:
        pc = config["pc"][:20]
        return error(f"This is the address of {pc}. Each PC gets one of its own. In {pc}'s app: Your PCs, Add a PC, "
                     "Make an invitation. Paste that here.")
    first, _, rest = host.partition(".")
    domain = rest if re.fullmatch(r"pc(-[a-z0-9-]+)?", first) and "." in rest else host
    if reach.is_front(f"pc.{domain}"):
        return error("Your server is there, but it does not know this PC yet. Paste the line of the server here: it "
                     "stands in ~/.config/vpc-front on the PC where the server was set up, or comes with an "
                     "invitation.")
    if not reach.online():
        return error(reach.NO_NETWORK)
    return error(f"No Docketrun Assist server answers at {host}. Without a server of your own go on without an "
                 "address.")


def bot(value, answers: dict, facts: dict) -> dict:
    if not isinstance(value, dict):
        return error("Paste the token of the bot.")
    if value.get("keep"):
        token = facts.get("_kept_token") if facts.get("bot") else None
        if not token:
            return error("No bot runs on this PC.")
    elif value.get("same"):
        token = (invitation(answers) or {}).get("bot")
        if not token:
            return error("The invitation brings no bot. Type the token here.")
    else:
        token = str(value.get("token") or "").strip()
    try:
        about = telegram.me(token)
        hook = telegram.webhook(token)["host"]
        if hook and not value.get("take"):
            return error(f"Another service receives the messages of this bot ({hook}). It would stop working. Take "
                         "another bot, or take this one over now.", webhook=hook)
        if hook:
            telegram.unhook(token)
        stays = telegram.described(token)
    except telegram.Refused as refused:
        if refused.code == 401:
            return error(GONE if value.get("same") else WRONG_TOKEN)
        return error(telegram.NO_ANSWER)
    username = about["username"]
    found = {"username": username, "name": about["name"]}
    text = f"✓ @{username}, called “{about['name']}”."
    if value.get("keep"):
        text = f"The bot that runs on this PC: @{username}."
    if hook:
        text, found["unhooked"] = f"@{username} no longer sends to {hook}.", hook
    if stays:
        text += " Its description stays as it is."
    if (value.get("same") or value.get("keep")) and shared_of(answers, facts) != "no":
        return note(SHARED_BOT if value.get("same") else f"{text} {SHARED_BOT}", **found)
    return ok(text, **found)


def owner(value, answers: dict, facts: dict) -> dict:
    """Who owns this PC is found out here and never taken from a text that somebody else may have made."""
    token = facts.get("_token")
    if not token:
        return error("First choose the bot.")
    if value == "other":
        return note("Type your Telegram number.", passed=False, type_number=True)
    try:
        if isinstance(value, dict):
            ident, number = value.get("id"), value.get("number")
            if type(ident) is not int or not 0 < ident < 2**52:
                return error("That is no Telegram number. It has only digits.")
            if number is None:
                telegram.prove(token, ident, facts["_number"])
                return note("Enter the number that the bot has just sent you.", passed=False, sent=True)
            if facts.get("_sent") != (ident, str(number).strip()):
                return error("That is not the number.", resend=True)
            value = ident
        elif type(value) is not int or not (facts.get("_unattended") or value in facts.get("_confirmed", ())):
            return error("Tap Start in your bot first.")
        return _on_the_bot(value, token, answers, facts)
    except telegram.Refused as refused:
        if refused.code == 403:
            name = facts.get("_bot_name") or "your_bot"
            return error(f"Tap Start in @{name} first, then try again.")
        return error(telegram.NO_ANSWER)


def _on_the_bot(ident: int, token: str, answers: dict, facts: dict) -> dict:
    """What else is on this bot; its list is kept for his chat, so only now it can be read (26.5)."""
    who = telegram.who(token, ident)
    others = [one for one in telegram.board(token, ident) if one["id"] != facts.get("pc_id")]
    names = " and ".join(one["name"] for one in others)
    found = {"owner": who, "others": [one["name"] for one in others]}
    if answers.get("name") in found["others"]:
        answer = error(peername.called(answers["name"]), **found)
        return answer | {"questions": [MAKE["name"](facts, answers, None)]}
    running = (facts.get("bot_says") or {}).get("bot_id")
    if not others and str(running) != token.partition(":")[0] and telegram.foreign(token):
        return error(FOREIGN, again=True)
    text = f"✓ {who['name'] or 'Number …' + str(ident)[-4:]} is the owner. The bot answers nobody else."
    notes = []
    if others and not invitation(answers):
        if any(one["host"] for one in others):
            notes.append(f"This bot has {names} already. Make an invitation there, so that they know each other.")
            found["invite_first"] = True
        else:
            notes.append(f"This bot is on {names} too.")
    if others and shared_of(answers, facts) != "no":
        notes.append(SHARED_BOT)
    return note(" ".join([text, *notes]), **found) if notes else ok(text, **found)
