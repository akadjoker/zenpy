# 64-bit ints through //, %, struct and int defaults (were truncated to int32).
import struct
a = 10 ** 12
assert a // 1 == 1000000000000 and a // 7 == 142857142857 and -a // 3 == -333333333334
x = 5
assert x % 4294967296 == 5 and (2 ** 40) % 3000000000 == 1511627776 and -7 % 3000000000 == 2999999993
assert 7 % -3 == -2 and -7 % 3 == 2 and 7.5 % -2 == -0.5
# INT64_MIN // -1 and % -1 used to kill the process with SIGFPE
m = -9223372036854775807 - 1
neg = -1
assert m % neg == 0 and m % -1 == 0
q = m // neg   # overflows int64: wraps like the other int ops
assert q == m
h = 2166136261
for v in range(100):
    h = ((h ^ v) * 16777619) % 4294967296
assert h == 3726872593
assert struct.unpack("<I", struct.pack("<I", 4000000000))[0] == 4000000000
assert struct.unpack("<q", struct.pack("<q", 10 ** 15))[0] == 10 ** 15
assert struct.unpack("<Q", struct.pack("<Q", 10 ** 15))[0] == 10 ** 15
def f(x=4294967296, y=-4294967297):
    return x + y
assert f() == -1
print("ok")
