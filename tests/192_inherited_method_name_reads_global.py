# In a class body an inherited method name reads the module global, as in Python.
speed = 4
class A:
    def speed(self):
        return 1
class B(A):
    limit = speed
assert B().limit == 4 and B().speed() == 1
print("ok")
