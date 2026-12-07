x = -9223372036854775808
print(x, x + 1, type(x).__name__)
def f(a=-9223372036854775808):
    return a
print(f())
class A:
    v = -9223372036854775808
print(A.v, -0x8000000000000000, 0x7fffffffffffffff, -  9223372036854775808)
