# The keys and items of a dict take the operators of a set. Expected values from CPython.
a = {"x": 1, "y": 2, "z": 3}
b = {"y": 2, "z": 9, "w": 4}
assert a.keys() & b.keys() == {"y", "z"} and a.keys() - b.keys() == {"x"}
assert a.keys() | b.keys() == {"x", "y", "z", "w"} and a.keys() ^ b.keys() == {"x", "w"}
assert a.items() & b.items() == {("y", 2)} and len(a.items() | b.items()) == 5
assert {"x", "q"} - a.keys() == {"q"} and a.keys() & {"x", "q"} == {"x"} and {"q"} | b.keys() == {"q", "y", "z", "w"}
assert a.keys() == {"x", "y", "z"} and {"x"} != a.keys() and a.keys() != b.keys()
assert {"p": 1, "q": 2}.keys() == {"q": 3, "p": 4}.keys()
assert {"p": 1, "q": 2}.items() == {"q": 2, "p": 1}.items() and {"p": 1}.items() != {"p": 2}.items()
missing = {"x", "k"}
missing -= a.keys()
assert missing == {"k"} and sorted(a.keys() - set()) == ["x", "y", "z"]
for bad in (lambda: [1] - [1], lambda: [1] & [1], lambda: list(a.keys()) & {"x"}, lambda: [1] - 1):
    try:
        bad()
        assert False
    except TypeError as e:
        assert "unsupported operand type(s) for" in str(e)
try:
    [1] - {1}
    assert False
except TypeError as e:
    assert str(e) == "unsupported operand type(s) for -: 'list' and 'set'"
print("ok")
