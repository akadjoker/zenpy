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
| `wraps(wrapped)`, `update_wrapper(wrapper, wrapped)` | copies `__name__`, `__qualname__`, `__doc__` and the attributes, sets `__wrapped__` |
| `cached_property(func)` | a property that runs once for each object |
| `total_ordering` | class decorator: the missing comparisons, from `__eq__` and one of `<`, `<=`, `>`, `>=` |
| `singledispatch(func)` | picks the function by the type of the first argument; `register`, `dispatch` |

A cached function has `cache_info()`, `cache_clear()`, `cache_parameters()` and `__wrapped__`.

Arguments of a cached function are compared as dict keys. A dict or a set as argument is a `TypeError`. A list is
accepted, because zen's tuples are lists with a mark: do not change a list after passing it.

Differences:

- `partial` returns a plain function with `.func`, `.args` and `.keywords`; it prints as a function.
- `total_ordering` is written out by the compiler: only as `@total_ordering` or `@functools.total_ordering` above a class.
- `cached_property` keeps its value in the attribute `_cached_<name>`; `del obj.name` does not forget it.
- `singledispatch` takes the type from `register(cls)` or, for a bare `@f.register`, from the annotation of the first
  parameter, which has to be a name (or a union of names), not a string.
- For a function the compiler can see, it turns keyword arguments into positions before the decorator gets them, so
  `f(1, 2)` and `f(1, b=2)` share a cache entry (Python keeps two). The results are the same.

Not implemented: `partialmethod`, `singledispatchmethod`.
