import functools
@functools.cache
def f(n): return n
print(f(2))
