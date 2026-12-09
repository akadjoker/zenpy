# A lambda default that is not a literal keeps its value when the lambda is written inside the arguments of
# a call, or assigned to an attribute or an item, inside a function (it read the call's frame or a
# temporary: '<default>' or a wrong value without an error).

class W:
    pass


def call(fn, *a):
    return fn(*a)


def in_call(n):
    return call(lambda t, name=n: name, 1)


def in_call_two(n):
    return call(lambda t, a=n, b=n + "!": a + b, 1)


def in_append(n):
    out = []
    out.append(lambda t, name=n: name)
    return out[0](1)


def in_map(xs, k):
    return list(map(lambda v, f=k * 2: v * f, xs))


def in_filter(xs, lo):
    return list(filter(lambda v, m=lo: v > m, xs))


def in_list_arg(n):
    return [f(n) for f in call(lambda fs: fs, [lambda t, v=n: t * v])]


def to_attr(n):
    w = W()
    w.cb = lambda t, v=n: t + v
    return w.cb(1)


def to_item(n):
    fs = [None]
    fs[0] = lambda t, v=n: t + v
    return fs[0](1)


def to_dict_item(n):
    d = {}
    d["k"] = lambda t, v=n * 2: t + v
    return d["k"](1)


def in_generator(n):
    yield call(lambda t, v=n: t + v, 1)


def two_in_one_call(n):
    return call(lambda f, g: [f(0), g(0)], lambda t, a=n: t + a, lambda t, b=n * 10: t + b)


cases = [["in_call", in_call("a"), "a"], ["in_call_two", in_call_two("c"), "cc!"], ["in_append", in_append("e"), "e"],
         ["in_map", in_map([1, 2], 3), [6, 12]], ["in_filter", in_filter([1, 5, 9], 4), [5, 9]],
         ["in_list_arg", in_list_arg(5), [25]], ["to_attr", to_attr(5), 6], ["to_item", to_item(5), 6],
         ["to_dict_item", to_dict_item(5), 11], ["in_generator", list(in_generator(5)), [6]],
         ["two_in_one_call", two_in_one_call(3), [3, 30]]]
for name, got, want in cases:
    if got != want:
        raise RuntimeError("%s: got %r, want %r" % (name, got, want))
    print(name, got)
