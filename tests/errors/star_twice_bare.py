# expect: * argument may appear only once
class C:
    def m(self, *, *x):
        return x
