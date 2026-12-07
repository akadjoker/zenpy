M = 9223372036854775807
r = list(range(10))
print(r[-M:M], r[M:], r[::M], r[::-M])
print(list(range(M - 1, M + 0)), list(range(-M - 1, -M + 1)))
