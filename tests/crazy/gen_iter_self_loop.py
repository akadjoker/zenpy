# expect: RuntimeError|ValueError
def g():
    for x in it:
        yield x
it = g()
list(it)
