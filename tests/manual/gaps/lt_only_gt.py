class C:
    def __init__(self, v): self.v = v
    def __lt__(self, o): return self.v < o.v
print(C(2) > C(1), C(1) > C(2))
try:
    print(C(1) <= C(2))
except TypeError:
    print("TypeError")
