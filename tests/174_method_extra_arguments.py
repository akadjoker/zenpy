# One argument too many, where the method already checked its count, is a TypeError (bugs 136). Methods that never
# checked (upper(1), strip(a, b), keys(1), sort(x), random.choice(a, 1), ...) still ignore it.
import json
import struct

def te(f):
    try:
        f()
    except TypeError:
        return True
    return False

s = "abc"
d = {"a": 1}
buf = struct.pack("i", 7)

bad = [
    lambda: s.find("a", 0, 1, 2), lambda: s.replace("a", "b", 1, 2), lambda: s.pad_left(5, "x", 1),
    lambda: s.pad_right(5, "x", 1), lambda: s.index("a", 0, 1, 2), lambda: s.rfind("a", 0, 1, 2), lambda: s.rindex("a", 0, 1, 2),
    lambda: s.center(5, " ", 1), lambda: s.ljust(5, " ", 1), lambda: s.rjust(5, " ", 1), lambda: s.zfill(5, "x"),
    lambda: s.partition("b", 1), lambda: s.rpartition("b", 1),
    lambda: d.get("a", 0, 1), lambda: d.setdefault("a", 0, 1), lambda: d.pop("a", 0, 1),
    lambda: json.stringify(1, 2, 3), lambda: struct.unpack_from("i", buf, 0, 1), lambda: File("x", "r", 1),
    lambda: open("x", "r", 1, None, None, "", True, None, 1),
]
for i, f in enumerate(bad):
    assert te(f), "case %d" % i

# one argument too few still raises, and the full signatures still work
assert te(lambda: s.find()) and te(lambda: s.replace("a")) and te(lambda: s.zfill())
assert te(lambda: d.get()) and te(lambda: d.pop()) and te(lambda: d.setdefault())
assert d == {"a": 1}
assert "abc".replace("a", "b", 1) == "bbc" and "abca".find("a", 1) == 3 and "abc".find("c") == 2
assert "7".zfill(3) == "007" and "a".center(3, "-") == "-a-" and "a".ljust(2) == "a " and "a".rjust(2, ".") == ".a"
assert "7".pad_left(3, "0") == "007" and "abc".index("b") == 1 and "abab".rfind("b") == 3
assert "a-b".partition("-")[2] == "b"
assert d.get("z", 5) == 5 and d.get("a") == 1 and d.setdefault("a", 9) == 1 and d.pop("zz", 3) == 3
try:
    open("/nonexistent/x", "r", encoding="utf-8")
except FileNotFoundError:
    pass
assert struct.unpack_from("i", buf)[0] == 7 and struct.unpack_from("i", buf, 0)[0] == 7
assert json.stringify([1]) == "[1]"
print("ok")
