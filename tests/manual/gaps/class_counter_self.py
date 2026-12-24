class A:
    n = 0
    def inc(self):
        self.n += 1
        return self.n
a = A()
print(a.inc(), A.n, A().n)
