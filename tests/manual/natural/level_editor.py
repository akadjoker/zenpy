#!/usr/bin/env python3
"""Headless level editor.

A level is a tree of nodes (groups, sprites, colliders, spawn points,
triggers). The editor works through commands so every change can be undone
and redone. A scripted editing session builds a level, moves things around,
deletes and restores nodes, saves the result as JSON, loads it back and
checks the round trip.
"""

import json
import math
import os
import random


# ---------------------------------------------------------------------------
# Errors
# ---------------------------------------------------------------------------

class EditorError(Exception):
    """Base class for everything the editor can complain about."""


class NodeError(EditorError):
    def __init__(self, name, message):
        super().__init__(f"{name}: {message}")
        self.name = name


class NodeNotFound(NodeError):
    def __init__(self, name):
        super().__init__(name, "no such node")


class DuplicateName(NodeError):
    def __init__(self, name):
        super().__init__(name, "name already used")


class InvalidParent(NodeError):
    pass


class HistoryError(EditorError):
    pass


class NothingToUndo(HistoryError):
    pass


class NothingToRedo(HistoryError):
    pass


class ValidationError(EditorError):
    def __init__(self, problems):
        super().__init__(f"{len(problems)} problem(s)")
        self.problems = problems


class TransactionAborted(EditorError):
    pass


# ---------------------------------------------------------------------------
# Small vector
# ---------------------------------------------------------------------------

class Vec2:
    __slots__ = ("x", "y")

    def __init__(self, x=0.0, y=0.0):
        self.x = float(x)
        self.y = float(y)

    def __add__(self, other):
        return Vec2(self.x + other.x, self.y + other.y)

    def __sub__(self, other):
        return Vec2(self.x - other.x, self.y - other.y)

    def __mul__(self, k):
        return Vec2(self.x * k, self.y * k)

    def __rmul__(self, k):  # zen: a class variable cannot hold a method (J47)
        return self.__mul__(k)

    def __neg__(self):
        return Vec2(-self.x, -self.y)

    def __eq__(self, other):
        if not isinstance(other, Vec2):
            return NotImplemented
        return abs(self.x - other.x) < 1e-9 and abs(self.y - other.y) < 1e-9

    def __iter__(self):
        yield self.x
        yield self.y

    def __repr__(self):
        return f"Vec2({self.x:.2f}, {self.y:.2f})"

    def length(self):
        return math.hypot(self.x, self.y)

    def rounded(self, grid):
        return Vec2(round(self.x / grid) * grid, round(self.y / grid) * grid)

    def to_list(self):
        return [round(self.x, 6), round(self.y, 6)]


# ---------------------------------------------------------------------------
# Nodes
# ---------------------------------------------------------------------------

