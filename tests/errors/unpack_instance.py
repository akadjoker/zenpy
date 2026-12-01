# expect: cannot unpack non-iterable It object
class It:
    def go(self):
        return 1

a, b = It()
