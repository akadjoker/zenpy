# timeit with text: names from globals=, from __main__, setup, blocks. The expected lines come from CPython 3.12.
LINES = []


def out(*values):
    LINES.extend(" ".join([str(v) for v in values]).split("\n"))


import timeit
from timeit import Timer, default_timer, repeat

calls = []


def work(x=1, y=2):
    calls.append((x, y))
    return x


def shown(value):
    out(isinstance(value, float) and value >= 0, len(calls), calls[-1:])


shown(timeit.timeit(work, number=3))
shown(timeit.timeit(lambda: work(5), setup=lambda: work(6), number=2))
shown(timeit.timeit("work()", globals=globals(), number=4))
shown(timeit.timeit("work(a, b)", globals={"work": work, "a": 7, "b": "é"}, number=2))
shown(timeit.timeit("work(n)", setup="from __main__ import work\nn = 9", number=2, globals=globals()))
shown(timeit.timeit("work(m, k)", setup="from __main__ import (work,\n    calls as c)\nm = len(c)\nk = 0", number=2))
shown(timeit.timeit("""
total = 0
for i in range(3):
    total += i
if total == 3:
    work(total)
""", globals=globals(), number=2))
shown(timeit.timeit(work, "calls.append(0)", number=1, globals=globals()))
shown(timeit.timeit("work(8)", work, number=1, globals=globals()))
times = repeat("work(1, 1)", repeat=3, number=2, globals=globals())
out(len(times), len(calls))
t = Timer("work(2)", timer=default_timer, globals=globals())
shown(t.timeit(2))
out(len(t.repeat(2, 3)), len(calls))
shown(timeit.timeit(number=10))
for wrong in ((5,), ("undefined_name_361", )):
    try:
        timeit.timeit(*wrong, number=1)
        out("no error")
    except (ValueError, NameError) as e:
        out(type(e).__name__)

EXPECTED = r"""
True 3 [(1, 2)]
True 6 [(5, 2)]
True 10 [(1, 2)]
True 12 [(7, 'é')]
True 14 [(9, 2)]
True 16 [(14, 0)]
True 18 [(3, 2)]
True 20 [(1, 2)]
True 22 [(8, 2)]
3 28
True 30 [(2, 2)]
2 36
True 36 [(2, 2)]
ValueError
NameError
"""
expected = EXPECTED[1:-1].split("\n")
for i in range(min(len(LINES), len(expected))):
    assert LINES[i] == expected[i], f"line {i}: {LINES[i]!r}, not {expected[i]!r}"
assert len(LINES) == len(expected), f"{len(LINES)} lines, not {len(expected)}"
print("OK")
