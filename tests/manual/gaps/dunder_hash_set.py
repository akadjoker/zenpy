class C:
    def __init__(self, v): self.v = v
    def __eq__(self, o): return self.v == o.v
    def __hash__(self): return hash(self.v)
print(len({C(1), C(1), C(2)}), {C(1): "a"}[C(1)])
