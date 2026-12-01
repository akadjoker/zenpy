class Count:
    def __init__(self, n):
        self.n = n
        self.i = 0
    def __iter__(self):
        return self
    def __next__(self):
        if self.i >= self.n:
            raise StopIteration
        self.i += 1
        return self.i

class Box:
    def __init__(self):
        self.items = [10, 20, 30]
    def __iter__(self):
        for x in self.items:
            yield x

def gen():
    yield 1
    yield 2

it = iter([1, 2])
print(next(it), next(it), next(it, "end"), next(it, None))
it = iter((3, 4))
print(next(it), list(it))
it = iter("ab")
print(next(it), next(it), next(it, "end"))
it = iter({"k": 1, "j": 2})
print(next(it), next(it), next(it, "end"))
it = iter({7, 8})
print(sorted([next(it), next(it)]), next(it, "end"))
it = iter(range(3))
print(next(it), next(it), next(it), next(it, "end"))
g = gen()
print(iter(g) is g, next(iter(g)), next(g, "end"), next(g, "end"))
it = iter(Count(2))
print(next(it), next(it), next(it, "end"))
it = iter(Box())
print(next(it), next(it), next(it), next(it, "end"))
it = iter([1, 2, 3])
next(it)
for x in it:
    print(x)
print(next(it, "done"), list(it), iter(it) is it)
it = iter([5, 6, 7])
print(sum(it), next(it, 0))
try:
    next(iter([]))
except StopIteration:
    print("stop")
try:
    iter(5)
except TypeError:
    print("type")
try:
    next([1])
except TypeError:
    print("type2")
a, b = iter([1, 2])
print(a, b)