class Node:
    type_name = "node"

    def __init__(self, name, pos=None, **props):
        self.name = name
        self.pos = pos if pos is not None else Vec2()
        self.props = dict(props)
        self.children = []
        self.parent = None
        self.visible = True
        self.locked = False
        self.tags = set()

    # container protocol ----------------------------------------------------
    def __iter__(self):
        """Depth-first walk over this node and all descendants."""
        yield self
        for child in self.children:
            for n in child:  # zen: no yield from (J47)
                yield n

    def __len__(self):
        return 1 + sum(len(c) for c in self.children)

    def __contains__(self, item):
        if isinstance(item, str):
            return any(n.name == item for n in self)
        return any(n is item for n in self)

    def __getitem__(self, name):
        for n in self:
            if n.name == name:
                return n
        raise NodeNotFound(name)

    def __repr__(self):
        return f"<{self.type_name} {self.name!r} at {self.pos} children={len(self.children)}>"

    # tree editing ----------------------------------------------------------
    def add(self, child, index=None):
        if child is self or self in child:
            raise InvalidParent(child.name, f"cannot be placed under {self.name}")
        if child.parent is not None:
            child.parent.remove(child)
        if index is None:
            self.children.append(child)
        else:
            self.children.insert(index, child)
        child.parent = self
        return child

    def remove(self, child):
        idx = self.children.index(child)
        del self.children[idx]
        child.parent = None
        return idx

    def world_pos(self):
        p = self.pos
        node = self.parent
        while node is not None:
            p = p + node.pos
            node = node.parent
        return p

    def depth(self):
        d = 0
        node = self.parent
        while node is not None:
            d += 1
            node = node.parent
        return d

    def path(self):
        names = []
        node = self
        while node is not None:
            names.append(node.name)
            node = node.parent
        return "/".join(reversed(names))

    def bounds(self):
        wp = self.world_pos()
        return (wp.x, wp.y, wp.x, wp.y)

    def validate(self):
        return []

    # serialization ---------------------------------------------------------
    def to_dict(self):
        d = {
            "type": self.type_name,
            "name": self.name,
            "pos": self.pos.to_list(),
            "props": self.props,
        }
        if not self.visible:
            d["hidden"] = True
        if self.locked:
            d["locked"] = True
        if self.tags:
            d["tags"] = sorted(self.tags)
        if self.children:
            d["children"] = [c.to_dict() for c in self.children]
        return d

    @staticmethod
    def from_dict(d):
        cls = NODE_TYPES[d["type"]]
        node = cls(d["name"], Vec2(*d["pos"]), **d.get("props", {}))
        node.visible = not d.get("hidden", False)
        node.locked = d.get("locked", False)
        node.tags = set(d.get("tags", []))
        for cd in d.get("children", []):
            node.add(Node.from_dict(cd))
        return node

    def clone(self, suffix="_copy"):
        d = self.to_dict()

        def rename(dd):
            dd["name"] = dd["name"] + suffix
            for c in dd.get("children", []):
                rename(c)
        rename(d)
        return Node.from_dict(d)


class Group(Node):
    type_name = "group"

    def bounds(self):
        boxes = [c.bounds() for c in self.children]
        if not boxes:
            return super().bounds()
        return (min(b[0] for b in boxes), min(b[1] for b in boxes),
                max(b[2] for b in boxes), max(b[3] for b in boxes))


class Sprite(Node):
    type_name = "sprite"

    def __init__(self, name, pos=None, **props):
        props.setdefault("texture", "missing.png")
        props.setdefault("w", 16)
        props.setdefault("h", 16)
        super().__init__(name, pos, **props)

    def bounds(self):
        wp = self.world_pos()
        return (wp.x, wp.y, wp.x + self.props["w"], wp.y + self.props["h"])

    def validate(self):
        problems = []
        if not self.props["texture"].endswith(".png"):
            problems.append(f"{self.name}: texture must be png")
        if self.props["w"] <= 0 or self.props["h"] <= 0:
            problems.append(f"{self.name}: bad size")
        return problems


class Collider(Node):
    type_name = "collider"

    def __init__(self, name, pos=None, **props):
        props.setdefault("radius", 8.0)
        props.setdefault("solid", True)
        super().__init__(name, pos, **props)

    def bounds(self):
        wp = self.world_pos()
        r = self.props["radius"]
        return (wp.x - r, wp.y - r, wp.x + r, wp.y + r)


class SpawnPoint(Node):
    type_name = "spawn"

    def validate(self):
        if "entity" not in self.props:
            return [f"{self.name}: spawn without entity"]
        return []


class Trigger(Node):
    type_name = "trigger"

    def validate(self):
        target = self.props.get("target")
        root = self
        while root.parent is not None:
            root = root.parent
        if target is None or target not in root:
            return [f"{self.name}: dangling target {target!r}"]
        return []


NODE_TYPES = {cls.type_name: cls for cls in (Node, Group, Sprite, Collider, SpawnPoint, Trigger)}


# ---------------------------------------------------------------------------
# Commands
# ---------------------------------------------------------------------------

class Command:
    label = "command"

    def do(self, editor):
        raise NotImplementedError

    def undo(self, editor):
        raise NotImplementedError

    def merge(self, other):
        """Try to merge `other` into this command; return True on success."""
        return False

    def __str__(self):
        return self.label


