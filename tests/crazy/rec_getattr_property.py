# expect: RecursionError
class A:
    def x(self):
        return self.x()
print(A().x())
