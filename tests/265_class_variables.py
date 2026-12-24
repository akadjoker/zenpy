# A class variable written through its class is one variable for the class and every instance, as in Python.
class Account:
    count = 0
    registry = {}
    rate = 0.5
    plain = 7

    def __init__(self, owner):
        Account.count += 1
        self.number = Account.count
        self.owner = owner
        Account.registry[owner] = self

    def seen(self):
        return self.count, self.rate, self.plain

    @classmethod
    def reset(cls, n=0):
        cls.count = n

    def slower(self):
        type(self).rate /= 2


class Savings(Account):
    pass


a = Account("ana")
b = Savings("bruno")
assert Account.count == 2 == Savings.count == a.count == b.count and a.seen() == (2, 0.5, 7)
assert (a.number, b.number) == (1, 2) and list(Account.registry) == ["ana", "bruno"]
a.slower()
assert a.rate == b.rate == Account.rate == 0.25 and "rate" not in vars(a) and "count" not in vars(a)

# an instance that has its own hides it
a.count = 100
Account.count = 5
assert (a.count, b.count, Account.count) == (100, 5, 5) and vars(a)["count"] == 100
a.count += 1
assert (a.count, Account.count, a.seen()[0]) == (101, 5, 101)
del a.count
assert a.count == 5

# written through a subclass, it is the subclass's own
b.slower()
assert (Account.rate, Savings.rate, a.rate, b.rate) == (0.25, 0.125, 0.25, 0.125)
Account.reset(1)
assert (Account.count, Savings.count) == (1, 1)
Savings.reset(9)
assert (Account.count, Savings.count, a.count, b.count) == (1, 9, 1, 9)
Account.reset()
assert (Account.count, Savings.count, a.count, b.count) == (0, 9, 0, 9)
assert hasattr(a, "count") and getattr(b, "count") == 9 and getattr(Account, "count") == 0 and hasattr(Savings, "rate")


# through a variable that holds the class, and setattr
class Item:
    _next_sku = 100
    kind = "item"
    tags = None

    def __init__(self):
        cls = type(self)
        cls._next_sku += 1
        self.sku = cls._next_sku


assert [Item().sku for i in range(3)] == [101, 102, 103] and Item._next_sku == 103
old = Item()
setattr(Item, "kind", "thing")
assert old.kind == Item().kind == Item.kind == "thing"
Item.tags = ["new"]
old.tags.append("more")
assert Item.tags == ["new", "more"] == Item().tags
Item.tags += ["x"]
assert old.tags == ["new", "more", "x"]
Item.kind = None
assert old.kind is None and Item().kind is None


# an iterator, a counter in a loop, a value read before and after
class Goblin:
    names = iter(["Snik", "Grub"])
    alive = 0

    def __init__(self):
        self.name = next(Goblin.names)
        Goblin.alive += 1


first = Goblin()
assert (first.name, first.alive) == ("Snik", 1)
Goblin.names = iter(["Zog"])
assert Goblin().name == "Zog" and first.alive == 2
for i in range(1000):
    Goblin.alive += 1
assert first.alive == 1002 and Goblin.alive == 1002


# a new one, and one a subclass gives another value
class Base:
    speed = 1

    def go(self):
        return self.speed * 10


class Fast(Base):
    speed = 5


base, fast = Base(), Fast()
Base.speed = 2
Base.extra = "added"
assert (base.go(), fast.go(), base.extra, fast.extra, Fast.extra) == (20, 50, "added", "added", "added")
Fast.speed = 6
assert (base.go(), fast.go(), Base().go(), Fast().go()) == (20, 60, 20, 60)
try:
    base.nothing
    assert False
except AttributeError:
    pass


class Config:
    debug = False


def check():
    Config.debug = True
    return Config.debug


assert check() and Config().debug and Config.debug
kept = []
for i in range(300):
    Config.debug = [i, str(i)]
    kept.append([i] * 5)
assert Config.debug == [299, "299"]
print("ok")
