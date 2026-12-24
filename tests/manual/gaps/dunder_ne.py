class C:
    def __ne__(self, o): return False
print(C() != C())
