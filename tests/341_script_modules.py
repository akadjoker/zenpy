# J60: the modules written in zenpy are inside the binary (libzen/stdlib): import works with no file on disk.
import bisect
import csv
import datetime
import functools
import itertools
import logging
import operator
import statistics
import string
import textwrap
from collections import Counter, OrderedDict, defaultdict

xs = [1, 3, 5]
bisect.insort(xs, 4)
assert xs == [1, 3, 4, 5] and bisect.bisect_left(xs, 3) == 1
assert list(csv.reader(['a,"b,c",d'])) == [["a", "b,c", "d"]]
assert (datetime.date(2024, 2, 28) + datetime.timedelta(days=2)).isoformat() == "2024-03-01"
assert functools.reduce(operator.add, [1, 2, 3], 10) == 16
assert list(itertools.islice(itertools.count(5, 2), 3)) == [5, 7, 9]
assert logging.getLevelName(logging.WARNING) == "WARNING"
assert statistics.median([5, 1, 3]) == 3
assert string.ascii_lowercase[:3] == "abc" and string.capwords("ab cd") == "Ab Cd"
assert textwrap.fill("one two three", 7) == "one two\nthree"
assert Counter("abca").most_common(1)[0][0] == "a"
groups = defaultdict(list)
groups["k"].append(1)
assert groups["k"] == [1]
assert list(OrderedDict([("b", 1), ("a", 2)]).keys()) == ["b", "a"]


@functools.lru_cache(maxsize=None)
def fib(n):
    return n if n < 2 else fib(n - 1) + fib(n - 2)


assert fib(60) == 1548008755920
try:
    import no_such_module_341
    assert False
except ModuleNotFoundError as e:
    assert str(e) == "No module named 'no_such_module_341'"
print("ok")
