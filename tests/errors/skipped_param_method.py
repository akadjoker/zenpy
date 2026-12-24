# expect: [line 10] Error at '(': TypeError: K.f() missing 1 required positional argument: 'b'
class K:
    def f(self, a, b, c=1):
        return a + b + c

    def g(self):
        return 0

    def h(self):
        return self.f(1, c=2)


print(K().h())
