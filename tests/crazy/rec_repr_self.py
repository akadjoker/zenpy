# expect: RecursionError
class A:
    def __repr__(self):
        return repr(self)
print(repr(A()))
