# expect: __isub__ is not supported
class V:
    def __isub__(self, o):
        return self
