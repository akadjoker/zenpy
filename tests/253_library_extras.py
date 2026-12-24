# J62: os.walk, heapq.merge, time.strptime, the OSError classes, imports between brackets, typing.
from __future__ import annotations

import heapq
import os
import time
from collections.abc import Callable, Iterator
from math import (
    floor,
    sqrt as root,
)
from typing import Any, Dict, List, Optional, TypeVar

T = TypeVar("T")
Table = Dict[str, List[int]]
Handler = Callable[[int], Optional[str]]
assert floor(root(17)) == 4


def items(xs: List[T], fn: Handler = None) -> Iterator[Any]:
    yield from xs


assert list(items([1, 2])) == [1, 2]
assert list(heapq.merge([1, 4, 7], [2, 5], (3, 9))) == [1, 2, 3, 4, 5, 7, 9]
assert list(heapq.merge(["ccc", "a"], ["bb"], key=len, reverse=True)) == ["ccc", "bb", "a"]

t = time.strptime("2024-02-29 13:05:09", "%Y-%m-%d %H:%M:%S")
assert [t.tm_year, t.tm_mon, t.tm_mday, t.tm_hour, t.tm_min, t.tm_sec, t.tm_wday, t.tm_yday, t.tm_isdst] == [
    2024, 2, 29, 13, 5, 9, 3, 60, -1]
u = time.strptime("Sun Jun  2 1993 11:04 PM", "%a %b %d %Y %I:%M %p")
assert [u.tm_mon, u.tm_mday, u.tm_hour, u.tm_wday] == [6, 2, 23, 6]
assert time.strptime("060 24", "%j %y").tm_mon == 2 and time.strftime("%d/%m", t) == "29/02"
tries = (("2024", "%Y-%m", "time data '2024' does not match format '%Y-%m'"),
         ("2024x", "%Y", "unconverted data remains: x"),
         ("2023-02-30", "%Y-%m-%d", "day is out of range for month"))
for text, form, error in tries:
    try:
        time.strptime(text, form)
        assert False
    except ValueError as e:
        assert str(e) == error, str(e)

base = "tmp" if os.path.isdir("tmp") else "."
top = base + "/zen_253_" + str(int(time.time() * 1000000))
os.makedirs(top + "/a/deep")
os.makedirs(top + "/skip/more")
for name in ("/x.txt", "/a/y.txt", "/skip/z.txt"):
    with open(top + name, "w") as f:
        f.write("1")
found = []
for folder, folders, files in os.walk(top):
    folders[:] = sorted(d for d in folders if d != "skip")
    found.append([folder[len(top):], list(folders), sorted(files)])
assert found == [["", ["a"], ["x.txt"]], ["/a", ["deep"], ["y.txt"]], ["/a/deep", [], []]]
up = [folder[len(top):] for folder, _, _ in os.walk(top, topdown=False)]
assert up[-1] == "" and up.index("/a/deep") < up.index("/a") and len(up) == 5
try:
    os.mkdir(top)
    assert False
except FileExistsError as e:
    assert isinstance(e, OSError)
try:
    open(top, "w")
    assert False
except OSError:
    pass
for folder, folders, files in os.walk(top, topdown=False):
    for name in files:
        os.remove(folder + "/" + name)
    os.rmdir(folder)
assert not os.path.exists(top)
print("ok")
