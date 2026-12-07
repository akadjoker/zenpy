junk = []
for i in range(30000):
    junk.append([str(i), {"k": i}])
    if len(junk) > 200:
        junk = []
total = 100
