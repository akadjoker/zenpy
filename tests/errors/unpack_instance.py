# expect: cannot unpack non-iterable It object
class It:
    def __iter__(self):
        yield 1

a, b = It()
