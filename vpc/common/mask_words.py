"""The word by word half of mask.py: what a flag, a header, a quote or a pipe announces as secret. What it reads
comes from strangers, so every pattern here runs in linear time."""
import os
import re

HIDE = "***"
NAME = re.compile(r"[A-Za-z0-9_.-]+")
_PIECES = re.compile(r"\s+|\S+")
# a name and its separator, tried only where a run of name characters starts, so it never backs off far
_PAIR = re.compile(r"(?<![A-Za-z0-9_.-])([A-Za-z0-9_.-]+)[\"']?([=:])")
_OPTION = re.compile(r"--[A-Za-z][A-Za-z0-9_-]*(=|$)|-[A-Za-z]$")
_AUTHORITY_END = re.compile(r"[/?#]")

_ANYWHERE = ("password", "passwd", "passphrase", "secret", "token", "credential", "authorization", "cookie",
             "apikey", "privatekey", "signature", "bearer")
_PARTS = {"pass", "pwd", "pw", "key", "keys", "psk", "pin", "otp", "totp", "auth", "oauth", "cred", "creds", "sig",
          "jwt", "sessionid", "passin", "passout"}
_BARE = {"password", "passwd", "passphrase", "psk", "pass", "pwd", "secret", "token", "pin"}       # `password x`
_PLACE = ("file", "path", "dir", "sock")        # such a name says where a secret lies, when a path follows it
_PATH_STARTS = ("/", "./", "~")
_SCHEMES = {"bearer", "basic", "token", "apikey", "digest"}
_SHORT = {  # program: its flags whose value is a secret. "login": any program's login command
    "sshpass": ("-p",), "mysql": ("-p",), "mysqladmin": ("-p",), "mysqldump": ("-p",), "mariadb": ("-p",),
    "mariadb-dump": ("-p",), "mongo": ("-p", "--eval"), "mongosh": ("-p", "--eval"), "mongodump": ("-p",),
    "mongorestore": ("-p",), "lftp": ("-u", "--user"),                       # -u user,password
    **dict.fromkeys(("xfreerdp", "xfreerdp3", "wlfreerdp", "sdl-freerdp"), ("/p:", "/gp:")),
    "redis-cli": ("-a",), "curl": ("-u", "-U", "--user", "--proxy-user"), "login": ("-p",), "zip": ("-P",),
    "unzip": ("-P",), "7z": ("-p",), "7za": ("-p",), "smbclient": ("-U",), "ldapsearch": ("-w",),
    "useradd": ("-p",), "usermod": ("-p",), "mosquitto_pub": ("-P",), "mosquitto_sub": ("-P",),
    "ssh-keygen": ("-N", "-P"), "openssl": ("-k", "-K"), "ipmitool": ("-P",), "xdotool": (), "ydotool": ()}
# what follows these is a password or typed keys
_REST = ("wpa_passphrase", "htpasswd", "mkpasswd", "send-keys", "wtype")
_REST_AFTER = {("openssl", "passwd"), ("xdotool", "type"), ("ydotool", "type")}


def secret_name(name: str) -> bool:
    low = name.lower()
    if any(word in low for word in _ANYWHERE):
        return True
    return any(part in _PARTS or (part.endswith(("pass", "pwd", "key")) and part not in ("bypass", "compass", "monkey"))
               for part in re.split(r"[-_.]+", low))


def _opens(word: str) -> str:
    """The quote that `word` starts and does not end."""
    return word[0] if word[:1] in ("'", '"') and word.find(word[0], 1) < 0 else ""


def _login(word: str) -> str:
    """user:password@ in an address, with a scheme or without, and the webhooks whose path is the secret."""
    for mark in ("hooks.slack.com/services/", "/api/webhooks/"):
        found = word.find(mark)
        if found >= 0 and "://" in word:
            return word[:found + len(mark)] + HIDE
    if "@" not in word:
        return word
    pieces = word.split("://")
    if len(pieces) == 1:
        colon, at = word.find(":"), word.rfind("@")
        if not 0 <= colon < at or word.startswith("sha256:", at + 1):
            return word
        return word[:max(word.rfind(mark, 0, colon) for mark in "='\"/") + 1] + HIDE + word[at:]
    for n in range(1, len(pieces)):
        end = _AUTHORITY_END.search(pieces[n])
        authority = pieces[n][:end.start()] if end else pieces[n]
        _, colon, port = authority.rpartition(":")
        if "@" in authority:
            pieces[n] = HIDE + pieces[n][authority.rfind("@"):]
        elif colon and not port.isdigit() and "@" in pieces[n]:       # a password with a "/" in it
            pieces[n] = HIDE + pieces[n][pieces[n].rfind("@"):]
    return "://".join(pieces)


def _pair(part: str) -> tuple[str, str]:
    """name=secret and name: secret. Returns the part and what is still to hide: "header" or an open quote."""
    for match in _PAIR.finditer(part):
        name, at = match[1].lstrip("-"), match.start()
        # "name:" only where a header or a JSON key can stand, not in a path or before a port
        if not secret_name(name) or (match[2] == ":" and at and part[at - 1] not in "\"'{,([="):
            continue
        rest = part[match.end():]
        if rest.strip("'\"").lower() in _SCHEMES:       # `Authorization:Bearer x`
            return part, "header"
        if not rest:
            return part, "header" if match[2] == ":" else ""
        if name.lower().endswith(_PLACE) and rest.lstrip("\"'").startswith(_PATH_STARTS):
            continue
        return part[:match.end()] + HIDE, _opens(rest)
    return part, ""


