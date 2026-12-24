# Zen `functools` Library Reference

Import with: `import functools`

Written in zen (`libzen/stdlib/functools.py`).

| Function | Description |
|----------|-------------|
| `reduce(function, iterable[, initial])` | fold from the left; `TypeError` for empty input with no initial value |
| `partial(func, *args, **kw)` | a function with some arguments already given |
| `cmp_to_key(mycmp)` | a sort key from an old style comparison |
| `lru_cache(maxsize=128, typed=False)` | decorator, with or without arguments; keeps the last `maxsize` results |
| `cache(func)` | `lru_cache(maxsize=None)` |

Arguments of a cached function are compared as dict keys. A dict or a set as argument is a `TypeError`. A list is
accepted, because zen's tuples are lists with a mark: do not change a list after passing it.

Differences:

- `partial` returns a plain function: no `.func`, `.args`, `.keywords`.
- A cached function has no `cache_info()`, `cache_clear()`, `cache_parameters()` or `__wrapped__`: zen functions
  cannot hold attributes.
- For a function the compiler can see, it turns keyword arguments into positions before the decorator gets them, so
  `f(1, 2)` and `f(1, b=2)` share a cache entry (Python keeps two). The results are the same.

Not implemented: `wraps`, `update_wrapper` (a zen function's `__name__` cannot be set), `total_ordering` (classes are
closed), `cached_property`, `partialmethod`, `singledispatch`, `singledispatchmethod`.
