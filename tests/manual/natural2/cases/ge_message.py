class C:
    def __lt__(self, o): return True
try:
    C() >= C()
except TypeError as e:
    print(e)
