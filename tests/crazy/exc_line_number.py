# The traceback line of a recursive __eq__ was 0.
class A:
    def __eq__(self, o):
        return self == o
def f():
    return A() == A()
f()
