# expect: Cannot assign to this expression.
with open('x') as f():
    pass
