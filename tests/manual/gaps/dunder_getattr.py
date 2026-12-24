class C:
    def __getattr__(self, n): return n.upper()
print(C().abc)
