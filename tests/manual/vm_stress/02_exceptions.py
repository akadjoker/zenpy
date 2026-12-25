# try/finally with return, break and continue at every level, exceptions through generators, context managers and callbacks.
log = []


class Guard:
    depth = 0

    def __init__(self, name, swallow=()):
        self.name, self.swallow = name, swallow

    def __enter__(self):
        Guard.depth += 1
        log.append(f"+{self.name}{Guard.depth}")
        return self

    def __exit__(self, kind, value, tb):
        log.append(f"-{self.name}{Guard.depth}:{kind.__name__ if kind else None}")
        Guard.depth -= 1
        return kind is not None and issubclass(kind, self.swallow)


def flow(mode):
    trail = []
    for i in range(4):
        try:
            try:
                if mode == 0 and i == 1: continue
                if mode == 1 and i == 2: break
                if mode == 2 and i == 1: return trail, "early"
                if mode == 3 and i == 3: raise KeyError(i)
                if mode == 4: raise ValueError(i)
                trail.append(i)
            finally:
                trail.append(f"f{i}")
                if mode == 5 and i == 2: break
        except ValueError as e:
            trail.append(e.args[0])
            if i == 2:
                try:
                    raise RuntimeError("inner") from e
                except RuntimeError as r:
                    trail.append(repr(r.__cause__))
        else:
            trail.append("ok")
        finally:
            trail.append(".")
    else:
        trail.append("else")
    return trail


for mode in range(6):
    try:
        print(mode, flow(mode))
    except KeyError as e:
        print(mode, "KeyError", e)


def override():
    for x in range(3):
        try:
            return x
        finally:
            if x < 2:
                continue


print(override())


def ret_in_finally():
    try:
        raise ValueError("lost")
    finally:
        return "kept"


print(ret_in_finally())


def nested(n):
    with Guard("a", ValueError) as a, Guard("b", KeyError):
        if n == 0: return "ret"
        if n == 1: raise KeyError("k")
        if n == 2: raise ValueError("v")
        if n == 3: raise TypeError("t")
        a.x = n
        return a.x
    return "after"


for n in range(5):
    try:
        print(n, nested(n), end=" ")
    except TypeError as e:
        print(n, "TypeError", e, end=" ")
    print(*log)
    log.clear()


def gen(items):
    got = []
    try:
        for x in items:
            try:
                r = yield x
                if r is not None: got.append(r)
            except LookupError as e:
                got.append(type(e).__name__)
                yield "handled"
    except GeneratorExit:
        log.append(("closed", got))
        raise
    finally:
        log.append("fin")
    return got


g = gen([1, 2, 3, 4])
print(next(g), g.send("a"), g.throw(KeyError("z")), next(g), g.throw(IndexError("i")))
g.close()
print(log)
log.clear()
g = gen([1, 2])
next(g)
try:
    g.throw(ZeroDivisionError("out"))
except ZeroDivisionError as e:
    print("out", e, log, list(g))


def chain():
    try:
        v = yield from gen("ab")
        yield v
    except ArithmeticError as e:
        yield "arith " + str(e)


c = chain()
print(next(c), c.send(10), c.send(20))
c = chain()
next(c)
print(c.throw(OverflowError("big")), list(c))


def cmp_raises(x):
    if x == 5: raise ValueError("five")
    return -x


data = [3, 1, 4, 1, 5, 9]
for f in (lambda: sorted(data, key=cmp_raises), lambda: max(data, key=cmp_raises), lambda: list(map(cmp_raises, data)), lambda: [cmp_raises(x) for x in data],
          lambda: {cmp_raises(x): x for x in data}, lambda: data.sort(key=cmp_raises), lambda: sum(cmp_raises(x) for x in data), lambda: any(cmp_raises(x) > 0 for x in data)):
    try:
        print(f())
    except ValueError as e:
        print("VE", e, data)


def deep(n):
    try:
        return deep(n - 1) + 1 if n else 1 // 0
    except ZeroDivisionError:
        if n % 7 == 0 and n: return 100
        raise
    finally:
        count[0] += 1


count = [0]
print(deep(200), count)


def forever(n): return forever(n + 1)


for _ in range(3):
    try:
        forever(0)
    except RecursionError:
        print("RecursionError")


class Err(Exception):
    def __init__(self, a, b=2):
        super().__init__(a, b)
        self.a = a

    def __str__(self): return f"<{self.a}>"


try:
    try:
        raise Err(1)
    except Err as e:
        first = e
        raise Err("two", 3) from None
except (Err, OSError) as e:
    print(e, e.args, first, first.args, e.__cause__, isinstance(e, Exception))
try: print(e)
except NameError: print("e is gone")
