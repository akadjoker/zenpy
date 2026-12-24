class A:
    def __init__(self):
        self.v = 1
        self.setup()
    def setup(self): self.w = 2
class B(A):
    def setup(self):
        self.w = self.v + 10
print(B().w)
