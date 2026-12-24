class A:
    def __init__(self):
        return 5
try:
    A()
    print("made")
except TypeError:
    print("TypeError")
