class A:
    def __str__(self):
        xs.clear()
        return "a"
xs = [A(), A()]
try:
    print("-".join([str(x) for x in xs]))
except Exception as e:
    print(type(e).__name__)
