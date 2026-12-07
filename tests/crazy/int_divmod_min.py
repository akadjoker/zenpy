# expect: out|OverflowError
m = -9223372036854775807 - 1
q, r = divmod(m, -1)
print(q, r)
