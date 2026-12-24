class C:
    def __bool__(self): return False
print(bool(C()), "y" if C() else "n", not C())
