# expect: cannot unpack non-iterable It object
class It:
    def __init__(self):
        self.v = 1

def f():
    a, b = It()
    return a

f()
