# Zen `copy` Library Reference

Import with: `import copy`

Written in zen (`libzen/stdlib/copy.py`).

| Name | Description |
|------|-------------|
| `copy(x)` | shallow copy of a list, dict or set; other plain values are returned as they are |
| `deepcopy(x, memo=None)` | recursive copy; keeps cycles, and one object under two names stays one object |
| `Error`, `error` | the module's exception class |

A class says how to copy its objects with `__copy__(self)` and `__deepcopy__(self, memo)`, as in Python:

```python
class Task:
    def __init__(self, name, tags):
        self.name = name
        self.tags = tags

    def __deepcopy__(self, memo):
        return Task(self.name, copy.deepcopy(self.tags, memo))
```

**An object of a class that has an `__init__`, and no hook, cannot be copied** (`TypeError`): Python builds the copy
without calling `__init__`, and zen has no way to do that. Objects of a class without `__init__` are copied field by
field.

Other differences:

- Tuples are lists, so a deep copy of a tuple of numbers is a new list (Python returns the same tuple).
- An object with fields and no `__init__` is built by calling its class. An object with no field at all is a `TypeError`.
- While `deepcopy` runs, the source lists carry a private mark at their end. It is removed before the call returns,
  also on an error, and while a `__deepcopy__` hook runs. Each hook call takes the marks off and puts them back, so
  thousands of hooked objects next to thousands of lists is slow (the cost is their product).
- A cycle that goes through an object with a hook does not end (`RecursionError`): zen has no `id()` to register the
  unfinished copy in `memo`.
- `memo` is private to the module: pass it on, do not read it.
- Very deep structures stop with `RecursionError`, as in Python (the depth is not the same).

Not implemented: `replace` (3.13), `__reduce__`, copying typed arrays (`Uint8Array`...), files, generators (the last
three are a `TypeError`).
