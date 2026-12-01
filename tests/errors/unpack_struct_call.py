# expect: cannot unpack non-iterable
class It:
    pass

class Sub(It):
    def make(self):
        return 1

x = Sub()
a, b = x.make()
