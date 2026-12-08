# A string on the left of % always formats; the right operand's __rmod__ is not asked (as in Python).
# It was: "%r" % obj returned whatever obj.__rmod__ returned.
class D:
    def __repr__(self):
        return "D!"

    def __str__(self):
        return "dee"

    def __rmod__(self, o):
        return "rmod"

assert "%r" % D() == "D!"
assert "%s|%s" % (D(), 3) == "dee|3"
assert 5 % D() == "rmod"
print("ok")
