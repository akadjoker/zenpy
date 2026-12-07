d = {}
for i in range(50000):
    d["k" + str(i)] = i
print(sum(d["k" + str(i)] for i in range(0, 50000, 997)))
