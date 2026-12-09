# A generator is named 'generator' by type() and in the messages (it said 'object').
def gen():
    yield 1


g = gen()
print(type(g).__name__)
try:
    g.nope
except AttributeError as e:
    print(e)
print(next(g))
