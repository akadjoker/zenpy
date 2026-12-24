class C:
    def __len__(self): return 0
print(len(C()), bool(C()), "y" if C() else "n")
