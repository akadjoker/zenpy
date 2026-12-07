# expect: RecursionError
class A:
    def __lt__(self, o):
        return self < o
sorted([A(), A(), A()])
