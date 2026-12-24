import itertools
def chunks(rows):
    return list(map(iter, rows))
print(list(itertools.islice("abc", 2)))
