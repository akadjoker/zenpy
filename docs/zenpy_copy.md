# Zen `copy` Library Reference

Import with: `import copy`

| Name | Description |
|------|-------------|
| `copy(x)` | a new list, dict, set or object with the same items |
| `deepcopy(x, memo=None)` | a copy of the whole structure; cycles are kept, and one object under two names stays one object |
| `Error`, `error` | the module's exception class |

What is copied, in both functions:

| Value | Result |
|-------|--------|
| numbers, strings, `None`, `bool`, `range`, functions, classes | the value itself |
| list (and tuple), dict, set | a new one; `deepcopy` copies the items, and the keys of a dict |
| `Uint8Array` and the other typed arrays | a new array with the same data |
| an object of a class | a new object of the same class with the same fields. **`__init__` is not called** |
| a bound method, with `deepcopy` | the method of the copied object |
| `deque` | a new deque with the same `maxlen` |
| generators, modules, files and other objects with native data | `TypeError: cannot pickle 'generator' object` |

The fields of the class itself (`class A: shared = []`) stay shared until the object gets its own, as in Python.

A class can say how its objects are copied. The methods are looked up as in Python, in this order:

- `__copy__(self)` for `copy`, `__deepcopy__(self, memo)` for `deepcopy`. Pass `memo` on to every inner `deepcopy`.
- `__reduce_ex__(self, 4)` or `__reduce__(self)`: a string (the object itself is the copy) or
  `(callable, args[, state[, list items[, dict items]]])`.
- `__getstate__(self)`: what to copy in place of the fields. `__setstate__(self, state)`: how the new object takes it.

```python
import copy

class Task:
    def __init__(self, name, tags, icon):
        self.name = name
        self.tags = tags
        self.icon = icon

    def __deepcopy__(self, memo):
        new = copy.copy(self)
        new.tags = copy.deepcopy(self.tags, memo)
        return new                    # the icon stays shared
```

Differences from Python:

- Tuples are lists, so a deep copy of a tuple of numbers is a new list (Python returns the same tuple).
- Very deep structures are copied. Python stops with `RecursionError` at about 300 levels. Only hooks that call
  `deepcopy` again count as recursion.
- An object that is in a set which is one of its own fields: the copy has one set. Python copies such a set twice.
- `memo` is a dict from the address of an object to its copy, as in Python, but there is no `id()` to read it with. So a
  `__deepcopy__` hook cannot register its unfinished copy, and a cycle through such an object does not end
  (`RecursionError`).
- The copy of an exception has no `__traceback__`.

Not there: `replace` (3.13), the `copyreg` table.
