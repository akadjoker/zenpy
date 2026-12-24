class C:
    def __init__(self, v): self.v = v
    def __eq__(self, o): return self.v == o
print(C(1) == 1, 1 == C(1), C(1) != 1, 1 != C(1), 1 in [C(1)], C(1) in [1])
