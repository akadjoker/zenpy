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
    def __iter__(self):
        yield 10
        yield 20

def g():
    yield 3
    yield 4

print(list(map(lambda a: a + 1, [1, 2])), list(map(lambda a: a + 1, (1, 2, 3))))
print(list(map(lambda a: a * 2, g())), list(map(str, range(3))), list(map(lambda c: c + c, "ab")))
print(list(map(lambda a: a * 2, Count(3))), list(map(lambda a: a + 1, Box())))
print(sorted(map(lambda a: a * 10, {1, 2, 3})), sorted(map(lambda k: k + "!", {"a": 1, "b": 2})))
print(list(filter(lambda a: a > 1, [1, 2, 3])), list(filter(lambda a: a > 1, (1, 2, 3))))
print(sorted(filter(lambda a: a > 1, {1, 2, 3})), list(filter(lambda a: a % 2 == 0, range(7))))
print(list(filter(lambda a: a != "b", "abc")), list(filter(lambda a: a > 3, g())), list(filter(lambda a: a > 1, Count(3))))
it = iter([1, 2, 3, 4])
next(it)
print(list(map(lambda a: a * 3, it)))
trace = []
def f(a):
    trace.append(a)
    return a
def gg():
    for i in range(3):
        trace.append("y%d" % i)
        yield i
print(list(map(f, gg())), trace)
try:
    list(map(lambda a: a, 5))
except TypeError:
    print("type")
try:
    list(filter(lambda a: a, 5))
except TypeError:
    print("type")