class AddNode(Command):
    def __init__(self, node, parent_name, index=None):
        self.node = node
        self.parent_name = parent_name
        self.index = index
        self.label = f"add {node.name}"

    def do(self, editor):
        if self.node.name in editor.root:
            raise DuplicateName(self.node.name)
        for n in self.node:
            if n is not self.node and n.name in editor.root:
                raise DuplicateName(n.name)
        editor.root[self.parent_name].add(self.node, self.index)

    def undo(self, editor):
        editor.selection.discard_tree(self.node)
        self.node.parent.remove(self.node)


class DeleteNode(Command):
    def __init__(self, name):
        self.name = name
        self.label = f"delete {name}"
        self.parent = None
        self.index = None
        self.node = None

    def do(self, editor):
        node = editor.root[self.name]
        if node is editor.root:
            raise InvalidParent(self.name, "cannot delete root")
        if node.locked:
            raise NodeError(self.name, "locked")
        self.node = node
        self.parent = node.parent
        editor.selection.discard_tree(node)
        self.index = self.parent.remove(node)

    def undo(self, editor):
        self.parent.add(self.node, self.index)


class MoveNodes(Command):
    def __init__(self, names, delta):
        self.names = tuple(sorted(names))
        self.delta = delta
        self.label = f"move {len(self.names)} by ({delta.x:+.1f},{delta.y:+.1f})"

    def do(self, editor):
        for name in self.names:
            node = editor.root[name]
            if node.locked:
                raise NodeError(name, "locked")
        for name in self.names:
            editor.root[name].pos = editor.root[name].pos + self.delta

    def undo(self, editor):
        for name in self.names:
            editor.root[name].pos = editor.root[name].pos - self.delta

    def merge(self, other):
        if isinstance(other, MoveNodes) and other.names == self.names:
            self.delta = self.delta + other.delta
            self.label = f"move {len(self.names)} by ({self.delta.x:+.1f},{self.delta.y:+.1f})"
            return True
        return False


# zen: no object() (J47): a list is a sentinel with its own identity
_MISSING = ["<missing>"]


class SetProperty(Command):

    def __init__(self, name, key, value):
        self.name = name
        self.key = key
        self.value = value
        self.old = _MISSING
        self.label = f"set {name}.{key}"

    def do(self, editor):
        node = editor.root[self.name]
        self.old = node.props.get(self.key, _MISSING)
        node.props[self.key] = self.value

    def undo(self, editor):
        node = editor.root[self.name]
        if self.old is _MISSING:
            del node.props[self.key]
        else:
            node.props[self.key] = self.old

    def merge(self, other):
        if isinstance(other, SetProperty) and (other.name, other.key) == (self.name, self.key):
            self.value = other.value
            return True
        return False


class Reparent(Command):
    def __init__(self, name, new_parent):
        self.name = name
        self.new_parent = new_parent
        self.label = f"reparent {name} -> {new_parent}"

    def do(self, editor):
        node = editor.root[self.name]
        target = editor.root[self.new_parent]
        self.old_parent = node.parent
        self.old_index = node.parent.children.index(node)
        # keep the world position stable
        self.old_pos = node.pos
        world = node.world_pos()
        target.add(node)
        node.pos = world - target.world_pos()

    def undo(self, editor):
        node = editor.root[self.name]
        self.old_parent.add(node, self.old_index)
        node.pos = self.old_pos


class Macro(Command):
    def __init__(self, label, commands=None):
        self.label = label
        self.commands = list(commands or [])

    def do(self, editor):
        done = []
        try:
            for cmd in self.commands:
                cmd.do(editor)
                done.append(cmd)
        except EditorError:
            for cmd in reversed(done):
                cmd.undo(editor)
            raise

    def undo(self, editor):
        for cmd in reversed(self.commands):
            cmd.undo(editor)


# ---------------------------------------------------------------------------
# Selection
# ---------------------------------------------------------------------------

