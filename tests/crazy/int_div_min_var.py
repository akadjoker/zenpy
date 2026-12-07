# expect: out|OverflowError
m = (-9223372036854775807 - 1)
d = -1
for i in range(3):
    print(m // d)
