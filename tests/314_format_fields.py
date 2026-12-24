# J62: str.format fields reach properties and class variables, and refuse what CPython refuses.
class Item:
    kind = "tool"

    def __init__(self, name, price):
        self.name = name
        self.price = price

    @property
    def label(self):
        return self.name.upper()


item = Item("axe", 12.5)
print("{0.name} {0.kind} {0.label:>5} {0.price:.2f} {i.name!r}".format(item, i=item))
print("{0[1]} {0[2][0]} {d[a]}".format([1, 2, [3]], d={"a": 5}))


def message(f):
    try:
        f()
    except Exception as e:
        return type(e).__name__ + ": " + str(e)
    return "no error"


print(message(lambda: "{0.zz}".format(item)))
print(message(lambda: "{0[99999999999999]}".format([1])))
print(message(lambda: "{0[1}".format([1, 2])))
