"""What Telegram refuses of a message, for the fake chat of the tests: broken HTML, a text that is empty or too long, a button without a word,
with too much data or an address that is none. A page that only a test finds good would be an error, or no page at all, on his phone."""
from __future__ import annotations

import re
from html.parser import HTMLParser

from telegram.error import BadRequest

TAGS = {"b", "i", "u", "s", "a", "code", "pre", "blockquote", "tg-time", "tg-spoiler"}
ENTITY = re.compile(r"&(?!(?:lt|gt|amp|quot|#\d+|#x[0-9a-fA-F]+);)")
KINDS = ("url", "callback_data", "web_app", "copy_text")


class _Reader(HTMLParser):
    def __init__(self):
        super().__init__()
        self.open, self.plain = [], ""

    def handle_starttag(self, tag, attrs):
        if tag not in TAGS:
            raise BadRequest(f"Can't parse entities: unsupported start tag {tag!r}")
        self.open.append(tag)

    def handle_endtag(self, tag):
        if not self.open or self.open.pop() != tag:
            raise BadRequest(f"Can't parse entities: unexpected end tag {tag!r}")

    def handle_data(self, data):
        self.plain += data


def dicts(markup) -> list[dict]:
    return [b.to_dict() for row in markup.inline_keyboard for b in row] if markup else []


def data(markup) -> list:
    return [button.get("callback_data") for button in dicts(markup)]


def check(text: str, markup, is_html: bool) -> None:
    """Raises what Telegram answers. UnicodeEncodeError: half a character, which does not even get there."""
    text.encode()
    plain = _plain(text) if is_html else text
    if not plain.strip():
        raise BadRequest("Message text is empty")
    if len(plain.encode("utf-16-le")) // 2 > 4096:
        raise BadRequest("Message is too long")
    for button in dicts(markup):
        _button(button)


def _plain(text: str) -> str:
    if ENTITY.search(text):
        raise BadRequest(f"Can't parse entities: a bare & in {text!r}")
    reader = _Reader()
    reader.feed(text)
    reader.close()
    if reader.open:
        raise BadRequest(f"Can't parse entities: {reader.open[-1]!r} is not closed")
    return reader.plain


def _button(button: dict) -> None:
    button["text"].encode()
    if not button["text"].strip():
        raise BadRequest("Text buttons are unallowed in the inline keyboard")
    if len([kind for kind in KINDS if kind in button]) != 1:
        raise BadRequest(f"Button_type_invalid: {button}")
    if "callback_data" in button and not 1 <= len(button["callback_data"].encode()) <= 64:
        raise BadRequest(f"Button_data_invalid: {button}")
    if "web_app" in button and not re.fullmatch(r"https://[a-z0-9.-]+/[!-~]*", button["web_app"]["url"]):
        raise BadRequest(f"Button_url_invalid: {button}")
    if "url" in button and not re.fullmatch(r"https?://[^/\s]+[!-~]*", button["url"]):
        raise BadRequest(f"Button_url_invalid: {button}")
