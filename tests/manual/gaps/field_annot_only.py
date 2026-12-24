class A:
    x: int
    def f(self): return hasattr(self, "x")
print(A().f())
