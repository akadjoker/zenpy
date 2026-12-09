# expect: 'yield' needs a value here
def g():
    yield

print(list(g()))
