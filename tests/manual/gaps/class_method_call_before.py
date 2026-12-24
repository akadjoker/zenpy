class A:
    def a(self): return self.b()
    def b(self): return 1
print(A().a())
