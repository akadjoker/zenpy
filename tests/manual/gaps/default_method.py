class C:
    def f(self, x, acc=[]):
        acc.append(x); return len(acc)
a = C(); b = C()
print(a.f(1), b.f(2))
def mk(i):
    def f(v=i): return v
    return f
print(mk(1)(), mk(2)())
