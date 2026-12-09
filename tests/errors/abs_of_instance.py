# expect: abs() does not call __abs__ in zenpy: call the method, x.__abs__()
class V:
    def __init__(self, x):
        self.x = x
    def __abs__(self):
        return V(abs(self.x))
print(abs(V(-1)).x)
