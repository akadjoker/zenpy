# expect: A tuple needs parentheses here: write 'yield (a, b)'
def g():
    yield 1, 2

print(list(g()))
