# expect: out|OverflowError
m = -9223372036854775807 - 1
M = 9223372036854775807
print(len(range(m, M)))
