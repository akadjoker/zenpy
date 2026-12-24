class C:
    def __abs__(self): return 7
    def __format__(self, s): return "fmt" + s
print(f"{C():x}")
print(abs(C()))
