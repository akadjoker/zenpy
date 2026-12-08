# expect: sum() adds numbers and lists only
class V:
    def __init__(self, x):
        self.x = x
    def __radd__(self, o):
        return V(self.x + o)
print(sum([V(1), V(2)]))
