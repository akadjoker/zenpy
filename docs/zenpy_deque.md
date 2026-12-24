# Zen `deque` Library Reference

Import with: `from collections import deque`

A list with two ends, as Python's `collections.deque`. Adding and taking at either end, and reading by index, cost the
same whatever the length. (`list.pop(0)` moves every item; `d.popleft()` moves none.)

The class lives in the native module `_collections`. Programs import it from `collections`.

| Call | Description |
|------|-------------|
| `deque(iterable=(), maxlen=None)` | a new deque; with `maxlen`, a full deque drops an item at the other end when one is added |
| `append(x)`, `appendleft(x)` | add at the right, at the left |
| `pop()`, `popleft()` | take from the right, from the left; `IndexError` when empty |
| `extend(it)`, `extendleft(it)` | add every item; `extendleft` leaves them in reverse order |
| `rotate(n=1)` | turn `n` steps to the right (to the left when `n` is negative) |
| `insert(i, x)` | insert before index `i`; `IndexError` when the deque is at its `maxlen` |
| `remove(x)` | remove the first item equal to `x`; `ValueError` when there is none |
| `index(x[, start[, stop]])` | position of the first item equal to `x`; `ValueError` when there is none |
| `count(x)`, `reverse()`, `clear()`, `copy()` | as in Python |
| `maxlen` | the limit, or `None`; read only |

Also: `d[i]`, `d[i] = x` (negative indexes too), `len(d)`, `x in d`, `for x in d`, `reversed(d)`, `d + e`, `d * n`,
`d += it`, `==`, `<` and the other comparisons, `bool(d)`, `repr(d)`, `copy.copy(d)`, `copy.deepcopy(d)`, and classes made
from `deque`.

- Adding or removing items while a `for` runs over the deque is a `RuntimeError` at the next step. Changing an item
  with `d[i] = x` is allowed.
- Items in the middle are as fast to read as items at the ends. (In CPython the middle is slower.) `insert` and
  `remove` move the shorter side.
- The memory shrinks again when the deque empties.

```python
from collections import deque

undo = deque(maxlen=100)      # keeps the last 100 states
undo.append(state)

todo = deque([start])         # breadth first
while todo:
    node = todo.popleft()
    todo.extend(node.children)
```

Differences from Python:

- `del d[i]` is a `TypeError`: the language does not call `__delitem__` on objects. Write `d.rotate(-i); d.popleft();
  d.rotate(i)`.
- `d += it` and `d *= n` make a new deque and give it to the name, as they do for every class in zen. Another name for
  the old deque does not see the change. Use `extend` to change a deque in place.
- A slice (`d[1:3]`) is a `TypeError`, as in Python, with another message.

Not there: `__class_getitem__` (`deque[int]`), weak references.
