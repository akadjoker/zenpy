# J62 A7: dict(obj) of an object with keys() reads it as a mapping; anything else is a sequence of pairs.
class Row:
    def __init__(self):
        self.data = {"ab": 1, "cd": 2}

    def keys(self):
        return list(self.data)

    def __getitem__(self, key):
        return self.data[key]


assert dict(Row()) == {"ab": 1, "cd": 2}
assert dict(Row(), ef=3) == {"ab": 1, "cd": 2, "ef": 3}


class Pairs:
    def __init__(self, n):
        self.n = n

    def __iter__(self):
        return iter([(i, i * i) for i in range(self.n)])


assert dict(Pairs(3)) == {0: 0, 1: 1, 2: 4}
assert dict(["ab", "cd"]) == {"a": "b", "c": "d"}
assert dict(zip("xy", [1, 2])) == {"x": 1, "y": 2}
assert dict({"a": 1}, b=2) == {"a": 1, "b": 2}


def message(f):
    try:
        f()
    except Exception as e:
        return type(e).__name__ + ": " + str(e)
    return "no error"


print(message(lambda: dict(["abc"])))
print(message(lambda: dict([1])))
print(message(lambda: dict("ab")))
print(message(lambda: dict(5)))


class Half:
    def keys(self):
        return ["a"]


print(message(lambda: dict(Half())))
