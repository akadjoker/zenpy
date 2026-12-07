class A:
    def __eq__(self, o):
        xs.clear()
        return False
xs = [A(), A(), A(), 1, 2]
print(5 in xs, len(xs))
