class A:
    def __init__(self): self.n = 0
    def inc(self): self.n += 1
a = A(); f = a.inc; f(); f()
print(a.n)
fs = [a.inc for _ in range(2)]
for g in fs: g()
print(a.n)
