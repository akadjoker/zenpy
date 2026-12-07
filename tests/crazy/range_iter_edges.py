M = 9223372036854775807
m = -M - 1
print(list(range(M - 2, M)))
print(list(range(m, m + 3)))
print(list(range(M - 3, M, 2)))
print(list(range(m + 3, m, -2)))
c = 0
for i in range(M - 5, M, 3):
    c += 1
print(c)
for i in range(m + 5, m, -3):
    c += 1
print(c)
