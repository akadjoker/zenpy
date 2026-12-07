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
print(a.items, a.d)
nested = [[1, 2], [3]]
del nested[0][1]
print(nested)
by = {"k": [1, 2, 3]}
del by["k"][0]
print(by)
del a.items[len(a.items) - 1]
print(a.items)
