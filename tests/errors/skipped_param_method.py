# expect: [line 10] Error at '(': K.f(): falta o argumento 'b' (sem valor por omissão)
class K:
    def f(self, a, b, c=1):
        return a + b + c

    def g(self):
        return 0

    def h(self):
        return self.f(1, c=2)


print(K().h())
