class C:
    def m(self, a): return a
def f(a): return a
for bad in (lambda: C().m(), lambda: C().m(1, 2), lambda: f(1, 2), lambda: (lambda: 0)(1)):
    try:
        print(bad())
    except TypeError:
        print("TypeError")
