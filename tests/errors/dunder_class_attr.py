# expect: '.__class__' is not supported; use type(obj)
class A:
    pass
print(A().__class__.__name__)
