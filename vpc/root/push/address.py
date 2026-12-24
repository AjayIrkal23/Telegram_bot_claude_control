"""Which addresses vpc-root may post a notification to (contracts 19.4): the push services of Chrome, Firefox, Safari
and Edge. Checked when a browser hands one in and again before every request, so that nobody makes root call another."""
import re
from urllib.parse import unquote, urlsplit

LONGEST = 2048
_REST = r"[!\"$-\[\]-~]+"               # printable ASCII without # and \
_KNOWN = re.compile(r"https://(?:fcm\.googleapis\.com/(?:fcm/send|wp)/"
                    r"|updates\.push\.services\.mozilla\.com/wpush/"
                    r"|(?:[a-z0-9-]+\.)+(?:push\.apple|notify\.windows)\.com/)" + _REST)


def known(endpoint: object, push_api: str = "") -> bool:
    """push_api: the base of a fake service, which only a vpc-root in test mode has (config.py)."""
    if not isinstance(endpoint, str) or len(endpoint) > LONGEST:
        return False
    if not _KNOWN.fullmatch(endpoint) and not (
            push_api and re.fullmatch(re.escape(push_api.rstrip("/")) + "/" + _REST, endpoint)):
        return False
    return not {".", ".."} & set(unquote(urlsplit(endpoint).path).split("/"))      # it stays below that folder


def origin(endpoint: str) -> str:
    at = urlsplit(endpoint)
    return f"{at.scheme}://{at.netloc}"
