# expect: out|OverflowError
print(len(range(0, 9223372036854775807, 2)))
