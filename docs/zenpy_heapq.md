# Zen `heapq` Library Reference

Import with: `import heapq`

A priority queue kept in a plain list, as Python's `heapq`: the smallest item is always `heap[0]`.

| Function | Description |
|----------|-------------|
| `heappush(heap, item)` | add `item`, keeping the heap order |
| `heappop(heap)` | remove and return the smallest item; `IndexError` when the heap is empty |
| `heapify(x)` | turn the list `x` into a heap, in place |
| `heapreplace(heap, item)` | pop the smallest, then push `item` (one sift); `IndexError` when empty |
| `heappushpop(heap, item)` | push `item`, then pop the smallest (one sift) |
| `nlargest(n, iterable, key=None)` | list of the `n` largest items, largest first |
| `nsmallest(n, iterable, key=None)` | list of the `n` smallest items, smallest first |

The sift order is CPython's (`_siftdown` / `_siftup` of `Lib/heapq.py`), so the list holds its items in the same
places as in CPython. Items compare with `<` as the operators do: numbers, strings, tuples (lists) item by item, and
instances through `__lt__`. A pair `(priority, counter, item)` keeps equal priorities in insertion order without
comparing the items. A `__lt__` that changes the size of the heap is a `RuntimeError`. The first argument must be a
list (`TypeError` otherwise).

Not there: `merge`, and the `key` / `reverse` arguments of
Python 3.13 (push `-priority` for a max-heap).

```python
import heapq

open_set = []
heapq.heappush(open_set, (5, 0, "far"))
heapq.heappush(open_set, (1, 1, "near"))
cost, _, node = heapq.heappop(open_set)   # 1, "near"
```
