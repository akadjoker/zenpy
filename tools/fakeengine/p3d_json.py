# The engine's `json` names over the interpreter's own loads/dumps.
import json as _json

loads = _json.loads
dumps = _json.dumps
parse = _json.loads
stringify = _json.dumps

# zenpy writes non-ASCII text as it is (docs/zenpy_json.md): give CPython the same
def _utf8_dumps(value, indent=None):
    return _json.dumps(value, indent=indent, ensure_ascii=False)

try:
    _utf8_dumps(0)
    dumps = _utf8_dumps
    stringify = _utf8_dumps
except TypeError:
    pass
