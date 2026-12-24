d = {1: 2, 2: 3}
print(sorted(d.keys() & {1}), sorted(d.keys() - {1}))
