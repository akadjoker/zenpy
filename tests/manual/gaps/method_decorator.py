def deco(f):
    def w(self): return f(self) + 1
    return w
class C:
    @deco
    def v(self): return 1
print(C().v())
