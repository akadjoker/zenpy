# A tuple prints as one and has its own type; so do the ones the library gives.
import copy
import itertools
import math
import operator
import os
import re
import struct
import sys
from collections import OrderedDict, namedtuple


def show(value, text):
    assert str(value) == text and repr(value) == text and f"{value}" == text and "%s" % (value,) == text, (str(value), text)


t = (1, "a", 2.5)
show(t, "(1, 'a', 2.5)")
show((), "()")
show((1,), "(1,)")
show(((1,), [(2, 3)], {"k": (4,)}), "((1,), [(2, 3)], {'k': (4,)})")
show([1, (2,), []], "[1, (2,), []]")
show({(1, 2): (3, 4)}, "{(1, 2): (3, 4)}")
assert type(t).__name__ == "tuple" and type([1]).__name__ == "list"
assert isinstance(t, tuple) and not isinstance(t, list) and isinstance([], list) and not isinstance([], tuple)
assert isinstance(t, (list, tuple)) and isinstance([], (list, tuple))


# without parentheses, returned, packed
def pair():
    return 1, 2


def several(*args):
    return args


class Box:
    def several(self, *args):
        return args

    def pair(self):
        return self, 1


a = 1, 2
show(a, "(1, 2)")
show(pair(), "(1, 2)")
show(several(), "()")
show(several(1), "(1,)")
show(several(1, 2, 3, 4, 5, 6, 7, 8, 9, 10), "(1, 2, 3, 4, 5, 6, 7, 8, 9, 10)")
show(Box().several(1, *[2, 3]), "(1, 2, 3)")
show((*[1, 2], 3), "(1, 2, 3)")
assert isinstance(Box().pair(), tuple)
x, *rest = (1, 2, 3)
show(rest, "[2, 3]")


class Grid:
    def __getitem__(self, at):
        return at


show(Grid()[1, 2], "(1, 2)")
show(Grid()[1,], "(1,)")
show(Grid()[(1, 2)], "(1, 2)")

# + * slices, and += makes a new one
show(t + (3,), "(1, 'a', 2.5, 3)")
show(t[:2], "(1, 'a')")
show(t[::-1], "(2.5, 'a', 1)")
show(t[5:], "()")
show((0,) * 3, "(0, 0, 0)")
show(2 * (1, 2), "(1, 2, 1, 2)")
show([1, 2][:1] + [3] * 2, "[1, 3, 3]")
before = t
t += (9,)
show(t, "(1, 'a', 2.5, 9)")
show(before, "(1, 'a', 2.5)")
xs = ys = [1]
xs += (2, 3)
show(ys, "[1, 2, 3]")
show(sum([(1,), (2, 3)], ()), "(1, 2, 3)")

# from one kind to the other
show(tuple([1, 2]), "(1, 2)")
show(tuple("ab"), "('a', 'b')")
show(tuple(x * 2 for x in range(3)), "(0, 2, 4)")
show(tuple(), "()")
show(tuple(range(2)), "(0, 1)")
show(tuple({"a": 1}), "('a',)")
show(list((1, 2)), "[1, 2]")
show(sorted((3, 1, 2)), "[1, 2, 3]")
show([*t], "[1, 'a', 2.5, 9]")
source = [1, 2]
frozen = tuple(source)
source.append(3)
show(frozen, "(1, 2)")
assert tuple(frozen) is frozen and copy.copy(frozen) is frozen
show(copy.deepcopy((1, [2, (3,)])), "(1, [2, (3,)])")
assert tuple.count((1, 1, 2), 1) == 2 and (4, 5).index(5) == 1 and (1, 1).count(1) == 2

# the library
show(divmod(7, 2), "(3, 1)")
show(divmod(7.5, 2), "(3.0, 1.5)")
show(list(enumerate("ab")), "[(0, 'a'), (1, 'b')]")
show(list(zip([1, 2], "ab")), "[(1, 'a'), (2, 'b')]")
show([p for p in zip([1], [2])], "[(1, 2)]")
show([p for p in enumerate("a", 5)], "[(5, 'a')]")
show(list({"a": 1}.items()), "[('a', 1)]")
show([p for p in {"a": 1}.items()], "[('a', 1)]")
show(sorted({"b": 1, "a": 2}.items(), key=lambda p: p[1]), "[('b', 1), ('a', 2)]")
show(max({"b": 1, "a": 2}.items(), key=lambda p: p[1]), "('a', 2)")
show({"a": 1}.popitem(), "('a', 1)")
show(OrderedDict(a=1).popitem(), "('a', 1)")
show("a=b=c".partition("="), "('a', '=', 'b=c')")
show("a=b=c".rpartition("="), "('a=b', '=', 'c')")
show(os.path.split("a/b"), "('a', 'b')")
show(os.path.splitext("a/b.txt"), "('a/b', '.txt')")
show(math.frexp(8.0), "(0.5, 4)")
show(math.modf(2.5), "(0.5, 2.0)")
m = re.match(r"(\w)(\d)?", "a")
show(m.groups(), "('a', None)")
show(m.span(), "(0, 1)")
show(m.group(0, 1), "('a', 'a')")
show(re.findall(r"(\w)(\d)", "a1b2"), "[('a', '1'), ('b', '2')]")
show(re.subn("a", "b", "aa"), "('bb', 2)")
show(struct.unpack("<HB", struct.pack("<HB", 5, 6)), "(5, 6)")
show(slice(1, None, 2).indices(5), "(1, 5, 2)")
show(ValueError("a", 2).args, "('a', 2)")
show(ValueError("a").args, "('a',)")
show(ValueError().args, "()")
try:
    [].pop()
except IndexError as e:
    show(e.args, "('pop from empty list',)")
assert isinstance(sys.version_info[:2], tuple) or sys.version_info[0] == 3
show(list(itertools.product("a", [1, 2])), "[('a', 1), ('a', 2)]")
show(list(itertools.combinations([1, 2, 3], 2)), "[(1, 2), (1, 3), (2, 3)]")
show(list(itertools.permutations([1, 2])), "[(1, 2), (2, 1)]")
show(list(itertools.combinations_with_replacement([1, 2], 2)), "[(1, 1), (1, 2), (2, 2)]")
show(list(itertools.zip_longest([1, 2], [3])), "[(1, 3), (2, None)]")
show([(k, list(g)) for k, g in itertools.groupby([1, 1, 2])], "[(1, [1, 1]), (2, [2])]")
show(operator.itemgetter(1, 0)([5, 6]), "(6, 5)")
show(operator.itemgetter(1, 0, 1)([5, 6]), "(6, 5, 6)")
Point = namedtuple("Point", "x y")
show(Point._fields, "('x', 'y')")
show(Point(1, 2), "Point(x=1, y=2)")
assert Point(1, 2) == (1, 2)

# with %: a tuple is the arguments, a list is one value
assert "%s %s" % (1, 2) == "1 2" and "%s" % [1, 2] == "[1, 2]" and "%s" % [1] == "[1]" and "%s" % ([1],) == "[1]"
assert "%s" % ((1, 2),) == "(1, 2)" and "%r" % [] == "[]"


# in a function, over many collections
def many():
    kept = []
    for i in range(2000):
        kept.append((i, (i,), [i]))
        if len(kept) > 50:
            kept = kept[25:]
    return kept[-1]


show(many(), "(1999, (1999,), [1999])")
try:
    len(1, 2)
except TypeError:
    pass
try:
    {}[(1, 2)]
    assert False
except KeyError as e:
    show(e.args, "((1, 2),)")
print("ok")
