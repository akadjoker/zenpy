class A:
    def __eq__(self, o):
        raise IndexError("eq")
try:
    [A()] == [A()]
except IndexError:
    print("IndexError")
try:
    print(A() in [1, 2])
except IndexError:
    print("IndexError2")
try:
    print([1, 2].count(A()))
except IndexError:
    print("IndexError3")
