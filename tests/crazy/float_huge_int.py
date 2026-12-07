# The .out is zen's: past 64 bits it raises where CPython has big ints (and no unicode digits, json 1e400).
print(int(1e18), int(-9.2e18))
for x in (9.3e18, -9.3e18, 1e19, 2.0 ** 63, -2.0 ** 63):
    try:
        print(int(x))
    except OverflowError:
        print("OverflowError")
