class C:
    def __init__(self, v): self.v = v
    def __add__(self, o): return C(self.v + (o.v if isinstance(o, C) else o))
    def __radd__(self, o): return C(o + self.v)
    def __rmul__(self, o): return o * self.v
    def __neg__(self): return C(-self.v)
print((C(1) + 2).v, (2 + C(1)).v, 3 * C(2), (-C(5)).v)
c = C(1); c += 4
print(c.v)
