class C:
    def __repr__(self): return "C!"
class D:
    def __str__(self): return "Dstr"
print(C(), [C()], str(C()), f"{C()}", D(), f"{D()!s}", "%s %r" % (C(), C()))
