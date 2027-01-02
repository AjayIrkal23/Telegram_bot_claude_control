"""What announces a secret in a command line, as data for mask_words.py: names, programs with their flags, readers."""
import re

HIDE = "***"
ANYWHERE = ("password", "passwd", "passphrase", "passcode", "secret", "token", "credential", "authorization", "cookie",
            "apikey", "privatekey", "signature", "bearer", "sessid")
PARTS = {"pass", "pwd", "pw", "key", "keys", "psk", "pin", "otp", "totp", "auth", "oauth", "cred", "creds", "sig",
         "jwt", "sessionid", "passin", "passout"}
BARE = {"password", "passwd", "passphrase", "psk", "pass", "pwd", "secret", "token", "pin",       # `password x`
        "requirepass", "masterauth", "authtoken", "add-authtoken"}
PLACE = ("file", "path", "dir", "sock")         # such a name says where a secret lies, when a path follows it
PATH_STARTS = ("/", "./", "~")
SCHEMES = {"bearer", "basic", "token", "apikey", "digest", "negotiate", "ntlm", "bot", "key", "oauth", "jwt"}

# program: its flags whose value is a secret. "login": any program's login command
_LDAP = ("ldapsearch", "ldapmodify", "ldapadd", "ldapdelete", "ldapwhoami")
SHORT = {
    "sshpass": ("-p",), "mongo": ("-p", "--eval"), "mongosh": ("-p", "--eval"),
    "lftp": ("-u", "--user"),                                                       # -u user,password
    **dict.fromkeys(("xfreerdp", "xfreerdp3", "wlfreerdp", "sdl-freerdp", "sdl-freerdp3"),
                    ("/p:", "/gp:", "/gateway:")),
    "redis-cli": ("-a",), "valkey-cli": ("-a",), "curl": ("-u", "-U", "--user", "--proxy-user"), "login": ("-p",),
    "zip": ("-P",), "unzip": ("-P",), "7z": ("-p",), "7za": ("-p",), "unrar": ("-p", "-hp"), "rar": ("-p", "-hp"),
    "smbclient": ("-U",), "rpcclient": ("-U",), "rdesktop": ("-p",), "useradd": ("-p",), "usermod": ("-p",),
    "mosquitto_pub": ("-P",), "mosquitto_sub": ("-P",), "ssh-keygen": ("-N", "-P"), "openssl": ("-k", "-K"),
    "ipmitool": ("-P",), "sqlcmd": ("-P",), "twine": ("-p",), "hydra": ("-p",), "ldappasswd": ("-w", "-s", "-a"),
    **dict.fromkeys(_LDAP, ("-w",)),
    **dict.fromkeys(("snmpget", "snmpwalk", "snmpset", "snmpbulkwalk"), ("-A", "-X", "-c")),
    **dict.fromkeys(("xdotool", "ydotool", "tmux", "gh"), ())}
_FAMILY = re.compile(r"(?:mysql|mariadb|mongo)[a-z-]*")         # mysqldump, mariadb-admin, mongoexport: all take -p
# Several short flags in one word, the last one with the secret: `curl -sSu bob:x`. Before it only letters that take no
# value themselves, else `-XPUT` would be read as -U
_LDAP_FREE = re.compile(r"-[ACLMNQWZcnuvx]+w")
CLUSTERS = {
    "curl": re.compile(r"-[#0-9BGIJLMNORSZafgijklnpqsv]+[uU]"),
    "zip": re.compile(r"-[0-9ADFJLRSTVXcdefghjklmoqruvwyz]+P"),
    "unzip": re.compile(r"-[CDKLMTUVWXZabcfjlnopqstuvz]+P"), "ssh-keygen": re.compile(r"-[Bcelpqvy]+[NP]"),
    **dict.fromkeys(_LDAP, _LDAP_FREE)}
_SQL_CLUSTER = re.compile(r"-[ABCEGHLNWXbfinqrstvw]+p")

# what follows these is a password, typed keys or the clipboard
REST = ("wpa_passphrase", "htpasswd", "mkpasswd", "send-keys", "wtype", "set-buffer", "wl-copy")
REST_AFTER = {          # the same for a word that only means it in the command line of one of these programs
    "passwd": ("openssl",), "type": ("xdotool", "ydotool"), "auth": ("redis-cli", "valkey-cli"),
    "password": ("ipmitool",), "send": ("tmux",), "setb": ("tmux",), "secret": ("gh",)}
_READERS = ("sudo", "passwd", "stdin", "--with-token", "cryptsetup", "passphrase-fd", "kinit", "xclip", "xsel",
            "wl-copy")
_SAYS = re.compile(r"\b(?:echo|printf)(?=\s)")


def flags_of(program: str) -> tuple[str, ...] | None:
    """Its flags whose value is a secret; None when it is no program that this list knows."""
    if program in SHORT:
        return SHORT[program]
    return ("-p",) if program[:1] == "m" and _FAMILY.fullmatch(program) else None


def cluster_of(program: str) -> re.Pattern | None:
    return CLUSTERS.get(program) or (_SQL_CLUSTER if program.startswith(("mysql", "mariadb")) else None)


def reads_a_secret(command: str) -> bool:
    """Whether what a shell hands this command on its input can be a password, or text for the clipboard."""
    return any(word in command for word in _READERS) or "su" in command.split()


def handed_over(text: str) -> str:
    """What a shell line hands a program on its input: `echo <secret> | sudo -S`, `<<< <secret>`, `<<EOF`. A `|` or `;`
    in a quote looks like one outside, so all from the first echo on goes, up to the pipe into such a program."""
    done, waiting = [], []
    for part in text.split("|"):
        if waiting and reads_a_secret(part):
            said = "|".join(waiting)
            echo = _SAYS.search(said)
            done.append(f"{said[:echo.end()]} {HIDE} " if echo else said)
            waiting = []
        waiting.append(part)
    text = "|".join(done + waiting)
    head, found, _ = text.partition("<<<")
    if found:
        text = f"{head}<<< {HIDE}"
    at = 0
    for line in text.split("\n") if "<<" in text else ():
        here = line.find("<<")
        if here >= 0 and not line.startswith("<<<", here) and reads_a_secret(line):
            return f"{text[:at + here]}<< {HIDE}"
        at += len(line) + 1
    return text


def secret_name(name: str) -> bool:
    low = name.lower()
    if any(word in low for word in ANYWHERE):
        return True
    parts = (part.rstrip("0123456789") for part in re.split(r"[-_.]+", low))        # API_KEY2, wep-key0
    return any(part in PARTS or (part.endswith(("pass", "pwd", "key")) and part not in ("bypass", "compass", "monkey"))
               for part in parts)
