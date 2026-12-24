# Zen `collections` Library Reference

Import with: `from collections import Counter, defaultdict, OrderedDict, namedtuple, ChainMap, deque`

Written in zen (`libzen/stdlib/collections.py`).

| Name | What it has |
|------|-------------|
| `Counter(iterable or dict, **counts)` | a missing key counts 0; `most_common`, `elements`, `update`, `subtract`, `total`, `copy`, `+`, `-`, `== != < <= > >=` |
| `defaultdict(factory, dict or pairs, **kw)` | a missing key read with `d[k]` is made by `factory()` |
| `OrderedDict(dict or pairs, **kw)` | `move_to_end`, `popitem(last=True)`, order-sensitive `==` |
| `namedtuple(typename, field_names, rename=False, defaults=None)` | `p.x`, `p[0]`, `a, b = p`, `_fields`, `_field_defaults`, `_make`, `_replace`, `_asdict` |
| `deque(iterable=(), maxlen=None)` | a list with two ends: [its own page](zenpy_deque.md) |
| `ChainMap(*maps)` | `maps`, `new_child`, `get`, `keys`, `values`, `items`, `pop`, `clear`, `copy` |

The four dict-like classes have `d[k]`, `d[k] = v`, `k in d`, `len(d)`, `for k in d`, `get`, `keys`, `values`,
`items`, `pop`, `setdefault`, `clear`, `==`, and print as in Python.

## Read this: they are not dicts

A zen class cannot extend `dict`. So, for these objects:

- `isinstance(d, dict)` is `False` and `json.dumps(d)` is a `TypeError`. Pass `dict(d.items())`.
- **Never write `dict(d)`**: zen reads the keys as if they were pairs. Most keys give a `ValueError`, but keys of two
  characters (`"ab"`) give a wrong dict in silence. Write `dict(d.items())`.
- `m.update(d)` and `f(**d)` are a `TypeError`: use `d.items()`.
- `del d[k]` is a `RuntimeError` (zen does not call `__delitem__`): use `d.pop(k)`.
- `keys()`, `values()`, `items()` are lists made at the call, as for a zen dict, not live views.

## Other differences

- **`c += d` and `c -= d` on a `Counter` make a new object** (the zen rule for `+=` on a class): another name for the
  same counter, or the caller of a function that did it, does not see the change. Use `update` or `subtract`, which
  change the object (note that `subtract` keeps counts of zero and below, while `-=` drops them).
- `|`, `&`, `+c` and `-c` are a `TypeError` (zen classes have no `__or__` or `__and__`).
- `OrderedDict.popitem()` of the last item and `move_to_end(k, last=False)` go through the whole dict. `popitem(False)`
  does not.
- Tuples are lists: `most_common` and `popitem` give lists, `_fields` is a list.

### namedtuple

- It is a class, not a tuple: `isinstance(p, tuple)` is `False`, `json.dumps(p)` is a `TypeError`, a slice `p[1:]`
  does not work (`list(p)[1:]`), and `"%s" % p` prints `p` where Python raises.
- **As a dict key or set member it matches another namedtuple with the same values, not a tuple written in the code**:
  after `seen = {Point(1, 2): "a"}`, `seen[(1, 2)]` is `None` (and `KeyError` in strict mode), and the other way
  round. Keep one kind of key in a dict. `p == (1, 2)` is `True`.
- A field can be assigned (`p.x = 5` is not an error). Do not do it.
- `type(p).__name__` is `"NamedTuple"`, not the name given; the printed form has the right name.
- No `count` and `index` methods, so fields may have those names. `module=` is ignored.

Not implemented: `UserDict`, `UserList`, `UserString`, `Counter.fromkeys`,
`ChainMap.parents` and `popitem`, `__missing__` in subclasses.
