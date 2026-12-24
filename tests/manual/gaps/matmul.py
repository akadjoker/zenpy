class M:
    def __matmul__(self, o): return 1
print(M() @ M())
