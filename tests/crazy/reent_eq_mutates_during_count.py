class A:
    def __eq__(self, o):
        xs.pop()
        return True
xs = [A(), A(), A(), A()]
print(xs.count(1), len(xs))
