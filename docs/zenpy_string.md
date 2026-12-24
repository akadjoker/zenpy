# Zen `string` Library Reference

Import with: `import string`

Written in zen (`libzen/stdlib/string.py`).

| Name | Description |
|------|-------------|
| `ascii_lowercase`, `ascii_uppercase`, `ascii_letters`, `digits`, `hexdigits`, `octdigits`, `punctuation`, `whitespace`, `printable` | the same strings as in Python |
| `capwords(s, sep=None)` | capitalize each word and join them again |
| `Template(text)` | `$name`, `${name}` and `$$`; `substitute`, `safe_substitute`, `is_valid`, `get_identifiers` |

`substitute` raises `KeyError` for a missing name and `ValueError` (with line and column) for a bad `$`.

Differences: `capwords` uses zen's `capitalize`, which changes ASCII letters only. `Template` cannot be customised by
a subclass (`delimiter`, `idpattern`, `braceidpattern`, `flags`, `pattern`).

Not implemented: `Formatter`, those class attributes of `Template`.
