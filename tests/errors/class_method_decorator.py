# expect: Decorators on methods other than @staticmethod and @classmethod
def logged(fn):
    return fn


class P:
    def a(self):
        return 1

    @logged
    def make(self):
        return 7

print(P().make())
