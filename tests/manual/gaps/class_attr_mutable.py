class A:
    xs = []
    n = 0
    def add(self, v):
        self.xs.append(v)
        self.n += 1
a = A(); b = A()
a.add(1)
print(b.xs, a.n, b.n, A.xs, A.n)
