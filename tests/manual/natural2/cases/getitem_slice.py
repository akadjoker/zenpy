class V:
    def __init__(self): self.v = [1, 2, 3]
    def __getitem__(self, i): return self.v[i]
print(V()[1:])
