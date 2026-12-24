class M:
    def __init__(self): self.k = {"ab": 1}
    def keys(self): return self.k.keys()
    def __getitem__(self, i): return self.k[i]
print(dict(M()))
