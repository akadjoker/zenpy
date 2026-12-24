# expect: methods and class attributes cannot be added or changed at runtime
class A:
    i = 1

k = A
k.novo = lambda self: 1
print(A().novo())
