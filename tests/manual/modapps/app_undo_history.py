# The undo history of a small level editor. Before each edit the whole document is kept with deepcopy, in a
# deque(maxlen) that drops the oldest step. Layers and objects are shared inside the document (the selection, the
# parent of each object), and a copy must keep them shared.
import copy
import random
from collections import deque


class Thing:
    made = 0

    def __init__(self, name, x, y):
        Thing.made += 1
        self.name = name
        self.pos = [x, y]
        self.tags = set()
        self.parent = None
        self.children = []

    def attach(self, child):
        if child.parent is not None:
            child.parent.children.remove(child)
        child.parent = self
        self.children.append(child)

    def move(self, dx, dy):
        todo = deque([self])
        while todo:
            t = todo.popleft()
            t.pos[0] += dx
            t.pos[1] += dy
            todo.extend(t.children)


class Texture:
    # loaded once and never copied
    loads = 0

    def __init__(self, path):
        Texture.loads += 1
        self.path = path

    def __deepcopy__(self, memo):
        return self


class Document:
    def __init__(self):
        self.root = Thing("root", 0, 0)
        self.selected = [self.root]
        self.textures = {"grass": Texture("grass.png")}
        self.names = {"root": self.root}

    def add(self, name, x, y):
        t = Thing(name, x, y)
        self.root.attach(t)
        self.names[name] = t
        self.selected = [t]

    def text(self):
        out = []
        todo = deque([[0, self.root]])
        while todo:
            depth, t = todo.pop()
            mark = "*" if t in self.selected else ""
            out.append("%d%s%s%d,%d%s" % (depth, mark, t.name, t.pos[0], t.pos[1], "".join(sorted(t.tags))))
            for c in reversed(t.children):
                todo.append([depth + 1, c])
        return " ".join(out)

    def whole(self):
        # each object is one object, whatever name leads to it
        for name in self.names:
            t = self.names[name]
            if t.name != name:
                return False
            if t.parent is not None and len([c for c in t.parent.children if c is t]) != 1:
                return False
            for c in t.children:
                if self.names[c.name] is not c or c.parent is not t:
                    return False
        return all([self.names[t.name] is t for t in self.selected])


class History:
    def __init__(self, doc, steps):
        self.doc = doc
        self.undos = deque(maxlen=steps)
        self.redos = deque(maxlen=steps)

    def edit(self, act):
        self.undos.append(copy.deepcopy(self.doc))
        self.redos.clear()
        act(self.doc)

    def undo(self):
        if not self.undos:
            return False
        self.redos.append(self.doc)
        self.doc = self.undos.pop()
        return True

    def redo(self):
        if not self.redos:
            return False
        self.undos.append(self.doc)
        self.doc = self.redos.pop()
        return True


h = History(Document(), 5)
h.edit(lambda d: d.add("tree", 10, 0))
h.edit(lambda d: d.add("nest", 12, 8))
h.edit(lambda d: d.names["tree"].attach(d.names["nest"]))
h.edit(lambda d: d.names["tree"].move(5, 1))
h.edit(lambda d: d.names["nest"].tags.update(["bird", "egg"]))
print(h.doc.text())
while h.undo():
    print("undo", h.doc.text(), h.doc.whole())
while h.redo():
    print("redo", h.doc.text(), h.doc.whole())
print("made", Thing.made, "loads", Texture.loads, h.doc.textures["grass"] is h.undos[0].textures["grass"])

# the same by chance, against the text of every state
r = random.Random(7)
h = History(Document(), 12)
texts = deque([h.doc.text()], 13)
at = 0
undone = 0
whole = True
for step in range(400):
    what = r.randrange(10)
    if what < 6:
        names = sorted(h.doc.names.keys())
        a = names[r.randrange(len(names))]
        b = names[r.randrange(len(names))]
        dx = r.randrange(-3, 4)
        kind = r.randrange(4)
        if kind == 0 and len(names) < 14:
            h.edit(lambda d: d.add("t" + str(step), dx, 0))
        elif kind == 1 and a != b and a != "root" and b == "root":
            h.edit(lambda d: d.root.attach(d.names[a]))
        elif kind == 2:
            h.edit(lambda d: d.selected.append(d.names[a]))
        else:
            h.edit(lambda d: d.names[a].move(dx, 1))
        while len(texts) - 1 > at:
            texts.pop()
        texts.append(h.doc.text())
        at = len(texts) - 1
    elif what < 8:
        if h.undo():
            at -= 1
            undone += 1
    elif h.redo():
        at += 1
    if h.doc.text() != texts[at] or not h.doc.whole():
        whole = False
print("random", whole, undone, len(h.undos), len(h.redos), len(h.doc.names), h.doc.text())
