class A:
    def __eq__(self, o):
        xs.clear()
        return False
xs = [A(), A(), 3]
try:
    xs.remove(3)
except ValueError:
    print("ValueError")
print(len(xs))
