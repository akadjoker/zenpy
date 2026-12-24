class C:
    def __int__(self): return 5
    def __float__(self): return 2.5
print(int(C()), float(C()))
