class A:
    def __repr__(self):
        raise ValueError("r")
try:
    print([A()])
except ValueError:
    print("ValueError")
try:
    print(f"{A()!r}")
except ValueError:
    print("ValueError2")
