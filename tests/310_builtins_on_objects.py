# J62: abs, round, int, float, divmod, pow, sum, reversed, len, hex on objects with the methods Python asks for; id, vars;
# the messages of the errors.
class Money:
    unit = "EUR"

    def __init__(self, cents):
        self.cents = cents

    def __add__(self, other):
        if isinstance(other, Money):
            return Money(self.cents + other.cents)
        return NotImplemented

    def __radd__(self, other):
        return self if other == 0 else NotImplemented

    def __abs__(self):
        return Money(abs(self.cents))

    def __round__(self, digits=None):
        return ("round", digits)

    def __int__(self):
        return self.cents // 100

    def __float__(self):
        return self.cents / 100

    def __index__(self):
        return self.cents

    def __divmod__(self, other):
        return divmod(self.cents, other)

    def __pow__(self, n):
        return self.cents ** n


m = Money(-250)
print(abs(m).cents, int(m), float(m), hex(m), bin(Money(5)), divmod(m, 100)[0], pow(Money(3), 2))
print(round(m)[1], round(m, 2)[1])
print(sum([Money(1), Money(2), Money(3)]).cents, sum([Money(5)], Money(1)).cents)


class Row:
    def __init__(self, *items):
        self.items = list(items)

    def __len__(self):
        return len(self.items)

    def __getitem__(self, i):
        return self.items[i]


class Down:
    def __reversed__(self):
        return iter([3, 2, 1])


print(list(reversed(Row(1, 2, 3))), list(reversed(Down())), list(reversed({"a": 1, "b": 2})), list(reversed("abc")))
print(sum([0.1] * 10), sum([1e16, 1.0, -1e16]), sum([1, 2.5]), sum([[1], [2, 3]], []), sum(range(5), 10), sum([]))
print(sum(x * 0.5 for x in range(4)), sum([True, True]))

first = [[1], [2]]
print(sum(first, []), first)

a = [1]
b = a
print(id(a) == id(b), id(a) == id([1]), isinstance(id(a), int), id(None) == id(None), id(True) == id(False))
seen = {id(a): "a"}
print(seen[id(b)])
print(vars(m), sorted(vars(Row(1))))
copy = vars(m)
print("unit" in copy, copy == {"cents": -250})

print(isinstance(None, type(None)), isinstance(5, type(3)), isinstance(Money, type), isinstance(3, (str, (int, float))))
print(issubclass(Money, object), issubclass(bool, int), issubclass(Money, (int, Money)), issubclass(int, str))
print(hasattr([], "append"), hasattr("", "nope"), hasattr(m, "cents"), hasattr(5, "bit_length"), hasattr("", "ascii"), getattr("a-b", "split")("-"), getattr(m, "zz", 7))


def message(f):
    try:
        f()
    except Exception as e:
        return type(e).__name__ + ": " + str(e)
    return "no error"


print(message(lambda: abs("x")))
print(message(lambda: round("x")))
print(message(lambda: float([])))
print(message(lambda: divmod(1, 0)))
print(message(lambda: divmod("a", 1)))
print(message(lambda: pow("a", 2)))
print(message(lambda: pow(2, "a", 5)))
print(message(lambda: sum(["a"])))
print(message(lambda: sum(["a"], "")))
print(message(lambda: sum([1], [])))
print(message(lambda: reversed({1})))
print(message(lambda: list(map(len, [5]))))
print(message(lambda: isinstance(1, 5)))
print(message(lambda: getattr(m, "zz")))
print(message(lambda: getattr(Money, "zz")))
print(message(lambda: getattr(5, "zz")))
print(message(lambda: delattr(m, "zz")))
print(message(lambda: getattr(m, 5)))
print(message(lambda: vars(5)))
print(message(lambda: hex(1.5)))