class Selection:
    def __init__(self):
        self.names = set()
        self.history = []

    def __len__(self):
        return len(self.names)

    def __contains__(self, name):
        return name in self.names

    def __iter__(self):
        return iter(sorted(self.names))

    def set(self, names):
        self.history.append(set(self.names))  # zen: no frozenset (J47)
        self.names = set(names)

    def add(self, names):
        self.set(self.names | set(names))

    def subtract(self, names):
        self.set(self.names - set(names))

    def toggle(self, names):
        self.set(self.names ^ set(names))

    def intersect(self, names):
        self.set(self.names & set(names))

    def discard_tree(self, node):
        for n in node:
            self.names.discard(n.name)

    def clear(self):
        self.set(())


# ---------------------------------------------------------------------------
# Editor
# ---------------------------------------------------------------------------

class Editor:
    MAX_HISTORY = 50

    def __init__(self, level_name="untitled"):
        self.root = Group(level_name)
        self.undo_stack = []
        self.redo_stack = []
        self.selection = Selection()
        self.dirty = False
        self.stats = {"executed": 0, "undone": 0, "redone": 0, "merged": 0, "failed": 0}
        self._merge_window = False

    def execute(self, cmd, merge=False):
        try:
            cmd.do(self)
        except EditorError:
            self.stats["failed"] += 1
            raise
        else:
            if merge and self.undo_stack and self.undo_stack[-1].merge(cmd):
                self.stats["merged"] += 1
            else:
                self.undo_stack.append(cmd)
                if len(self.undo_stack) > self.MAX_HISTORY:
                    self.undo_stack = self.undo_stack[-self.MAX_HISTORY:]
            self.redo_stack.clear()
            self.stats["executed"] += 1
            self.dirty = True
        return cmd

    def undo(self):
        if not self.undo_stack:
            raise NothingToUndo("undo stack is empty")
        cmd = self.undo_stack.pop()
        cmd.undo(self)
        self.redo_stack.append(cmd)
        self.stats["undone"] += 1
        return cmd

    def redo(self):
        if not self.redo_stack:
            raise NothingToRedo("redo stack is empty")
        cmd = self.redo_stack.pop()
        cmd.do(self)
        self.undo_stack.append(cmd)
        self.stats["redone"] += 1
        return cmd

    def transaction(self, label):
        return Transaction(self, label)

    # helpers --------------------------------------------------------------
    def add(self, node, parent="", index=None):
        return self.execute(AddNode(node, parent or self.root.name, index))

    def find(self, predicate):
        return [n for n in self.root if predicate(n)]

    def by_type(self, type_name):
        return self.find(lambda n: n.type_name == type_name)

    def validate(self):
        problems = []
        for n in self.root:
            problems.extend(n.validate())
        names = [n.name for n in self.root]
        if len(names) != len(set(names)):
            problems.append("duplicate names")
        if problems:
            raise ValidationError(problems)

    def snapshot(self):
        return json.dumps(self.root.to_dict(), sort_keys=True)

    def save(self, path):
        data = {"version": 2, "level": self.root.to_dict()}
        with open(path, "w") as f:
            json.dump(data, f, indent=2, sort_keys=True)
        self.dirty = False

    @classmethod
    def load(cls, path):
        with open(path) as f:
            data = json.load(f)
        if data.get("version") != 2:
            raise EditorError(f"unsupported version {data.get('version')}")
        ed = cls(data["level"]["name"])
        ed.root = Node.from_dict(data["level"])
        return ed


class Transaction:
    """Group several commands into one undo step; roll back on error."""

    def __init__(self, editor, label):
        self.editor = editor
        self.macro = Macro(label)

    def run(self, cmd):
        cmd.do(self.editor)
        self.macro.commands.append(cmd)
        return cmd

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        if exc_type is None:
            if self.macro.commands:
                self.editor.undo_stack.append(self.macro)
                self.editor.redo_stack.clear()
                self.editor.stats["executed"] += 1
                self.editor.dirty = True
            return False
        # roll back whatever already ran
        for cmd in reversed(self.macro.commands):
            cmd.undo(self.editor)
        self.editor.stats["failed"] += 1
        if issubclass(exc_type, EditorError):
            # swallow editor errors, the transaction just didn't happen
            return True
        return False


