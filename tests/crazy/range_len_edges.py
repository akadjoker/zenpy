# expect: out|OverflowError
m = -9223372036854775807 - 1
M = 9223372036854775807
for r in (range(0, M, 2), range(M, 0, -2), range(m, 0, 1 << 62), range(0, M, M), range(M - 1, M), range(m, m + 3), range(5, 0), range(0, 5, -1)):
    print(len(r), r[0] if len(r) else None, r[-1] if len(r) else None)
