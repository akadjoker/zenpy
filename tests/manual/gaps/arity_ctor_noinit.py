class C: pass
try:
    C(1, 2)
    print("made")
except TypeError:
    print("TypeError")
