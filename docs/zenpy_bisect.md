# Zen `bisect` Library Reference

Import with: `import bisect`

Written in zen (`libzen/stdlib/bisect.py`).

| Function | Description |
|----------|-------------|
| `bisect_left(a, x, lo=0, hi=None, key=None)` | first position where `x` can go in the sorted `a` |
| `bisect_right(...)`, `bisect(...)` | the position after the items equal to `x` |
| `insort_left(...)` | insert at the left position |
| `insort_right(...)`, `insort(...)` | insert at the right position |

`key` is applied to the items of `a`, and also to `x` by the `insort` functions (not by the `bisect` ones), as in
Python. Items are compared with `<` only. `lo < 0` is a `ValueError`.

Differences: `key` may also be passed by position (Python: by name only).

Not implemented: nothing else is in Python's module.
