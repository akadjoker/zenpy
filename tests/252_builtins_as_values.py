# J62 B9 and the library's list: methods of the builtin types as values, iter and next as values, __int__ and friends.
assert sorted(["b", "A", "c"], key=str.lower) == ["A", "b", "c"]
assert list(map(str.strip, [" a", "b "])) == ["a", "b"] and list(map(str.upper, "ab")) == ["A", "B"]
f = "AB".casefold
assert f() == "ab" and hasattr("x", "casefold") and getattr(5, "bit_length")() == 3
join = ", ".join
assert join(["a", "b"]) == "a, b" and sum(map(len, ["ab", "c"])) == 3
take = next
make = iter
it = make([1, 2])
assert take(it) == 1 and take(it) == 2 and take(it, "end") == "end"
rows = [iter([1, 2]), iter([3, 4])]
assert list(map(next, rows)) == [1, 3]


class Temp:
    def __init__(self, v):
        self.v = v

    def __int__(self):
        return int(self.v)

    def __float__(self):
        return float(self.v)

    def __round__(self, n=0):
        return ["round", n]


t = Temp(3.7)
assert int(t) == 3 and float(t) == 3.7 and round(t, 2) == ["round", 2]
assert __file__.endswith("252_builtins_as_values.py") or __file__.endswith(".zbc")
s = frozenset([1, 2])
seen = {s: "a", frozenset([3]): "b"}
assert seen[frozenset([2, 1])] == "a" and s | {3} == {1, 2, 3} and isinstance(s, frozenset)
groups = {}
for word in ["ab", "ba", "cd"]:
    groups.setdefault(frozenset(word), []).append(word)
assert sorted(groups.values()) == [["ab", "ba"], ["cd"]]
nothing = None
try:
    nothing.done = True
    assert False
except AttributeError as e:
    assert str(e).startswith("'NoneType' object has no attribute 'done'")
try:
    "a".nope
    assert False
except AttributeError as e:
    assert str(e) == "'str' object has no attribute 'nope'"
print("ok")
