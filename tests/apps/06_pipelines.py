# Generators, closures, decorators, class hierarchies: an event-sourced bank ledger.
def memo(f):
    cache = {}
    def wrapper(n):
        if n not in cache:
            cache[n] = f(n)
        return cache[n]
    return wrapper

@memo
def fibm(n):
    if n < 2:
        return n
    return fibm(n - 1) + fibm(n - 2)

calls = []
def trace(name):
    def deco(f):
        def w(*args):
            calls.append(name)
            return f(*args)
        return w
    return deco

class Account:
    def __init__(self, owner, balance=0):
        self.owner = owner
        self.balance = balance
        self.history = []
    def apply(self, kind, amount):
        if kind == "dep":
            self.balance += amount
        elif kind == "wd":
            if amount > self.balance:
                self.history.append(("rejected", amount))
                return False
            self.balance -= amount
        self.history.append((kind, amount))
        return True
    def describe(self):
        return self.owner + ":" + str(self.balance)

class Savings(Account):
    def __init__(self, owner, rate):
        super().__init__(owner, 100)
        self.rate = rate
    def apply(self, kind, amount):
        if kind == "int":
            gain = self.balance * self.rate // 100
            self.balance += gain
            self.history.append(("int", gain))
            return True
        return super().apply(kind, amount)
    def describe(self):
        return "S/" + super().describe()

def events(n, seed):
    s = seed
    names = ["ana", "bob", "cid", "dee", "eve"]
    kinds = ["dep", "dep", "wd", "int"]
    for i in range(n):
        s = (s * 48271) % 2147483647
        yield (names[s % 5], kinds[(s >> 3) % 4], (s >> 5) % 500)

def only(kinds, it):
    for e in it:
        if e[1] in kinds:
            yield e

def batched(it, k):
    buf = []
    for e in it:
        buf.append(e)
        if len(buf) == k:
            yield buf
            buf = []
    if buf:
        yield buf

@trace("process")
def process(accts, batch):
    ok = 0
    for name, kind, amt in batch:
        if accts[name].apply(kind, amt):
            ok += 1
    return ok

accts = {}
for i, n in enumerate(["ana", "bob", "cid", "dee", "eve"]):
    accts[n] = Savings(n, 2 + i) if i % 2 == 0 else Account(n, 50 * i)

results = [process(accts, b) for b in batched(events(1000, 12345), 64)]
print(results, sum(results), len(calls))
for n in sorted(accts):
    a = accts[n]
    rej = len([h for h in a.history if h[0] == "rejected"])
    print(a.describe(), len(a.history), rej, isinstance(a, Savings))
print(fibm(90), [fibm(i) for i in range(10)])

def counter():
    count = 0
    def inc(by=1):
        nonlocal count
        count += by
        return count
    def get():
        return count
    return inc, get
inc, get = counter()
for i in range(10):
    inc(i)
print(get(), inc(), inc(100))

def gen_chain(*gens):
    for g in gens:
        for x in g:
            yield x
def squares(n):
    for i in range(n):
        yield i * i
def evens(n):
    i = 0
    while i < n:
        yield i
        i += 2
print(list(gen_chain(squares(5), evens(10), iter([7, 8]))))
g = squares(1000000)
first = [next(g) for _ in range(5)]
print(first, sum(x for x in squares(100) if x % 3 == 0))
def take_while(p, it):
    for x in it:
        if not p(x):
            return
        yield x
print(list(take_while(lambda x: x < 50, squares(100))))
adders = [lambda x, k=k: x + k for k in range(5)]
print([f(10) for f in adders], list(map(lambda x: x * 2, filter(lambda x: x % 3, range(10)))))
print(list(zip(range(3), "abc", [True, False, None])), dict(zip("xyz", range(3))))
