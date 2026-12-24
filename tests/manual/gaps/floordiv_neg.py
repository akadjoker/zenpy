for a in (7, -7):
    for b in (2, -2):
        print(a // b, a % b, divmod(a, b), a / b)
for a in (7.5, -7.5):
    for b in (2, -2):
        print(a // b, a % b)
print(-1 % 1.0, 5 % -5, -0.0, 0.0 == -0.0, 1e300*1e10, -7 // 2.0, divmod(7.5, -2))
