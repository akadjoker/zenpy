class C:
    _v = 0
    @property
    def v(self): return self._v
    @v.setter
    def v(self, x): self._v = x * 2
c = C(); c.v = 4
print(c.v)
