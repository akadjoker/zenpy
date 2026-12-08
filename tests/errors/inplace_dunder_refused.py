# expect: __iadd__ is not supported: zenpy runs '+=' through the binary operator
class V:
    def __init__(self, x):
        self.x = x

    def __add__(self, o):
        return V(self.x + o.x)

    def __iadd__(self, o):
        self.x += o.x
        return self

a = V(1)
b = a
a += V(10)
print(b.x)
