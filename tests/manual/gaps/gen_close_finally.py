def g():
    try:
        yield 1
        yield 2
    finally:
        print("fin")
for x in g():
    pass
print(list(zip(g(), [1, 2, 3])))
