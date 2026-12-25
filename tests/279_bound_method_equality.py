# obj.method is equal to itself, in lists, dicts and sets too. Expected values from CPython.
class Button:
    def __init__(self):
        self.handlers = []

    def on(self, f):
        if f not in self.handlers:
            self.handlers.append(f)

    def off(self, f):
        self.handlers.remove(f)


class Game:
    def start(self):
        return "start"

    def stop(self):
        return "stop"


g, h, b = Game(), Game(), Button()
assert g.start == g.start and g.start != g.stop and g.start != h.start and not (g.start == Game.start)
b.on(g.start)
b.on(g.start)
b.on(h.start)
b.on(g.stop)
assert len(b.handlers) == 3 and g.start in b.handlers and h.stop not in b.handlers
b.off(g.start)
assert [f() for f in b.handlers] == ["start", "stop"] and b.handlers.index(g.stop) == 1
seen = {g.start, g.start, h.start}
assert len(seen) == 2 and g.start in seen and g.stop not in seen
names = {g.start: "a", g.stop: "b"}
names[g.start] = "c"
assert names[g.start] == "c" and names[g.stop] == "b" and len(names) == 2
del names[g.stop]
assert g.stop not in names and hash(g.start) == hash(g.start)
print("ok")
