# expect: RecursionError
class A:
    def __add__(self, o):
        return self + o
print(A() + 1)
