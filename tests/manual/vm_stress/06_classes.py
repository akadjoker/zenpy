# Inheritance chains, super in every place, class bodies with code, properties, methods as values, instances with many or changing fields.
class Base:
    kinds = {}
    limit = 3
    def __init_subclass__(cls, **kw):
        super().__init_subclass__()
        Base.kinds[cls.__name__] = kw
    def __new__(cls, *a, **k):
        o = super().__new__(cls)
        o.made = cls.__name__
        return o
    def __init__(self, n=0): self.n = n; self.setup()
    def setup(self): self.trail = ["Base"]
    def who(self): return "Base"
    @classmethod
    def build(cls, *a): return cls(*a)
    @staticmethod
    def twice(x): return x * 2
    @property
    def size(self): return self.n
    @size.setter
    def size(self, v): self.n = min(v, self.limit)
    @size.deleter
    def size(self): self.n = -1
class Mid(Base, tag="mid"):
    limit = 10
    def setup(self): super().setup(); self.trail += ["Mid"]
    def who(self): return "Mid<" + super().who()
class Leaf(Mid, tag="leaf"):
    table = [i * i for i in range(5)]
    def extra(self): return self.table[-1]
    _name = "q"
    limit = Mid.limit * 2
    def __init__(self, *a): super().__init__(*a); self.trail.append("Leaf")
    def who(self): f = super().who; return "Leaf<" + f()
    @classmethod
    def build(cls, *a): r = super().build(*a); r.cm = True; return r
    size = property(lambda self: self.n * 100, lambda self, v: setattr(self, "n", v))
objs = [Base(1), Mid.build(5), Leaf.build(7)]
for o in objs:
    b = o.size; o.size = 99; c = o.size
    print(o.made, o.who(), o.trail, b, c, o.twice(4), type(o).__mro__[0].__name__, isinstance(o, Mid), sorted(vars(o)))
print(Base.kinds, Leaf._name, objs[2].extra(), Leaf.table)
o = objs[0]; del o.size; print(o.size)
w = [x.who for x in objs]; print([f() for f in w], Base.who(objs[2]), Mid.who(objs[2]), objs[0].who == objs[0].who)

class Bag: pass
b = Bag()
for i in range(200): setattr(b, "f%d" % i, i)
for i in range(0, 200, 2): delattr(b, "f%d" % i)
b.f0 = "again"; print(len(vars(b)), b.f0, b.f199, hasattr(b, "f2"), sum(v for v in vars(b).values() if isinstance(v, int)))
bags = [Bag() for _ in range(50)]
for i, x in enumerate(bags):
    if i % 2: x.a, x.b = i, 1
    else: x.b, x.a = 2, i
    if i % 5 == 0: x.c = 3
def read(x): return x.a * 10 + x.b + getattr(x, "c", 0)
print(sum(read(x) for x in bags), read(bags[5]), read(bags[6]))
def hot(x, n):
    s = 0
    for _ in range(n): s += x.step()
    return s
class S1:
    def step(self): return 1
class S2:
    def __init__(self): self.k = 0
    def step(self): self.k += 1; return self.k
class S3(S1):
    def step(self): return super().step() + 1
print([hot(c(), 50) for c in (S1, S2, S3, S1, S3)]); print(hot(S1(), 3), hot(S3(), 3))
def factory(n):
    class C:
        val = n
        def get(self): return n + self.val
        class In:
            def up(self): return n * 10
    return C
cs = [factory(i) for i in range(4)]; print([c().get() for c in cs], [c.In().up() for c in cs], cs[0] is cs[1], cs[0].__name__)
class Cnt:
    total = 0
    def __init__(self): Cnt.total += 1; self.__priv = Cnt.total
    def get(self): return self.__priv
    def __iter__(self): yield from range(self.__priv)
    def __enter__(self): return self.__priv
    def __exit__(self, *a): Cnt.total -= 1
with Cnt() as a, Cnt() as c2: print(a, c2, Cnt.total)
print(Cnt.total, [*Cnt()], Cnt().get(), hasattr(Cnt(), "_Cnt__priv"))
class D(dict):
    def __missing__(self, k): self[k] = r = k * 2; return r
    def total(self): return sum(self.values())
d = D(a=1) if False else D(); print(d[3], d[4], d.total(), len(d), 3 in d, isinstance(d, dict))
class LL(list):
    def push(self, x): self.append(x); return self
l = LL([3, 1]); print(l.push(2).push(0), sorted(l), len(l), l[1:], [*l], l == [3, 1, 2, 0])
for bad in ("objs[0].zip", "Leaf(1, 2, 3)", "super()", "None.x", "Base.who()"):
    try: eval(bad) if False else {"objs[0].zip": lambda: objs[0].zip, "Base.nope": lambda: Base.nope, "Leaf(1, 2, 3)": lambda: Leaf(1, 2, 3), "Base().size()": lambda: Base().size(), "None.x": lambda: None.x}[bad]()
    except (AttributeError, TypeError, KeyError) as e: print(type(e).__name__, e if "takes" not in str(e) else "")
