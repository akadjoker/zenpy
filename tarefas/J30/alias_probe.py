def f(p):
    p += "x"
    return p

def mk(n):
    a = "ab"
    a += str(n)
    a += "cdef"
    return a

def t1():
    a = mk(1)
    b = f(a)
    print(a, b)

def gen(p):
    yield 1
    p += "G"
    yield p

def t2():
    a = mk(2)
    g = gen(a)
    for v in g:
        print(v)
    print(a)

def t3():
    a = mk(3)
    l = [a]
    t = (a, 1)
    s = {a}
    d = {1: a}
    a += "z"
    print(a, l[0], t[0], d[1], s)

def t4():
    a = mk(4)
    def inner():
        q = a
        q += "I"
        return q
    print(inner(), a)

G = ""
def t5():
    global G
    a = mk(5)
    G = a
    a += "!"
    print(a, G)

def keep(*args, **kw):
    return args, kw

def t6():
    a = mk(6)
    x = keep(a, k=a)
    a += "?"
    print(a, x)

class C:
    v = ""
    def __init__(self, s):
        self.s = s
def t7():
    a = mk(7)
    c = C(a)
    C.v = a
    a += "#"
    print(a, c.s, C.v)

def dflt(p, q=mk(8)):
    q += "d"
    return q
def t8():
    print(dflt(1))
    print(dflt(1))

def t9():
    a = mk(9)
    l = []
    l.append(a)
    l.insert(0, a)
    l.extend([a])
    m = {}
    m[a] = a
    m.setdefault("k", a)
    s = set()
    s.add(a)
    a += "@"
    print(a, l, m, s)

def t10():
    a = mk(10)
    l = [0, 0]
    l[0] = a
    l[1] = a
    x, y = a, a
    a += "$"
    print(a, l, x, y)

def ret_in(a):
    return a
def t11():
    a = mk(11)
    b = ret_in(a)
    a += "%"
    print(a, b)
    c = str(a)
    a += "^"
    print(a, c)

t1(); t2(); t3(); t4(); t5(); t6(); t7(); t8(); t9(); t10(); t11()
