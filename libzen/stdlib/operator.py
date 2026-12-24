# operator: the operators as functions. See docs/zenpy_operator.md.


def lt(a, b):
    return a < b


def le(a, b):
    return a <= b


def eq(a, b):
    return a == b


def ne(a, b):
    return a != b


def ge(a, b):
    return a >= b


def gt(a, b):
    return a > b


def not_(a):
    return not a


def truth(a):
    return True if a else False


def is_(a, b):
    return a is b


def is_not(a, b):
    return a is not b


def add(a, b):
    return a + b


def sub(a, b):
    return a - b


def mul(a, b):
    return a * b


def truediv(a, b):
    return a / b


def floordiv(a, b):
    return a // b


def mod(a, b):
    return a % b


def pow(a, b):
    return a ** b


def neg(a):
    return -a


def pos(a):
    return +a


def abs(a):
    # no call to the builtin: this name hides it inside the module
    if a > 0:
        return a + 0
    return 0 - a


def and_(a, b):
    return a & b


def or_(a, b):
    return a | b


def xor(a, b):
    return a ^ b


def inv(a):
    return ~a


def invert(a):
    return ~a


def lshift(a, b):
    return a << b


def rshift(a, b):
    return a >> b


def index(a):
    if isInt(a):
        return a
    if isBool(a):
        return a + 0
    if hasattr(a, "__index__"):
        return a.__index__()
    raise TypeError("'%s' object cannot be interpreted as an integer" % _typename(a))


def _typename(a):
    t = type(a)
    return t if isString(t) else t.__name__


def concat(a, b):
    if not (isArray(a) or isString(a) or hasattr(a, "__getitem__")):
        raise TypeError("'%s' object can't be concatenated" % _typename(a))
    return a + b


def contains(a, b):
    return b in a


def countOf(a, b):
    n = 0
    for x in a:
        if x is b or x == b:
            n += 1
    return n


def indexOf(a, b):
    i = 0
    for x in a:
        if x is b or x == b:
            return i
        i += 1
    raise ValueError("sequence.index(x): x not in sequence")


def getitem(a, b):
    v = a[b]
    # zen reads a missing dict key as None
    if v is None and isMap(a) and b not in a:
        raise KeyError(b)
    return v


def setitem(a, b, c):
    a[b] = c


def delitem(a, b):
    del a[b]


def iadd(a, b):
    a += b
    return a


def isub(a, b):
    a -= b
    return a


def imul(a, b):
    a *= b
    return a


def itruediv(a, b):
    a /= b
    return a


def ifloordiv(a, b):
    a //= b
    return a


def imod(a, b):
    a %= b
    return a


def iconcat(a, b):
    a += b
    return a


def itemgetter(*items):
    n = len(items)
    if n == 0:
        raise TypeError("itemgetter expected 1 argument, got 0")
    if n == 1:
        key = items[0]

        def get_one(obj):
            v = obj[key]
            if v is None and isMap(obj) and key not in obj:
                raise KeyError(key)
            return v
        return get_one
    if n == 2:
        first = items[0]
        second = items[1]

        def get_two(obj):
            a = obj[first]
            if a is None and isMap(obj) and first not in obj:
                raise KeyError(first)
            b = obj[second]
            if b is None and isMap(obj) and second not in obj:
                raise KeyError(second)
            return (a, b)
        return get_two
    keys = list(items)

    def get_many(obj):
        out = []
        for k in keys:
            v = obj[k]
            if v is None and isMap(obj) and k not in obj:
                raise KeyError(k)
            out.append(v)
        return tuple(out)
    return get_many


def attrgetter(attr, *attrs):
    names = [attr] + list(attrs)
    paths = []
    for name in names:
        if not isString(name):
            raise TypeError("attribute name must be a string")
        paths.append(name.split("."))
    if len(paths) == 1:
        path = paths[0]
        if len(path) == 1:
            only = path[0]

            def get_attr(obj):
                return getattr(obj, only)
            return get_attr

        def get_path(obj):
            for p in path:
                obj = getattr(obj, p)
            return obj
        return get_path

    def get_paths(obj):
        out = []
        for path in paths:
            v = obj
            for p in path:
                v = getattr(v, p)
            out.append(v)
        return tuple(out)
    return get_paths


def methodcaller(*args, **kw):
    if len(args) == 0:
        raise TypeError("methodcaller needs at least one argument, the method name")
    name = args[0]
    if not isString(name):
        raise TypeError("method name must be a string")
    rest = list(args[1:])

    def call(obj):
        if kw:
            return getattr(obj, name)(*rest, **kw)
        return getattr(obj, name)(*rest)
    return call
