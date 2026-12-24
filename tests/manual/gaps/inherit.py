class A:
    k = "A"
    def __init__(self, x=1): self.x = x
    def who(self): return self.k + str(self.x)
    def call(self): return self.who()
class B(A):
    k = "B"
class C(B):
    def who(self): return "C>" + super().who()
print(B().call(), C(3).call(), A.who(C(2)), isinstance(C(), A), type(C()).__name__)
