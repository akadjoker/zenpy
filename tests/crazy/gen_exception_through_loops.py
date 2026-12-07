def inner():
    yield 1
    raise KeyError("k")
def outer():
    for x in inner():
        yield x
r = []
try:
    for v in outer():
        r.append(v)
except KeyError:
    r.append("KeyError")
print(r)
