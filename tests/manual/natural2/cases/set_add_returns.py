seen = set()
print([x for x in [1, 2, 1, 3] if not (x in seen or seen.add(x))])
print(set().add(1))
