class C:
    def __eq__(self, o): return True
try:
    s = {C(), C()}
    print(len(s))
except TypeError:
    print("TypeError")
