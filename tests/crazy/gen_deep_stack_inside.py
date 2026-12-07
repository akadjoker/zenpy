# expect: out|RecursionError
# A generator has its own 256-register stack: recursion inside it stops near 60 levels with RecursionError
# (CPython: 1000). Documented limit; 50 levels fit.
def g():
    def rec(n):
        return 0 if n == 0 else 1 + rec(n - 1)
    yield rec(50)
print(list(g()))
