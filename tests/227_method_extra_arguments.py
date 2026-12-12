# A method that takes no arguments refuses one (bugs 136, 143). Expected values from CPython 3.
def refused(f):
    try:
        f()
    except TypeError:
        return True
    return False


s = "aBc d"
lst = [3, 1, 2]
dct = {"a": 1, "b": 2}
st = {1, 2}

assert refused(lambda: s.upper(1))
assert refused(lambda: s.lower(1, 2))
assert refused(lambda: s.title(1))
assert refused(lambda: s.capitalize(1))
assert refused(lambda: s.swapcase(1))
assert refused(lambda: s.isalpha(1))
assert refused(lambda: s.isdigit(1))
assert refused(lambda: s.isalnum(1))
assert refused(lambda: s.isspace(1))
assert refused(lambda: s.isupper(1))
assert refused(lambda: s.islower(1))
assert refused(lambda: lst.copy(9))
assert refused(lambda: lst.reverse(1))
assert refused(lambda: lst.clear(1))
assert refused(lambda: lst.pop(0, 1))
assert refused(lambda: lst.sort(1, 2))
assert refused(lambda: dct.keys(1))
assert refused(lambda: dct.values(1))
assert refused(lambda: dct.items(1))
assert refused(lambda: dct.copy(5))
assert refused(lambda: st.copy(1))

import os
import random

assert refused(lambda: random.randint(1, 2, 3))
assert refused(lambda: random.randrange(1, 2, 1, 4))
assert refused(lambda: random.uniform(1, 2, 3))
assert refused(lambda: random.choice([1], 2))
assert refused(lambda: random.shuffle([1], 2))
assert refused(lambda: random.sample([1], 1, 2))
assert refused(lambda: random.seed(1, 2, 3))
assert refused(lambda: os.getcwd(1))

# the right calls are the same as before
random.seed(7)
assert 1 <= random.randint(1, 6) <= 6
assert 1 <= random.randrange(1, 6, 1) <= 5
assert 1 <= random.uniform(1, 2) <= 2
assert random.choice([4]) == 4
xs = [1, 2, 3]
random.shuffle(xs)
assert sorted(xs) == [1, 2, 3]
assert len(random.sample([1, 2, 3], 2)) == 2
random.seed(1, 2)
r = random.Random(5)
assert 1 <= r.randint(1, 3) <= 3
assert isinstance(os.getcwd(), str)
assert s.upper() == "ABC D"
assert s.lower() == "abc d"
assert s.title() == "Abc D"
assert s.capitalize() == "Abc d"
assert s.swapcase() == "AbC D"
assert "abc".isalpha() and "12".isdigit() and "a1".isalnum() and " ".isspace()
assert "AB".isupper() and "ab".islower()
assert not "aB".isupper()
c = lst.copy()
c.append(4)
assert lst == [3, 1, 2] and c == [3, 1, 2, 4]
c.reverse()
assert c == [4, 2, 1, 3]
assert c.pop() == 3 and c.pop(0) == 4 and c == [2, 1]
c.sort()
assert c == [1, 2]
c.sort(reverse=True)
assert c == [2, 1]
c.sort(key=lambda x: -x)
assert c == [2, 1]
c.clear()
assert c == []
assert sorted(dct.keys()) == ["a", "b"]
assert sorted(dct.values()) == [1, 2]
assert [list(p) for p in sorted(dct.items())] == [["a", 1], ["b", 2]]
e = dct.copy()
e["z"] = 0
assert len(dct) == 2 and len(e) == 3
f = st.copy()
f.add(9)
assert st == {1, 2} and f == {1, 2, 9}
assert sorted(st.union(f)) == [1, 2, 9]


class Own:
    def upper(self, a):
        return a + 1

    def keys(self, a, b):
        return a + b

    def copy(self, a):
        return a * 2

    def pop(self, a, b):
        return a - b


o = Own()
assert o.upper(1) == 2 and o.keys(1, 2) == 3 and o.copy(4) == 8 and o.pop(5, 1) == 4
print("ok")
