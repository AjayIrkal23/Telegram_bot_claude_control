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
_SETTINGS = {".json", ".yaml", ".yml", ".toml", ".ini", ".conf", ".cfg", ".properties"}
_LINE = re.compile(r"""^[ \t]*(?:-[ \t]+)?["']?([A-Za-z0-9_.-]{1,100})["']?[ \t]*[:=][ \t]*["']?([^\s"',]{6,})""", re.M)
_POINTS = ("$", "<", "/", ".", "~")     # a variable, a gap to fill in, a path


def _by_name(path: str) -> bool:
    name = os.path.basename(path).lower()
    if name == ".env" or (name.startswith(".env.") and name.rpartition(".")[2] not in _HARMLESS_ENV):
        return True
    code = os.path.splitext(name)[1] in _CODE
    if name in _NAMES or name.endswith(_ENDS) or (name.startswith("id_") and not name.endswith(".pub") and not code):
        return True
    folder = os.path.dirname(path) + "/"
    if _FOLDERS & set(folder.split("/")) or any(part in folder for part in _CONFIG_FOLDERS):
        return True
    return secret_name(name) and not code


def is_secret(path: str, text: str) -> bool:
    if any(map(_by_name, {path, os.path.realpath(path)})) or mask.holds_secret(text):      # a link may be called anything
        return True
    if os.path.splitext(path)[1].lower() not in _SETTINGS:
        return False
    return any(secret_name(name) and not value.startswith(_POINTS) for name, value in _LINE.findall(text))
