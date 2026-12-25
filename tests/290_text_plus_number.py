# text + something else is a TypeError; Cls.name(...) of a class variable that can be called


class Thing:
    def __str__(self):
        return "thing"


class Joins:
    def __radd__(self, other):
        return other + "!"


def told(f):
    try:
        f()
    except TypeError as e:
        return str(e)
    return "no error"


one, half, none, text, flag = 1, 1.5, None, "a", True
assert told(lambda: "a" + 1) == 'can only concatenate str (not "int") to str'
assert told(lambda: text + one) == 'can only concatenate str (not "int") to str'
assert told(lambda: text + half) == 'can only concatenate str (not "float") to str'
assert told(lambda: "a" + None) == 'can only concatenate str (not "NoneType") to str'
assert told(lambda: text + flag) == 'can only concatenate str (not "bool") to str'
assert told(lambda: text + [1]) == 'can only concatenate str (not "list") to str'
assert told(lambda: text + Thing()) == 'can only concatenate str (not "Thing") to str'
assert told(lambda: 1 + "a") == "unsupported operand type(s) for +: 'int' and 'str'"
assert told(lambda: none + text) == "unsupported operand type(s) for +: 'NoneType' and 'str'"
assert told(lambda: [1] + "x") == 'can only concatenate list (not "str") to list'
assert text + Joins() == "a!" and text + str(one) + f"{half}" == "a11.5"


def grow():
    s = "n"
    s += 1


def grow_number():
    n = 1
    n += "x"


assert told(grow) == 'can only concatenate str (not "int") to str'
assert told(grow_number) == "unsupported operand type(s) for +=: 'int' and 'str'"


def double(x):
    return 2 * x


class Table:
    make = Thing
    names = {"a": 1}
    calls = [double]

    class Row:
        def __init__(self, n=0):
            self.n = n


assert str(Table.make()) == "thing" and Table.Row(3).n == 3 and Table.Row(n=4).n == 4 and Table.calls[0](4) == 8
print("ok")
