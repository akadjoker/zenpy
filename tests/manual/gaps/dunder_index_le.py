class C:
    def __init__(self, v): self.v = v
    def __le__(self, o): return self.v <= o.v
print(C(1) <= C(2), C(3) >= C(2))
