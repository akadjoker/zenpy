class N:
    def __int__(self): return 3
    def __float__(self): return 3.0
print(int(N()), float(N()))
