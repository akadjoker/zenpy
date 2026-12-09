# Bug 4 (tasks/gui.md): a lambda default that is not a literal reads the wrong value when the lambda is
# written inside the arguments of a call, or is assigned to an attribute or an item, inside a function.
# CPython prints "ok" on every line.

class W:
    pass


def call(fn, *a):
    return fn(*a)


def in_call(n):
    return call(lambda t, name=n: name, 1)                 # zen: <object>


def in_call_two(n):
    return call(lambda t, a=n, b=n + "!": a + b, 1)       # zen: TypeError 'function' + 'int'


def in_append(n):
    out = []
    out.append(lambda t, name=n: name)
    return out[0](1)                                       # zen: 1 (the argument t)


def in_map(xs, k):
    return list(map(lambda v, f=k * 2: v * f, xs))        # zen: [[1, 2], [1, 2, 1, 2]]


def in_list_arg(n):
    return [f(n) for f in call(lambda fs: fs, [lambda t, v=n: t * v])]   # zen: garbage


def to_attr(n):
    w = W()
    w.cb = lambda t, v=n: t + v
    return w.cb(1)                                         # zen: '1<default>'


def to_item(n):
    fs = [None]
    fs[0] = lambda t, v=n: t + v
    return fs[0](1)                                        # zen: 2


def to_dict_item(n):
    d = {}
    d["k"] = lambda t, v=n * 2: t + v
    return d["k"](1)                                       # zen: '1<default>'


def check(name, got, want):
    print("%-12s %s" % (name, "ok" if got == want else "WRONG got %r want %r" % (got, want)))


def run():
    for name, fn, want in [["in_call", lambda: in_call("a"), "a"], ["in_call_two", lambda: in_call_two("c"), "cc!"],
                           ["in_append", lambda: in_append("e"), "e"], ["in_map", lambda: in_map([1, 2], 3), [6, 12]],
                           ["in_list_arg", lambda: in_list_arg(5), [25]], ["to_attr", lambda: to_attr(5), 6],
                           ["to_item", lambda: to_item(5), 6], ["to_dict_item", lambda: to_dict_item(5), 11]]:
        try:
            check(name, fn(), want)
        except Exception as e:
            print("%-12s WRONG %s: %s" % (name, type(e).__name__, e))


run()
