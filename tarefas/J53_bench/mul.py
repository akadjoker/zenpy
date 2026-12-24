# J53: integer multiply heavy (MUL, MULI, MULK), no overflow
def run(n):
    acc = 0
    m = 7
    i = 0
    while i < n:
        a = i * m          # MUL
        b = a * 3          # MULI
        c = i * 100003     # MULK
        acc = acc ^ (a * b) ^ c
        i += 1
    return acc

total = 0
for r in range(20):
    total = total + run(1000000 + r)
print(total)
