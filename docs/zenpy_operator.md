# Zen `operator` Library Reference

Import with: `import operator`

Written in zen (`libzen/stdlib/operator.py`).

| Group | Functions |
|-------|-----------|
| comparisons | `lt le eq ne ge gt` |
| logic | `not_ truth is_ is_not` |
| numbers and bits | `add sub mul truediv floordiv mod pow neg pos abs index and_ or_ xor inv invert lshift rshift` |
| sequences | `concat contains countOf indexOf getitem setitem delitem` |
| in place | `iadd isub imul itruediv ifloordiv imod iconcat` (use the returned value) |
| getters | `itemgetter(*keys)`, `attrgetter(*names)` (dotted names work), `methodcaller(name, *args, **kw)` |

`getitem` and `itemgetter` raise `KeyError` for a missing dict key, although `d[k]` in zen reads `None`.

Differences:

- Several keys or names give a list, where Python gives a tuple.
- `methodcaller` works on instances and modules. It raises `AttributeError` for a method of a builtin type
  (`methodcaller("upper")("a")`): zen cannot read those as values. Write `lambda s: s.upper()`.
- The operators behave as zen's do: `add("a", 1)` is `"a1"` outside strict mode.

Not implemented: `matmul`, `imatmul`, `ipow`, `iand`, `ior`, `ixor`, `ilshift`, `irshift`, `length_hint`, `call`, and
the dunder aliases (`__add__`...).
