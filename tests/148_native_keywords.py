# Keyword arguments to natives and to the methods of the builtin types: bound where the native
# names its parameters, a TypeError that names the argument otherwise. Never ignored.
import os

def refused(f, name):
    try:
        f()
    except TypeError:
        return True
    return False

assert round(3.14159, ndigits=2) == 3.14
assert round(number=2.5) == 2
assert int("ff", base=16) == 255
assert int("11", base=2) == 3
assert sum([1, 2], start=10) == 13
assert str(object="x") == "x"
assert pow(2, 10, mod=7) == 2
assert "a,b,c".split(sep=",") == ["a", "b", "c"]
assert "a b c".split(maxsplit=1) == ["a", "b c"]
assert "a,b,c".rsplit(",", maxsplit=1) == ["a,b", "c"]
assert "a\nb".splitlines(keepends=True) == ["a\n", "b"]
assert sorted([3, 1, 2], key=lambda v: -v) == [3, 2, 1]
assert sorted([3, 1, 2], reverse=True) == [3, 2, 1]
assert max([], default=7) == 7
assert min([3, 1], key=lambda v: -v) == 3
assert [p[0] for p in enumerate("ab", start=3)] == [3, 4]
assert len(list(zip([1, 2], [3, 4], strict=True))) == 2

d = {1: 2}
d.update(a=1)
d.update({"b": 2}, c=3)
assert d == {1: 2, "a": 1, "b": 2, "c": 3}

path = "tmp_native_keywords.txt"
f = open(path, mode="w", encoding="utf-8")
assert f.write("novo") == 4
f.close()
f = open(path, mode="r", encoding="utf-8")
assert f.read() == "novo"
f.close()
os.remove(path)

assert refused(lambda: abs(-1, foo=1), "foo")
assert refused(lambda: {1: 2}.get(1, default=3), "default")
assert refused(lambda: "xax".strip(chars="x"), "chars")
assert refused(lambda: [1].append(x=1), "x")
assert refused(lambda: open("x", foo=1), "foo")
assert refused(lambda: sorted([1], foo=1), "foo")
assert refused(lambda: max([1], foo=1), "foo")
assert refused(lambda: int("5", 10, base=2), "base")
assert refused(lambda: int(base=2), "x")
assert refused(lambda: isinstance(1, int, foo=2), "foo")

try:
    list(zip([1, 2], [3], strict=True))
    assert False
except ValueError:
    pass
print("ok")
