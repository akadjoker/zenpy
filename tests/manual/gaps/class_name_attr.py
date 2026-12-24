class C:
    def n(self): return type(self).__name__
print(C.__name__, C().n())
