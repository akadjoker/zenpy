# expect: __setattr__ is not supported
class S:
    def __setattr__(self, k, v):
        pass
