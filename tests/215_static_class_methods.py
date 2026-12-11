# J47: @staticmethod and @classmethod. Called on the class, on an instance, from inside a method, through a
# subclass, with keywords, through super(), read as a value and as generators. Expected values from CPython.
class Unit:
    def __init__(self, name, hp=10):
        self.name = name
        self.hp = hp

    @staticmethod
    def damage(attack, defense, roll=0):
        d = attack + roll - defense
        return d if d > 1 else 1

    @classmethod
    def from_dict(cls, d):
        return cls(d["name"], d.get("hp", 10))

    @classmethod
    def kind(cls):
        return cls.__name__

    @staticmethod
    def evens(n):
        for i in range(n):
            if i % 2 == 0:
                yield i

    def hit(self, other):
        other.hp -= self.damage(5, 2, roll=1)
        return Unit.damage(5, 2) + self.damage(attack=3, defense=1)

    def me(self):
        return self.kind()


class Archer(Unit):
    def __init__(self, name, hp=8, arrows=3):
        super().__init__(name, hp)
        self.arrows = arrows

    @classmethod
    def from_dict(cls, d):
        u = super().from_dict(d)
        u.arrows = d.get("arrows", 1)
        return u


u = Unit.from_dict({"name": "k", "hp": 20})
a = Archer.from_dict({"name": "a", "arrows": 7})
assert type(u).__name__ == "Unit" and u.name == "k" and u.hp == 20
assert type(a).__name__ == "Archer" and a.hp == 10 and a.arrows == 7
assert Archer.from_dict({"name": "q"}).arrows == 1
assert [Unit.damage(3, 9), u.damage(10, 2), a.damage(4, 1, 2), Archer.damage(1, 1, roll=5)] == [1, 8, 5, 5]
assert [Unit.kind(), Archer.kind(), u.kind(), a.kind(), a.me(), u.me()] == ["Unit", "Archer", "Unit", "Archer", "Archer", "Unit"]
assert u.hit(a) == 5 and a.hp == 6
f = Unit.damage
g = Archer.from_dict
h = a.kind
assert f(9, 1) == 8 and type(g({"name": "z"})).__name__ == "Archer" and h() == "Archer"
assert [m.name for m in [Unit.from_dict({"name": str(i)}) for i in range(3)]] == ["0", "1", "2"]
assert list(Unit.evens(5)) == [0, 2, 4] and list(a.evens(3)) == [0, 2]
assert Unit.from_dict(d={"name": "kw"}).name == "kw"


def static_args_error():
    try:
        Unit.damage(1)
    except TypeError:
        return "TypeError"
    return "none"


assert static_args_error() == "TypeError"
print("ok")
