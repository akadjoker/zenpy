# expect: out|AttributeError|TypeError
def g():
    x = yield 1
    print("got", x)
    yield x * 2
it = g()
print(next(it))
print(it.send(21))
