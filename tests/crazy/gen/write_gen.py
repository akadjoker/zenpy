"""Writes cases of tests/crazy (see tests/crazy/gen/gen_cases.py, which runs it).
    python3 THIS.py DIR [small|big]   small: under 200 KB (kept in git), big: the rest (tests/crazy/generated)"""
import os, sys
D = sys.argv[1]
SIZE = sys.argv[2] if len(sys.argv) > 2 else ""
C = {}
C["gen_next_after_done"] = '''def g():
    yield 1
it = g()
print(next(it))
for i in range(3):
    try:
        next(it)
    except StopIteration:
        print("stop", i)
print(next(it, "dflt"), list(it))
'''
C["gen_raise_inside"] = '''def g():
    yield 1
    raise ValueError("in gen")
    yield 2
it = g()
print(next(it))
try:
    next(it)
except ValueError as e:
    print("caught", e)
try:
    next(it)
except StopIteration:
    print("stop")
'''
C["gen_return_value"] = '''def g():
    yield 1
    return 5
it = g()
print(list(it), list(it))
'''
C["gen_send"] = '''# expect: out|AttributeError|TypeError
def g():
    x = yield 1
    print("got", x)
    yield x * 2
it = g()
print(next(it))
print(it.send(21))
'''
C["gen_many_alive"] = '''gens = []
def g(n):
    for i in range(n):
        yield i
for i in range(20000):
    it = g(3)
    next(it)
    gens.append(it)
print(sum(next(x) for x in gens[:100]))
gens = None
print("ok")
'''
C["gen_abandoned_mid"] = '''def g():
    try:
        for i in range(10):
            yield i
    finally:
        pass
total = 0
for k in range(5000):
    for x in g():
        total += x
        if x == 3:
            break
print(total)
'''
C["gen_yield_in_finally"] = '''def g():
    try:
        yield 1
    finally:
        yield 2
print(list(g()))
'''
C["gen_exception_through_loops"] = '''def inner():
    yield 1
    raise KeyError("k")
def outer():
    for x in inner():
        yield x
r = []
try:
    for v in outer():
        r.append(v)
except KeyError:
    r.append("KeyError")
print(r)
'''
C["gen_comprehension_closure"] = '''fs = [lambda i=i: i * 2 for i in range(5)]
print([f() for f in fs])
print(sum(x for x in range(1000) if x % 3 == 0))
print(list(zip((i for i in range(3)), (j for j in "abc"))))
'''
C["gen_zip_unequal_gen"] = '''def g(n):
    for i in range(n):
        yield i
print(list(zip(g(3), g(10))))
print(list(enumerate(g(3), 5)))
'''
C["gen_iter_self_loop"] = '''# expect: RuntimeError|ValueError
def g():
    for x in it:
        yield x
it = g()
list(it)
'''
C["gen_deep_stack_inside"] = '''def g():
    def rec(n):
        return 0 if n == 0 else 1 + rec(n - 1)
    yield rec(900)
print(list(g()))
'''
C["gen_recursion_inside"] = '''# expect: RecursionError
def g():
    def rec(n):
        return rec(n + 1)
    yield rec(0)
list(g())
'''
C["gen_gc_stress"] = '''# stress-every: 1
def g(n):
    acc = []
    for i in range(n):
        acc.append([i] * 3)
        yield acc[-1]
s = 0
for v in g(200):
    s += v[0]
print(s)
'''
# exceptions
C["exc_raise_non_exception"] = '''# expect: TypeError
raise 5
'''
C["exc_raise_class_with_args"] = '''class E(Exception):
    def __init__(self, a, b):
        self.a = a
        self.b = b
try:
    raise E(1, 2)
except E as e:
    print(e.a, e.b)
try:
    raise E
except TypeError:
    print("TypeError")
'''
C["exc_in_except"] = '''try:
    try:
        raise ValueError("a")
    except ValueError:
        raise KeyError("b")
except KeyError as e:
    print("KeyError", e)
'''
C["exc_in_finally_overrides"] = '''def f():
    try:
        raise ValueError("a")
    finally:
        raise KeyError("b")
try:
    f()
except KeyError:
    print("KeyError")
except ValueError:
    print("ValueError")
'''
C["exc_return_in_finally"] = '''def f():
    try:
        raise ValueError("x")
    finally:
        return 5
print(f())
def g():
    for i in range(3):
        try:
            return i
        finally:
            if i == 0:
                continue
    return 9
print(g())
'''
C["exc_deep_nesting_catch"] = '''def f(n):
    if n == 0:
        raise ValueError("bottom")
    try:
        f(n - 1)
    except KeyError:
        pass
try:
    f(500)
except ValueError as e:
    print("caught", e)
'''
C["exc_many_raises"] = '''c = 0
for i in range(200000):
    try:
        raise ValueError(i)
    except ValueError:
        c += 1
print(c)
'''
C["exc_str_raises"] = '''class E(Exception):
    def __str__(self):
        raise KeyError("in str")
try:
    raise E()
except E as e:
    try:
        print(str(e))
    except KeyError:
        print("KeyError")
'''
C["exc_uncaught_str_raises"] = '''# expect: E|KeyError|Exception
class E(Exception):
    def __str__(self):
        raise KeyError("in str")
raise E()
'''
C["exc_repr_raises_in_print"] = '''class A:
    def __repr__(self):
        raise ValueError("r")
try:
    print([A()])
except ValueError:
    print("ValueError")
try:
    print(f"{A()!r}")
except ValueError:
    print("ValueError2")
'''
C["exc_raise_in_del_like"] = '''class A:
    def __eq__(self, o):
        raise IndexError("eq")
try:
    [A()] == [A()]
except IndexError:
    print("IndexError")
try:
    {A(): 1}
except (IndexError, TypeError):
    print("hash")
'''
C["exc_bare_raise_outside"] = '''# expect: RuntimeError|TypeError
raise
'''
C["exc_reraise_after_handler"] = '''def f():
    try:
        raise ValueError("v")
    except ValueError:
        pass
    raise
try:
    f()
except (RuntimeError, ValueError, TypeError) as e:
    print(type(e).__name__)
'''
C["exc_assert"] = '''try:
    assert 1 == 2, "nope"
except AssertionError as e:
    print("AE", e)
assert True
'''
C["exc_from"] = '''try:
    try:
        1 / 0
    except ZeroDivisionError as e:
        raise ValueError("wrapped") from e
except ValueError as e:
    print(e)
'''
C["exc_line_number"] = '''# The traceback line of a recursive __eq__ was 0.
class A:
    def __eq__(self, o):
        return self == o
def f():
    return A() == A()
f()
'''
for k, v in C.items():
    if (SIZE == "small" and len(v) >= 200000) or (SIZE == "big" and len(v) < 200000):
        continue
    with open(os.path.join(D, k + ".py"), "w", encoding="utf-8") as f:
        f.write(v)
print(len(C))
