class C:
    def __init__(self): self.v = 0
    def __iadd__(self, o):
        self.v += o * 10
        return self
c = C(); d = c; c += 1
print(c.v, d.v)
