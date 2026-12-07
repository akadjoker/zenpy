class A:
    def __init__(self):
        self.items = [1, 2, 3, 4]
        self.d = {"a": 1, "b": 2}

    def go(self, k):
        del self.items[k % len(self.items)]
        del self.d["a"]
        del self.items[0]

a = A()
a.go(5)
assert a.items == [3, 4] and a.d == {"b": 2}
nested = [[1, 2], [3]]
del nested[0][1]
assert nested == [[1], [3]]
by = {"k": [1, 2, 3]}
del by["k"][0]
assert by == {"k": [2, 3]}
del a.items[len(a.items) - 1]
assert a.items == [3]
