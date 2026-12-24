# Zen `base64` Library Reference

Import with: `import base64`

Bytes as plain text, for URLs, JSON and mail, as Python's `base64`.

The data to encode is a `str` (which holds any byte in zen) or a `Uint8Array`. **Every result is a `str`**, both the
encoded text and the decoded bytes. Python returns `bytes`; zen has no such type.

| Function | Description |
|----------|-------------|
| `b64encode(s, altchars=None)` | base 64, with `=` at the end; `altchars` is two characters to use in place of `+/` |
| `b64decode(s, altchars=None, validate=False)` | decode; characters outside the alphabet are skipped, or refused with `validate=True` |
| `urlsafe_b64encode(s)`, `urlsafe_b64decode(s)` | base 64 with `-_` in place of `+/` |
| `b32encode(s)`, `b32decode(s, casefold=False, map01=None)` | base 32; `map01` is the letter (`I` or `L`) that a `1` stands for, and `0` is then `O` |
| `b16encode(s)`, `b16decode(s, casefold=False)` | upper case hexadecimal; `casefold=True` takes lower case too |

```python
import base64

base64.b64encode("zen\x00\xff")      # "emVuAP8="
base64.b64decode("emVuAP8=")         # "zen\x00\xff"
```

Text that cannot be decoded is a `ValueError` with Python's message, such as `Incorrect padding`. (Python raises
`binascii.Error`, a subclass of `ValueError`, so `except ValueError` works in both.)

A string with a byte above 127 given to a decode function is a `ValueError`, as a Python `str` is. A `Uint8Array` with
such bytes follows Python's rule for `bytes`.

Not there: `standard_b64encode`, `b32hexencode`, `a85encode`, `b85encode`, `encodebytes` and their decode functions, and
the file functions `encode` and `decode`.
