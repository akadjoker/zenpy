# expect: RecursionError
class A:
    def __bool__(self):
        return bool(self)
if A():
    print("t")
