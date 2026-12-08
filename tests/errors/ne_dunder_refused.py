# expect: __ne__ is not supported: zenpy computes '!=' as 'not __eq__'
class P:
    def __init__(self, v):
        self.v = v

    def __ne__(self, o):
        return self.v != o.v

print(P(1) != P(1))
