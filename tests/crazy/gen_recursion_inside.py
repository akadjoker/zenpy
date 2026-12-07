# expect: RecursionError
def g():
    def rec(n):
        return rec(n + 1)
    yield rec(0)
list(g())
