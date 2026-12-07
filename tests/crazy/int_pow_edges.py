print(2 ** 62, (-2) ** 63, 0 ** 0, (-1) ** 1000001, 1 ** 10000000000)
print(2 ** -1, 0.5 ** 2)
try:
    print(0 ** -1)
except ZeroDivisionError:
    print("0 ** -1")
print(pow(3, 4, 5), pow(-3, 3, 7), pow(2, 0, 1))
try:
    print(pow(2, 3, 0))
except ValueError:
    print("pow mod 0")
