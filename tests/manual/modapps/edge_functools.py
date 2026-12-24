from functools import reduce, partial, cmp_to_key, lru_cache, cache

print(reduce(lambda a, b: a + b, [1, 2, 3, 4]), reduce(lambda a, b: a * b, [], 7), reduce(max, "bca"))
print(reduce(lambda a, b: a + [b], iter(range(3)), []))
try:
    reduce(lambda a, b: a, [])
except TypeError as e:
    print(e)


def show(*args, **kw):
    return "%s %s" % (list(args), sorted([[k, v] for k, v in kw.items()]))


p = partial(show, 1, b=2)
print(p())
print(p(3, c=4))
print(p(b=5))
print(partial(p, 6, d=7)(8))
print(partial(show)(), partial(int, base=2)("101"), partial(sorted, reverse=True)([1, 3, 2]))
for f in [lambda: partial(), lambda: partial(5)]:
    try:
        f()
    except TypeError as e:
        print(e)


def by_len_then_text(a, b):
    if len(a) != len(b):
        return len(a) - len(b)
    return -1 if a < b else (1 if a > b else 0)


words = ["ccc", "a", "bb", "b"]
key = cmp_to_key(by_len_then_text)
print(sorted(words, key=key), min(words, key=key), max(words, key=key))
print(sorted(words, key=key, reverse=True))

calls = []


@lru_cache(maxsize=2)
def square(x):
    calls.append(x)
    return x * x


for v in [1, 2, 1, 3, 2, 1, 1]:
    square(v)
print(calls)
calls.clear()
print(square(1.0), square(True), square(1), calls)


@lru_cache
def fib(n):
    return n if n < 2 else fib(n - 1) + fib(n - 2)


@cache
def ways(n, coins=1):
    calls.append(n)
    return 1 if n == 0 else sum([ways(n - c, c) for c in [1, 2, 5] if coins <= c <= n])


calls.clear()
print(fib(80), ways(30), len(calls))


@lru_cache()
def pair(a, b=0):
    calls.append(a)
    return a * 10 + b


calls.clear()
# keywords that reach the cache are part of the key, in the order written
named = {"a": 1, "b": 2}
turned = {"b": 2, "a": 1}
print(pair(1, 2), pair(**named), pair(**turned), pair(**named), pair(1, 2), len(calls))


@lru_cache(maxsize=None, typed=True)
def kind(x):
    calls.append(x)
    return type(x).__name__


calls.clear()
print(kind(1), kind(1.0), kind(True), kind("1"), kind(1), len(calls))


@lru_cache(maxsize=0)
def never(x):
    calls.append(x)
    return x


calls.clear()
never(1)
never(1)
print(len(calls))

for bad in [lambda: square({}), lambda: square(set()), lambda: lru_cache("x")]:
    try:
        bad()
    except TypeError:
        print("TypeError")


@lru_cache(maxsize=4)
def fails(x):
    calls.append(x)
    raise ValueError("no %d" % x)


calls.clear()
for i in range(2):
    try:
        fails(1)
    except ValueError as e:
        print(e)
print(len(calls))
