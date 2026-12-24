# J62 A1, A3: return in __init__ keeps the object; a class defined inside a method leaves the outer class alone.
class Account:
    kind = "acc"

    def __init__(self, owner, balance=0):
        self.valid = False
        if not owner:
            return
        self.valid = True
        self.owner = owner
        self.balance = balance

    def make(self):
        class Entry:
            size = 3

            def __init__(self, v):
                self.v = v
                self.w = v + 1

            def total(self):
                return self.v + self.w + self.size

        return Entry(self.balance)


empty = Account("")
assert empty is not None and empty.valid is False
full = Account("ana", 10)
assert full.valid and full.owner == "ana" and full.balance == 10
entry = full.make()
assert entry.total() == 24
assert full.owner == "ana" and full.kind == "acc" and full.balance == 10
assert Account("bia", 7).balance == 7


class Bad:
    def __init__(self):
        return 5


try:
    Bad()
    assert False
except TypeError as e:
    assert str(e) == "__init__() should return None, not 'int'"


def factory(n):
    class Local:
        def value(self):
            return n
    return Local


assert [factory(i)().value() for i in range(3)] == [0, 1, 2]
print("ok")
