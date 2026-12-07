# The .out is zen's: past 64 bits it raises where CPython has big ints (and no unicode digits, json 1e400).
print(round(2.5), round(3.5), round(-2.5), round(0.5), round(1.5))
print(round(2.675, 2), round(1e300, 2), round(123456, -2), round(-0.0))
for x in (1e300, -1e300):
    try:
        print(round(x))
    except OverflowError:
        print("OverflowError")
print(round(5, -1), round(15, -1), round(25, -1))
