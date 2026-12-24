class C:
    def __getitem__(self, i):
        if i > 1: raise IndexError
        return i
print(list(C()))
