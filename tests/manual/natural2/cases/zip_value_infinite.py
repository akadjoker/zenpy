def gen():
    while True:
        yield 1
print(list(zip(gen(), range(2))))
