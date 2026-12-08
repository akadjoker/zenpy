# expect: Decorators on methods (@staticmethod, @classmethod, @property, ...) are not supported inside a class
class P:
    def a(self):
        return 1

    @staticmethod
    def make():
        return 7

print(P.make())
