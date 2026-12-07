# A call with keywords to a method the receiver does not have is an AttributeError, as without keywords
# (`None.sort(key=f)` was a TypeError about the keyword).
def f(x):
    return x

class C:
    def m(self, a=1):
        return a

def kind(call):
    try:
        call()
    except AttributeError as e:
        return "AttributeError"
    except TypeError:
        return "TypeError"
    return "none"

for call in [lambda: None.sort(key=f), lambda: (5).sort(key=f), lambda: (5.0).foo(key=f), lambda: True.foo(a=1),
             lambda: "s".nothing(key=f), lambda: [1].nothing(key=f), lambda: {}.nothing(key=f),
             lambda: set().nothing(key=f), lambda: C().nothing(key=f), lambda: C.nothing(key=f),
             lambda: f.nothing(key=f), lambda: range(3).nothing(key=f), lambda: (1, 2).nothing(key=f)]:
    assert kind(call) == "AttributeError"
try:
    None.sort(key=f)
except AttributeError as e:
    assert str(e) == "'NoneType' object has no attribute 'sort'", str(e)
# a method the type has, given a keyword it does not take, is still a TypeError
assert kind(lambda: [1].append(x=1)) == "TypeError"
assert kind(lambda: "a b".split(nothing=1)) == "TypeError"
assert C().m(a=3) == 3 and sorted([3, 1], key=f) == [1, 3]
print("ok")
