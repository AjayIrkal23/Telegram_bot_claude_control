"""Which letters the present keyboard layout of the PC can type. Mutter drops every other one without a word, so those
go through the clipboard. Read with libxkbcommon, which Mutter itself uses."""
import ctypes as c
import functools

import gi

gi.require_version("Gio", "2.0")
from gi.repository import Gio  # noqa: E402

SCHEMA = "org.gnome.desktop.input-sources"
LEVELS = 4                                      # plain, Shift, AltGr, both: what Mutter presses by itself
ASCII = {chr(code): code for code in range(0x20, 0x7F)}


class Names(c.Structure):
    _fields_ = [(name, c.c_char_p) for name in ("rules", "model", "layout", "variant", "options")]


def source() -> tuple[str, str]:
    """(kind, name) of the input source in use, as ("xkb", "us+intl")."""
    if not Gio.SettingsSchemaSource.get_default().lookup(SCHEMA, True):
        return "xkb", "us"
    settings = Gio.Settings.new(SCHEMA)
    known = settings.get_value("mru-sources").unpack() or settings.get_value("sources").unpack()
    return tuple(known[0]) if known else ("xkb", "us")


@functools.lru_cache(8)
def letters(kind: str, name: str) -> dict[str, int]:
    """letter -> keysym. Empty for an input method, which would make something else of what is typed."""
    if kind != "xkb":
        return {}
    layout, _, variant = name.partition("+")
    if layout == "us" and not variant:
        return dict(ASCII)
    try:
        found = _compiled(layout, variant)
    except (OSError, AttributeError):
        return {}
    return {letter: symbol for letter, symbol in found.items() if ord(letter) >= 0x20}


def _compiled(layout: str, variant: str) -> dict[str, int]:
    lib = c.CDLL("libxkbcommon.so.0")
    for name, result, args in (
            ("xkb_context_new", c.c_void_p, [c.c_int]), ("xkb_context_unref", None, [c.c_void_p]),
            ("xkb_keymap_new_from_names", c.c_void_p, [c.c_void_p, c.POINTER(Names), c.c_int]),
            ("xkb_keymap_unref", None, [c.c_void_p]), ("xkb_keysym_to_utf32", c.c_uint32, [c.c_uint32]),
            ("xkb_keymap_key_get_syms_by_level", c.c_int,
             [c.c_void_p, c.c_uint32, c.c_uint32, c.c_uint32, c.POINTER(c.POINTER(c.c_uint32))])):
        function = getattr(lib, name)
        function.restype, function.argtypes = result, args
    context = lib.xkb_context_new(0)
    names = Names(None, None, layout.encode(), variant.encode(), None)
    keymap = lib.xkb_keymap_new_from_names(context, c.byref(names), 0)
    found: dict[str, int] = {}
    if keymap:
        symbols = c.POINTER(c.c_uint32)()
        for level in range(LEVELS):
            for key in range(8, 256):
                if lib.xkb_keymap_key_get_syms_by_level(keymap, key, 0, level, c.byref(symbols)) == 1:
                    code = lib.xkb_keysym_to_utf32(symbols[0])
                    if code:
                        found.setdefault(chr(code), symbols[0])
        lib.xkb_keymap_unref(keymap)
    lib.xkb_context_unref(context)
    return found
