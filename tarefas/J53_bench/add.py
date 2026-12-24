# J53: integer add/sub heavy (ADD, SUB, ADDI, SUBI, ADDK, SUBK, RSUBK, +=), no overflow
def run(n):
    s = 0
    t = 0
    i = 0
    while i < n:
        s = s + i          # ADD
        t = t - i          # SUB
        a = i + 5          # ADDI
        b = i - 3          # SUBI
        c = i + 100003     # ADDK
        d = 100003 - i     # RSUBK
        s += a - b         # SUB, ADD_AUG
        t -= c + d         # ADD, SUB_AUG
        i += 1
    return s ^ t

total = 0
for r in range(20):
    total = total + run(1000000 + r)
print(total)
