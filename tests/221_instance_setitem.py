# Bug 184: `inst[k] = v` never called __setitem__ ("cannot index value (container type: instance)"), and
# `inst[k].field = v` on a class with only __getitem__ failed the same way (the compiler's write-back after the
# field store). Without __setitem__ a plain `inst[k] = v` is Python's TypeError. Expected values from CPython.
class P:
    def __init__(self):
        self.v = 1


class Box:
    def __init__(self):
        self.items = {"a": P(), "b": P()}

    def __getitem__(self, k):
        return self.items[k]


class Store:
    def __init__(self):
        self.d = {}
        self.writes = 0

    def __setitem__(self, k, v):
        self.writes += 1
        self.d[k] = v

    def __getitem__(self, k):
        return self.d[k]


class Holder:
    def __init__(self):
        self.box = Box()


b = Box()
b["a"].v = 5
b["a"].v += 2
assert b["a"].v == 7 and b["b"].v == 1
h = Holder()
h.box["b"].v = 9
assert h.box["b"].v == 9


def in_function(box):
    for k in ["a", "b"]:
        box[k].v = box[k].v * 10
    return [box["a"].v, box["b"].v]


assert in_function(b) == [70, 10]
s = Store()
s["x"] = 3
s["y"] = [1]
s["y"] += [2]
assert s.d == {"x": 3, "y": [1, 2]} and s.writes == 3


def assign(obj):
    try:
        obj["k"] = 1
    except TypeError:
        return "TypeError"
    return "none"


assert assign(b) == "TypeError" and assign("text") == "TypeError" and assign(P()) == "TypeError"
print("ok")
