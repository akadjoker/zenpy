d = {1: 1, 2: 2}
try:
    for k in d:
        d[k + 10] = 0
except RuntimeError:
    print("RuntimeError")
print(len(d))
