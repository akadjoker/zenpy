class P:
    def __init__(self):
        self.l = [1, 2, 3]
    def gen(self):
        yield 1
        yield 2
    def twice(self):
        for x in self.l:
            yield x * 2
    def upto(self, n, step=1):
        i = 0
        while i < n:
            yield i
            i += step
    def rest(self, first, *more):
        yield first
        for m in more:
            yield m
    def use(self):
        return sum(self.twice())
    def boom(self):
        yield 1
        raise ValueError("mid")

class Q(P):
    def twice(self):
        for x in super().twice():
            yield x + 100

def free(n):
    yield n
    yield n + 1

p = P()
for x in p.gen(): print(x)
print(list(p.gen()), list(p.twice()), sum(p.twice()), max(p.twice()), p.use())
print([y for y in p.twice()], list(p.upto(4)), list(p.upto(7, 3)), list(p.rest(1)), list(p.rest(1, 2, 3)))
f = p.upto
print(list(f(3)), list(free(5)))
print(list(P.twice(p)), list(Q().twice()))
g = p.gen()
print(next(g), next(g))
for x in p.twice():
    if x > 2:
        break
    print(x)
h = p.twice()
print(next(h))
h = None
try:
    for x in p.boom():
        print(x)
except ValueError as e:
    print("caught", e)
a, b = p.gen()
print(a, b)
