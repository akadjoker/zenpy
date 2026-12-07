# The .out is zen's: past 64 bits it raises where CPython has big ints (and no unicode digits, json 1e400).
n = float("nan")
i = float("inf")
for f in (int, round):
    for x in (n, i, -i):
        try:
            print(f(x))
        except (ValueError, OverflowError) as e:
            print(type(e).__name__)
import math
for x in (n, i, -i, 1e300):
    for g in (math.floor, math.ceil, math.trunc):
        try:
            print(g(x))
        except (ValueError, OverflowError) as e:
            print(type(e).__name__)
