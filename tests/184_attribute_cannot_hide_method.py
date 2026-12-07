# bugs 151: an instance attribute never hides a method. The store that would hide one is an AttributeError; a method
# only a subclass declares is still found through self in the base class.
def raises(fn):
    try:
        fn()
    except AttributeError as e:
        return str(e)
    return ""

class P:
    def shoot(self):
        return "method"

class Q(P):
    pass

def other():
    return "other"

p = P()
q = Q()
msg = "'P.shoot' is a method; zenpy instance attributes cannot hide methods"
assert raises(lambda: setattr(p, "shoot", other)) == msg

def assign():
    p.shoot = other
assert raises(assign) == msg

def assign_sub():
    q.shoot = 1
assert raises(assign_sub) == "'Q.shoot' is a method; zenpy instance attributes cannot hide methods"

def through_alias(o):
    o.shoot = 2
assert raises(lambda: through_alias(p)) != ""
assert p.shoot() == "method" and q.shoot() == "method"
assert getattr(p, "shoot")() == "method"

# other attributes still work, on the instance only
p.free = 3
assert p.free == 3 and not hasattr(q, "free")

# the base sets a name that only a subclass has as a method: fine on a base instance, an error on the subclass one
class Base:
    def setup(self):
        self.name = "x"
        return self.name
    def run(self):
        return self.label()
    def grab(self):
        cb = self.handler
        return cb()

class Child(Base):
    def label(self):
        return "child"
    def handler(self):
        return "h"
    def name(self):
        return "method"

c = Child()
assert c.run() == "child" and c.grab() == "h" and c.name() == "method"
assert raises(c.setup) == "'Child.name' is a method; zenpy instance attributes cannot hide methods"
assert c.name() == "method"
b = Base()
assert b.setup() == "x" and b.name == "x"
assert raises(b.run) != "" and raises(b.grab) != ""

# a callable stored in a field is still called through self
class Holder:
    def __init__(self, f):
        self.cb = f
    def fire(self):
        return self.cb()

assert Holder(other).fire() == "other"

# with the base in another file the subclass is checked when it is made
# (zenpy prints the module's own error and raises ImportError in the importer)
try:
    import mod184_child
    assert False
except ImportError:
    pass
print("ok")
