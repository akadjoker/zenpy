# A nested function reads a variable of the function around it when it runs, also one assigned after the def.
def mutual(n):
    def even(k):
        return True if k == 0 else odd(k - 1)

    def odd(k):
        return False if k == 0 else even(k - 1)

    return even(n), odd(n)


assert mutual(10) == (True, False) and mutual(7) == (False, True)


def callback():
    out = []

    def show(x):
        out.append((prefix, x, len(rows)))

    prefix = ">"
    rows = [1, 2]
    show(1)
    prefix = "#"
    rows.append(3)
    show(2)
    return out


assert callback() == [(">", 1, 2), ("#", 2, 3)]


def too_early():
    def read():
        return value

    try:
        read()
        assert False
    except NameError as e:
        assert str(e) == "cannot access free variable 'value' where it is not associated with a value in enclosing scope"
    value = 4
    return read()


assert too_early() == 4


def own_read(flag):
    f = lambda: total
    if flag:
        total = 1
    try:
        return total + f()
    except UnboundLocalError as e:
        return str(e)


assert own_read(True) == 2
assert own_read(False) == "cannot access local variable 'total' where it is not associated with a value"


def targets(rows):
    get = lambda: (i, k, v, a, b, first, last)
    seen = []
    for k, v in rows:
        for i in range(v):
            a, b = i, k
            first = last = a + v
            seen.append(get())
    return seen


assert targets([("x", 2)]) == [(0, "x", 2, 0, "x", 2, 2), (1, "x", 2, 1, "x", 3, 3)]


def shadow(xs):
    def key(v, size=3):
        n = v * size
        return n

    v = [key(x) for x in xs]
    n = sum(v)
    size: int = len(v)
    d = {}
    d[size] = int("7")
    return v, n, size, d


assert shadow([1, 2]) == ([3, 6], 9, 2, {2: 7})


def in_loop():
    made = []
    for n in range(3):
        def get():
            return last * 10

        last = n
        made.append(get())
    return made, get()


assert in_loop() == ([0, 10, 20], 20)


class Holder:
    def run(self):
        def step():
            return self.n + extra

        extra = 5
        return step()

    n = 2


assert Holder().run() == 7


def generator():
    def item():
        return at

    for at in "ab":
        yield item()


assert list(generator()) == ["a", "b"]


def counter():
    def bump():
        nonlocal count
        count += 1
        return count

    count = 10
    return bump() + bump()


assert counter() == 23
print("ok")


# what a nested function imports is not the variable of the same name further down
def own_import():
    def f():
        import math as mm
        return mm.floor(2.5)

    r = f()
    mm = 8
    return r, mm


assert own_import() == (2, 8)
