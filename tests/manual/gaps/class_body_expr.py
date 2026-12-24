class C:
    xs = [1, 2]
    n = len(xs)
    def f(self): return self.n
print(C().f())