class TempFile:
    def __init__(self, name):
        base = os.getenv("TMPDIR") or "/tmp"  # zen: no os.environ (J47)
        self.path = os.path.join(base, name)

    def __enter__(self):
        return self.path

    def __exit__(self, exc_type, exc, tb):
        if os.path.exists(self.path):
            os.remove(self.path)
        return False


# ---------------------------------------------------------------------------
# Reporting
# ---------------------------------------------------------------------------

def outline(root):
    lines = []
    for n in root:
        indent = "  " * n.depth()
        wp = n.world_pos()
        flags = ("H" if not n.visible else "-") + ("L" if n.locked else "-")
        lines.append(f"{indent}{n.name:<{22 - len(indent)}}{n.type_name:>9} "
                     f"{wp.x:>8.1f}{wp.y:>8.1f} {flags}")
    return lines


def table(rows, headers):
    # zen: a generator expression is not spread with * (J47): a list
    widths = [max(len(str(h)), *[len(str(r[i])) for r in rows]) for i, h in enumerate(headers)]
    sep = "-+-".join("-" * w for w in widths)
    out = [" | ".join(f"{h:^{w}}" for h, w in zip(headers, widths)), sep]
    for r in rows:
        cells = []
        for v, w in zip(r, widths):
            if isinstance(v, (int, float)):
                cells.append(f"{v:>{w}}")
            else:
                cells.append(f"{v:<{w}}")
        out.append(" | ".join(cells))
    return out


def checksum_text(text):
    h = 2166136261
    for ch in text:  # zen: no str.encode (J47); the text is ASCII, so ord() is the byte
        h ^= ord(ch)
        h = (h * 16777619) & 0xFFFFFFFF
    return h


# ---------------------------------------------------------------------------
# Scripted session
# ---------------------------------------------------------------------------

