# Every operator hook, reflected and in place, with NotImplemented, inheritance and containers that call back.
class M:
    def __init__(self, v): self.v = v
    def __repr__(self): return "M(%r)" % (self.v,)
    def __add__(self, o): return M(self.v + o.v) if isinstance(o, M) else M(self.v + o) if isinstance(o, int) else NotImplemented
    def __radd__(self, o): return M(("r", o, self.v)) if not isinstance(o, str) else NotImplemented
    def __sub__(self, o): return ("sub", self.v, o)
    def __rsub__(self, o): return ("rsub", o, self.v)
    def __mul__(self, o): return M(self.v * o)
    __rmul__ = __mul__
    def __truediv__(self, o): return ("div", o)
    def __floordiv__(self, o): return ("fdiv", o)
    def __mod__(self, o): return ("mod", o)
    def __pow__(self, o): return ("pow", o)
    def __rpow__(self, o): return ("rpow", o)
    def __matmul__(self, o): return ("mat", o)
    def __and__(self, o): return ("and", o)
    def __or__(self, o): return ("or", o)
    def __ror__(self, o): return ("ror", o)
    def __xor__(self, o): return ("xor", o)
    def __lshift__(self, o): return ("shl", o)
    def __rshift__(self, o): return ("shr", o)
    def __neg__(self): return M(-self.v)
    def __pos__(self): return "pos"
    def __invert__(self): return "inv"
    def __abs__(self): return "abs"
    def __eq__(self, o): return isinstance(o, M) and self.v == o.v
    def __hash__(self): return hash(self.v)
    def __lt__(self, o): return self.v < o.v
    def __le__(self, o): return ("le",)
    def __bool__(self): return self.v != 0
    def __int__(self): return 42
    def __float__(self): return 4.5
    def __index__(self): return 2
    def __len__(self): return 3
    def __contains__(self, x): return x == self.v
    def __getitem__(self, k): return ("get", k)
    def __setitem__(self, k, v): log.append((k, v))
    def __delitem__(self, k): log.append(("del", k))
    def __call__(self, *a, **k): return a, k
    def __iadd__(self, o): self.v += 100; return self
    def __format__(self, spec): return "<" + spec + ">"
log = []
m = M(5)
print(m + 1, 1 + m, m + M(2), m - 1, 1 - m, m * 2, 2 * m, m / 1, m // 2, m % 3, m ** 2, 2 ** m, m @ 1, m & 1, m | 2, 3 | m, m ^ 1, m << 1, m >> 2)
print(-m, +m, ~m, abs(m), m == M(5), m != M(5), m < M(6), m > M(6), bool(m <= 3), not m, bool(M(0)), int(m), float(m), [9, 8, 7][m], len(m), 5 in m, 6 not in m)
print(m[1], m[1:2], m[::3], m[1, 2], m["a", 1:2], m(1, k=2), f"{m:>9}|{m!r}|{m:}", "{:x}".format(m), sum([M(1), M(2)], M(0)))
m[1] = 2; m[1:2] = 3; del m[0]; print(log)
k = m; m += 1; print(k is m, m); t = M(1); t -= 1; print(t); u = M(3); u *= 3; print(u)
for bad in (lambda: M(1) + "s", lambda: "s" + M(1), lambda: M(1) + None, lambda: [] + M(1), lambda: M(1) >> None, lambda: {} + 1, lambda: [1] < 2, lambda: -"a", lambda: 1 in 5, lambda: None[0], lambda: (5)(), lambda: [1][1.0], lambda: len(3)):
    try: print("->", bad())
    except TypeError as e: print("TypeError", e)
class A:
    def __add__(self, o): return "A.add"
    def __eq__(self, o): return "A.eq"
    def __lt__(self, o): return NotImplemented
    def __gt__(self, o): return "A.gt"
class B(A):
    def __radd__(self, o): return "B.radd"
    def __eq__(self, o): return NotImplemented
print(B() + A(), bool(A() == B()), bool(A() < A()))
class Seq:
    def __init__(self, n): self.n = n
    def __getitem__(self, i):
        if i >= self.n: raise IndexError(i)
        return i * i
print(list(Seq(5)), 9 in Seq(5), 8 in Seq(5), [*Seq(3)], max(Seq(4)), tuple(zip(Seq(3), Seq(9))), dict(enumerate(Seq(2))), sorted(Seq(4), reverse=True))
class Attr:
    def __init__(self): self.d = {}
    def __getattr__(self, n):
        if n.startswith("no"): raise AttributeError(n)
        return self.d.get(n, "?" + n)
a = Attr(); a.d["x"] = 1; a.y = a.x; print(a.x, a.y, a.z, getattr(a, "nope", "dflt"), hasattr(a, "nox"), hasattr(a, "w")); del a.y; print(a.y)
print(7 // -2, -7 // 2, 7 % -3, -7 % 3, -7.5 % 2, 7.5 // -2, 2 ** 10, 2 ** -2, (-8) ** 2, 1 / 3, 10 / 5, 3 * 1.5, 1e300 * 1e10, -5 >> 1, 5 & -2, ~0, 1 < 2 == 2 != 3, True + True, 3 == 3.0, 0.1 + 0.2 == 0.3, round(-2.5), round(3.14159, 3), divmod(-7, 3), divmod(7.5, 2))
print(min(3, 1.5), max("b", "ab"), (1, 2) < (1, 2, 0), [1, [2, 3]] == [1, [2, 3]], {1: 2, 3: 4} == {3: 4, 1: 2}, "a" < "b" <= "b", None == 0, {1, 2} > {1}, "" or [] or 0 or "end", 1 and "" and 2)
