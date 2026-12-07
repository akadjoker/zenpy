# expect: out|ValueError
class A:
    def __eq__(self, o):
        xs.append(A())
        return len(xs) > 50
xs = [A()]
print(xs.index(7), len(xs))
