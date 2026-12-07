class A:
    def __init__(self, v):
        self.v = v
    def get(self):
        return self.v + 1
class B(A):
    def get(self):
        return super().get() * 2
def gen(n):
    for i in range(n):
        yield i
try:
    print(B(3).get(), sum(gen(4)), [x for x in gen(3)])
except Exception as e:
    print("err", e)
