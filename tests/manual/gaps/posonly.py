def f(a, /, b): return a - b
print(f(5, 1))
try:
    print(f(a=5, b=1))
except TypeError:
    print("TypeError")
