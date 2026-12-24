class C:
    def __contains__(self, x): return x == 1
print(1 in C(), 2 in C(), 2 not in C())
