class A: pass
try:
    print(A().nope)
except AttributeError:
    print("AttributeError")
