"""Whether a file holds a secret (contracts 23.1): of such a file the page keeps no draft on the phone."""
import os
import re

from ...common import mask
from ...common.mask_words import secret_name

_NAMES = {".netrc", ".pgpass", ".npmrc", ".pypirc", ".git-credentials", ".htpasswd"}
_HARMLESS_ENV = {"example", "sample", "template", "dist"}
_ENDS = (".pem", ".key", ".p12", ".pfx", ".jks", ".keystore", ".kdbx", ".ovpn")
_FOLDERS = {".ssh", ".gnupg", ".aws", ".kube", ".docker"}
_CONFIG_FOLDERS = ("/.config/gh/", "/.config/gcloud/")
# A program, a style, a page or a document may be called token.ts without holding one.
_CODE = {".ts", ".tsx", ".mts", ".cts", ".js", ".jsx", ".mjs", ".cjs", ".py", ".pyi", ".go", ".rs", ".java", ".kt", ".c", ".h",
         ".cc", ".cpp", ".hpp", ".cs", ".rb", ".php", ".swift", ".sh", ".bash", ".zsh", ".fish", ".ps1", ".lua", ".pl", ".sql",
         ".pine", ".vue", ".svelte", ".css", ".scss", ".sass", ".less", ".html", ".htm", ".xml", ".svg", ".md", ".mdx", ".rst",
         ".adoc", ".tex"}
_SETTINGS = {"json", "jsonc", "json5", "yaml", "yml", "toml", "ini", "conf", "cfg", "properties"}
_ENV = re.compile(r"(?:^|\.)env(?=$|[._~ -])")
# "name: value" at the start of a line, or after "{" or ",": JSON and YAML may write everything into one line. The value is only
# looked at, 60 signs of it: after a "," in it the next name may stand.
_LINE = re.compile(r"""(^\ufeff?|[{,])[ \t]*(?:-[ \t]+)?["']?([A-Za-z0-9_.-]{1,100})["']?[ \t]*[:=][ \t]*"""
                   r"""(?="((?:[^"\\\n]|\\.){1,60})|'([^'\n]{1,60})|([^\s"'][^\n]{0,60}))""", re.M)
_BLOCK = re.compile(r"[|>][0-9+-]{0,2}\s*$")            # YAML: the value stands in the lines below
_COMMENT = re.compile(r"(?:^|\s)#(?=\s|$)")
_LOGIN = re.compile(r"""://[^\s/@:"']{0,100}:(?![$<{])[^\s/@"']{6,100}@""")       # postgres://app:password@db
_POINTS = ("$", "<", "/", ".", "~")     # a variable, a gap to fill in, a path
# `"cookie": "^0.7.2"` names a package and no value. The dot stays needed, so a password of digits is still one.
_VERSION = re.compile(r"(?:\^|~|>=|<=|>|<|=|v)?\d+(?:\.(?:\d+|x|\*)){1,2}(?:-[0-9A-Za-z.]+)?")


def _is_env(name: str, code: bool) -> bool:
    """.env, .env.local, .envrc, one that carries a project's name (server.env), and a copy of each (server.env.bak, .env~).
    Not those that are there to copy from."""
    if not _ENV.search(name) or (code and not name.startswith(".env.")):
        return name == ".envrc"
    return name.removesuffix(".env").rpartition(".")[2] not in _HARMLESS_ENV


def _is_settings(path: str) -> bool:
    """By its ending, also in front of another one: app.yaml.bak."""
    name = os.path.basename(path).lower()
    return os.path.splitext(name)[1] not in _CODE and not _SETTINGS.isdisjoint(name.rstrip("~").split(".")[1:])


def _tells(begin: str, double: str, single: str, bare: str) -> bool:
    """Whether what stands behind a secret's name is a value: six characters or more, none of _POINTS in front, and
    not only a version number."""
    value = double or single
    if not value:
        if _BLOCK.match(bare):
            return True
        if bare[0] == "{":
            return False                # the names in there are looked at by themselves
        if bare[0] == "[":
            value = re.split(r"""[\s"',]""", bare, maxsplit=1)[0]
        else:                           # in one line with others it ends at the next one
            ends = re.compile(r"[,}\]]") if begin in ("{", ",") else _COMMENT
            value = ends.split(bare, maxsplit=1)[0].strip("\"' \t\r,")
    return len(value) >= 6 and not value.startswith(_POINTS) and not _VERSION.fullmatch(value)


def _by_name(path: str) -> bool:
    name = os.path.basename(path).lower()
    code = os.path.splitext(name)[1] in _CODE
    if _is_env(name, code):
        return True
    if name in _NAMES or name.endswith(_ENDS) or (name.startswith("id_") and not name.endswith(".pub") and not code):
        return True
    folder = os.path.dirname(path) + "/"
    if _FOLDERS & set(folder.split("/")) or any(part in folder for part in _CONFIG_FOLDERS):
        return True
    return secret_name(name) and not code


def is_secret(path: str, text: str) -> bool:
    paths = {path, os.path.realpath(path)}                  # a link may be called anything
    if any(map(_by_name, paths)) or mask.holds_secret(text):
        return True
    if not any(map(_is_settings, paths)):
        return False
    return _LOGIN.search(text) is not None or any(secret_name(found[2]) and _tells(found[1], *found.group(3, 4, 5))
                                                  for found in _LINE.finditer(text))
