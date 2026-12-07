# expect: out|RecursionError
# Two lists that each hold themselves: zen takes the cycle as equal (True), CPython overflows its recursion.
a = [1]
a.append(a)
b = [1]
b.append(b)
print(a == a)
print(a == b)
