# html: escape and unescape. See docs/zenpy_small_modules.md.
import re

_NAMES = {"amp": "&", "lt": "<", "gt": ">", "quot": "\"", "apos": "'", "nbsp": "\u00a0", "copy": "\u00a9", "reg": "\u00ae",
          "euro": "\u20ac", "hellip": "\u2026", "mdash": "\u2014", "ndash": "\u2013", "laquo": "\u00ab", "raquo": "\u00bb"}


def escape(s, quote=True):
    s = s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    return s.replace("\"", "&quot;").replace("'", "&#x27;") if quote else s


def _one(m):
    name = m.group(1)
    if name[0] != "#":
        return _NAMES.get(name, m.group(0))
    return chr(int(name[2:], 16) if name[1] in "xX" else int(name[1:]))


def unescape(s):
    return re.sub(r"&(#[0-9]+|#[xX][0-9a-fA-F]+|[A-Za-z]+);", _one, s)