def _announces(word: str) -> bool:
    """`--password x`, `password x`, `aws_secret_access_key x`, nmcli's `wifi-sec.psk x`."""
    if word.startswith("-"):
        name = word.lstrip("-")
        return bool(NAME.fullmatch(name)) and secret_name(name) and not name.startswith(("no-", "ask-"))
    if word.lower() in _BARE:
        return True
    key = word[max(word.rfind("/"), word.rfind(":")) + 1:]          # npm's `//registry/:_authToken x`
    if not NAME.fullmatch(key) or ("/" in word and ":" not in word):
        return False                                                # a path, which only says where
    if "." not in key:
        return "_" in key and secret_name(key)                      # a setting's or a variable's name
    return secret_name(key.rsplit(".", 1)[1])


def _piped(text: str) -> str:
    """What a shell line hands a program on its input: `echo <secret> | sudo -S`, `<<< <secret>`."""
    head, found, _ = text.partition("<<<")
    if found:
        text = f"{head}<<< {HIDE}"
    parts = text.split("|")
    for n in range(len(parts) - 1):
        reader = parts[n + 1]
        if any(mark in reader for mark in ("sudo", "passwd", "-stdin", "--with-token")) or "su" in reader.split():
            said = max(parts[n].rfind("echo "), parts[n].rfind("printf "))
            if said >= 0:
                parts[n] = f"{parts[n][:parts[n].index(' ', said)]} {HIDE} "
    return "|".join(parts)


class Reader:
    """Reads word after word and remembers what the ones before announced."""

    def __init__(self):
        self.next = ""          # "flag" or "header": the next word; "rest": all that follows; "done": swallow
        self.flag = ""
        self.quote = ""         # inside a quoted secret, up to the word that ends with it
        self.program = ""

    def word(self, word: str) -> str:
        """What to show for it; "" drops it."""
        if self.quote:
            if word.endswith(self.quote):
                self.quote = ""
            return ""
        if self.next in ("rest", "done"):
            shown, self.next = HIDE if self.next == "rest" else "", "done"
            return shown
        if self.next:
            if word in ("=", ":") or (self.next == "header" and word.strip("'\"").lower() in _SCHEMES):
                return word
            path = (self.next == "flag" and word.startswith(_PATH_STARTS)
                    and (self.flag.endswith(_PLACE) or self.flag == "-auth"))        # the X server's cookie file
            self.next = ""
            if not (path or _OPTION.match(word)):           # else: it was no value, read it as any word
                self.quote = _opens(word)
                return HIDE
        name = os.path.basename(word.strip("'\""))
        if name in _REST or (self.program, name) in _REST_AFTER:
            self.next = "rest"
            return word
        if name in _SHORT:
            self.program = name
        if word in _SHORT.get(self.program, ()):
            self.next, self.flag = "flag", word
            return word
        return self._attached(word) or self._plain(word)

    def _attached(self, word: str) -> str:
        """`-pSECRET`, `/p:SECRET`, `--eval=SECRET` of the program at hand; "" for any other word."""
        for flag in _SHORT.get(self.program, ()):
            if word.startswith(f"{flag}="):
                return f"{flag}={HIDE}"
            if (len(flag) == 2 or flag.endswith(":")) and len(word) > len(flag) and word.startswith(flag):
                return flag + HIDE
        return ""

    def _plain(self, word: str) -> str:
        shown = _login(word)
        if "://" in shown and "?" in shown:         # each part of an address's query on its own
            head, _, query = shown.partition("?")
            return f"{_pair(head)[0]}?{'&'.join(_pair(part)[0] for part in query.split('&'))}"
        shown, open_ = _pair(shown)
        if open_ == "header":
            if quote := _opens(word):               # 'Authorization: ...' as one quoted header
                self.quote = quote
                return f"{shown} {HIDE}"
            self.next, self.flag = "header", ""
        else:
            self.quote = open_
            if shown == word and _announces(word):
                self.next, self.flag = "flag", word.lower()
        return shown

    def text(self, text: str) -> str:
        out, space = [], ""
        for piece in _PIECES.findall(_piped(text)):
            if piece.isspace():
                space = piece
                continue
            if shown := self.word(piece):
                out.append(space + shown)
            space = ""
        return "".join(out) + space

    def element(self, element: str, previous: str) -> str:
        """One argument of an argv is one value, unless it is a script after -c or a whole process title."""
        element = element.replace("\0", " ")
        pair = _PAIR.match(element)
        if self.next or not any(c.isspace() for c in element):
            shown = self.word(element)
        elif attached := self._attached(element):       # one argument, so all of it is that flag's value
            shown = attached
        elif (pair and pair.end() < len(element) and secret_name(pair[1].lstrip("-"))
              and not (previous.startswith("-") and previous.endswith("c"))):
            shown = element[:pair.end()] + (" " if pair[2] == ":" else "") + HIDE
        else:
            shown = self.text(element)
        self.quote = ""
        return shown
