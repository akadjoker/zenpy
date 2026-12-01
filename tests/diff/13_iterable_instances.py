class Gen:
    def __init__(self, n):
        self.n = n
    def __iter__(self):
        i = 0
        while i < self.n:
            yield i * 10
            i = i + 1

class It:
    def __init__(self, n):
        self.n = n
        self.i = 0
    def __iter__(self):
        return self
    def __next__(self):
        if self.i >= self.n:
            raise StopIteration
        self.i = self.i + 1
        return self.i

class It2:
    def __init__(self, n):
        self.n = n
    def __iter__(self):
        return It(self.n)

class GI:
    def __init__(self, items):
        self.items = items
    def __getitem__(self, i):
        return self.items[i]

def f(*a):
    return list(a)

for x in Gen(3):
    print(x)
for x in It(3):
    print(x)
for x in It2(2):
    print(x)
for x in GI([5, 6, 7]):
    print(x)
print(list(Gen(3)), list(It(3)), list(It2(2)), list(GI([1, 2])))
print(sum(It(4)), sorted(GI([3, 1, 2])), 2 in It(3), 9 in It(3), 2 in GI([1, 2]), 5 in GI([1, 2]))
a, b = It(2)
print(a, b)
a, b, c = GI([7, 8, 9])
print(a, b, c)
try:
    a, b = It(3)
except ValueError as e:
    print("VE", e)
try:
    a, b, c = It(2)
except ValueError as e:
    print("VE", e)
print(max(It(5)), min(Gen(3)), any(It(2)), all(Gen(2)))
print(GI([1, 2, 3])[1])
for i, x in enumerate(It(2)):
    print(i, x)
for a, b in zip(It(2), GI([4, 5])):
    print(a, b)
print({x for x in It(3)}, [x * 2 for x in It(3)])
print([list(p) for p in enumerate(It(2))])
print(f(*It(3)), f(*Gen(2)))

class Bad:
    def __iter__(self):
        return self
    def __next__(self):
        raise ValueError("boom")

class Lst:
    def __init__(self):
        self.d = [3, 4]
    def __iter__(self):
        return It(2)

class Cnt:
    def __init__(self, n):
        self.n = n
        self.i = 0
    def __iter__(self):
        return self
    def __next__(self):
        try:
            if self.i >= self.n:
                raise StopIteration()
        finally:
            pass
        self.i += 1
        return self.i

class GI:
    def __getitem__(self, i):
        if i >= 3:
            raise IndexError("done")
        return i

def g():
    for x in Cnt(3):
        for y in GI():
            yield x * 10 + y

try:
    for x in Bad():
        print(x)
except ValueError as e:
    print("caught", e)
try:
    list(Bad())
except ValueError as e:
    print("caught2", e)
print(list(Lst()))
for x in Cnt(5):
    if x == 3:
        break
    print(x)
print(list(g()))
print([x for x in Cnt(3) if x != 2])
def h():
    for x in Cnt(2):
        for y in Cnt(2):
            print(x, y)
h()
class No:
    pass
try:
    for x in No():
        pass
except TypeError as e:
    print(e)
try:
    list(No())
except TypeError as e:
    print(e)
try:
    a, b = No()
except TypeError as e:
    print(e)