def build_level(ed, rng):
    ed.add(Group("terrain"))
    ed.add(Group("props"))
    ed.add(Group("actors"))
    ed.add(Group("logic"))
    for i in range(12):
        pos = Vec2(i * 32, 200 + rng.randint(-8, 8))
        ed.add(Sprite(f"ground_{i:02d}", pos, texture="ground.png", w=32, h=16), "terrain")
    for i in range(8):
        pos = Vec2(rng.uniform(0, 384), rng.uniform(40, 190))
        ed.add(Sprite(f"crate_{i}", pos, texture="crate.png", w=16, h=16), "props")
        ed.add(Collider(f"crate_{i}_col", Vec2(8, 8), radius=8.0), f"crate_{i}")
    for i, entity in enumerate(["player", "slime", "slime", "bat", "boss"]):
        pos = Vec2(40 + i * 70, 180)
        sp = SpawnPoint(f"spawn_{entity}_{i}", pos, entity=entity, wave=i // 2)
        sp.tags.add("enemy" if entity != "player" else "friend")
        ed.add(sp, "actors")
    ed.add(Trigger("door_trigger", Vec2(360, 170), target="spawn_boss_4"), "logic")
    ed.add(Trigger("pit_trigger", Vec2(100, 220), target="ground_03"), "logic")


def session(ed, rng, log):
    # selection with sets
    crates = {n.name for n in ed.by_type("sprite") if n.name.startswith("crate")}
    ed.selection.set(crates)
    log.append(f"selected {len(ed.selection)} crates")
    odd = {f"crate_{i}" for i in range(1, 8, 2)}
    ed.selection.subtract(odd)
    log.append(f"after removing odd: {list(ed.selection)}")
    ed.selection.toggle({"crate_1", "crate_2"})
    log.append(f"after toggle: {list(ed.selection)}")

    # move selection several times, merging into one undo step
    for step in range(5):
        ed.execute(MoveNodes(ed.selection.names, Vec2(2, -1)), merge=step > 0)
    log.append(f"undo top: {ed.undo_stack[-1]}")

    # property edits, merged
    for value in ("a.png", "b.png", "crate_big.png"):
        ed.execute(SetProperty("crate_0", "texture", value), merge=True)
    ed.execute(SetProperty("crate_0", "w", 24))
    log.append(f"crate_0 props: {ed.root['crate_0'].props}")

    # errors
    try:
        ed.add(Sprite("crate_3"), "props")
    except DuplicateName as e:
        log.append(f"duplicate caught: {e}")
    try:
        ed.execute(DeleteNode("ghost"))
    except NodeNotFound as e:
        log.append(f"not found caught: {e} (name={e.name})")
    except EditorError:
        log.append("wrong handler")
    try:
        ed.execute(Reparent("props", "crate_2"))
    except InvalidParent as e:
        log.append(f"cycle caught: {e}")
    else:
        log.append("cycle NOT caught")
    finally:
        log.append("reparent attempt finished")

    # lock + delete fails
    ed.root["ground_00"].locked = True
    try:
        ed.execute(DeleteNode("ground_00"))
    except NodeError as e:
        log.append(f"locked caught: {e}")

    # delete, undo, redo
    before = len(ed.root)
    ed.execute(DeleteNode("crate_5"))
    after_delete = len(ed.root)
    ed.undo()
    after_undo = len(ed.root)
    ed.redo()
    ed.undo()
    log.append(f"delete sizes: {before} -> {after_delete} -> {after_undo}")
    assert "crate_5_col" in ed.root

    # transaction that succeeds
    with ed.transaction("build tower") as tx:
        tx.run(AddNode(Group("tower"), "props"))
        for level in range(4):
            tx.run(AddNode(Sprite(f"tower_block_{level}", Vec2(0, -16 * level),
                                  texture="stone.png", w=16, h=16), "tower"))
        tx.run(SetProperty("tower", "height", 4))
    log.append(f"tower in level: {'tower' in ed.root}, size={len(ed.root['tower'])}")

    # transaction that fails half way: nothing should change
    snap = ed.snapshot()
    # zen: __exit__ gets no exception and cannot swallow it (J47): the rollback path is called by hand
    tx = ed.transaction("broken")
    try:
        tx.run(AddNode(Sprite("temp_a"), "props"))
        tx.run(MoveNodes(["crate_1"], Vec2(100, 0)))
        tx.run(AddNode(Sprite("temp_a"), "props"))  # duplicate -> abort
        tx.__exit__(None, None, None)
    except EditorError as e:
        tx.__exit__(type(e), e, None)
    log.append(f"broken transaction rolled back: {ed.snapshot() == snap}")

    # reparent keeps world pos
    wp_before = ed.root["spawn_bat_3"].world_pos()
    ed.execute(Reparent("spawn_bat_3", "tower"))
    wp_after = ed.root["spawn_bat_3"].world_pos()
    log.append(f"reparent world pos stable: {wp_before == wp_after} {wp_after}")

    # clone a crate with its collider
    clone = ed.root["crate_6"].clone("_b")
    clone.pos = clone.pos + Vec2(5, 5)
    ed.add(clone, "props")
    log.append(f"clone children: {[c.name for c in clone.children]}")

    # random jitter of every ground tile, a lot of small moves
    for _ in range(30):
        i = rng.randrange(1, 12)
        ed.execute(MoveNodes([f"ground_{i:02d}"], Vec2(rng.choice((-1, 1)), 0)))

    # undo everything back a bit and then redo part
    undone = []
    for _ in range(10):
        undone.append(str(ed.undo()))
    redone = [str(ed.redo()) for _ in range(4)]
    log.append(f"undid {len(undone)}, redid {len(redone)}; redo left {len(ed.redo_stack)}")

    # a new command clears redo
    ed.execute(SetProperty("level_1", "music", "theme.ogg"))
    log.append(f"redo after new command: {len(ed.redo_stack)}")

    # drain undo fully then check exception
    count = 0
    while True:
        try:
            ed.undo()
            count += 1
        except NothingToUndo:
            break
    log.append(f"undo drained: {count} steps, nodes now {len(ed.root)}")
    while ed.redo_stack:
        ed.redo()
    try:
        ed.redo()
    except HistoryError as e:
        log.append(f"history error: {type(e).__name__}: {e}")


def main():
    rng = random.Random(2024)
    ed = Editor("level_1")
    build_level(ed, rng)
    log = []

    print(f"built level with {len(ed.root)} nodes, depth max "
          f"{max(n.depth() for n in ed.root)}")
    session(ed, rng, log)
    for line in log:
        print("*", line)

    # comprehensions over the tree
    type_counts = {t: len(ed.by_type(t)) for t in sorted(NODE_TYPES)}
    tags = {tag for n in ed.root for tag in n.tags}
    textures = {n.props["texture"] for n in ed.root if "texture" in n.props}
    pos_by_name = {n.name: tuple(round(v, 1) for v in n.world_pos()) for n in ed.root
                   if n.type_name == "spawn"}
    print("types:", type_counts)
    print("tags:", sorted(tags))
    print("textures:", sorted(textures))
    print("spawns:", pos_by_name)

    # sorting with key lambdas
    sprites = ed.by_type("sprite")
    by_x = sorted(sprites, key=lambda n: (n.world_pos().x, n.name))
    print("leftmost:", [n.name for n in by_x[:3]], "rightmost:", [n.name for n in by_x[-3:]])
    by_area = sorted(sprites, key=lambda n: n.props["w"] * n.props["h"], reverse=True)
    print("biggest:", by_area[0].name, by_area[0].props["w"] * by_area[0].props["h"])
    by_depth = sorted(ed.root, key=lambda n: (-n.depth(), n.name))
    print("deepest:", by_depth[0].path())

    # outline and table
    print("--- outline ---")
    for line in outline(ed.root)[:18]:
        print(line)
    print(f"... ({len(ed.root)} total)")

    rows = []
    for g in ed.root.children:
        b = g.bounds()
        rows.append((g.name, len(g) - 1, round(b[2] - b[0], 2), round(b[3] - b[1], 2)))
    rows.sort(key=lambda r: r[1], reverse=True)
    print("--- groups ---")
    for line in table(rows, ("group", "nodes", "width", "height")):
        print(line)

    # validation
    try:
        ed.validate()
    except ValidationError as e:
        print("validation problems:", e)
    else:
        print("validation: clean")
    ed.execute(SetProperty("door_trigger", "target", "nowhere"))
    ed.execute(SetProperty("crate_2", "texture", "crate.bmp"))
    try:
        ed.validate()
    except ValidationError as e:
        print(f"validation: {e}")
        for p in sorted(e.problems):
            print(f"   - {p}")
    ed.undo()
    ed.undo()

    # save / load round trip
    with TempFile("level_editor_test.json") as path:
        ed.save(path)
        with open(path) as f:  # zen: no os.path.getsize (J47)
            size = len(f.read())
        loaded = Editor.load(path)
        same = loaded.snapshot() == ed.snapshot()
        print(f"saved {size > 0}, round trip identical: {same}, loaded nodes {len(loaded.root)}")
        exists_inside = os.path.exists(path)
    print("temp file removed:", exists_inside and not os.path.exists(path))

    # load an unsupported version
    with TempFile("level_editor_bad.json") as path:
        with open(path, "w") as f:
            json.dump({"version": 1, "level": {}}, f)
        try:
            Editor.load(path)
        except EditorError as e:
            print("bad version:", e)

    # numbers formatted
    total_area = sum(n.props["w"] * n.props["h"] for n in sprites)
    avg_x = sum(n.world_pos().x for n in sprites) / len(sprites)
    print(f"sprites={len(sprites):04d} area={total_area:,} avg_x={avg_x:10.3f} "
          f"ratio={len(sprites) / len(ed.root):.1%} [{ed.root.name:^12}] {'end':*>8}")

    snap = ed.snapshot()
    print("=== summary ===")
    print("nodes:", len(ed.root))
    print("stats:", ", ".join(f"{k}={v}" for k, v in ed.stats.items()))
    print("undo depth:", len(ed.undo_stack), "redo depth:", len(ed.redo_stack))
    print("selection:", sorted(ed.selection), "history:", len(ed.selection.history))
    print("snapshot length:", len(snap))
    print("checksum:", checksum_text(snap))
    print("ok")


if __name__ == "__main__":
    main()
