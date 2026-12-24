def f(a, *, b=2): return a + b
print(f(1, b=5))
try:
    print(f(1, 5))
except TypeError:
    print("TypeError")
