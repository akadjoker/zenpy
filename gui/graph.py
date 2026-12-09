# A node graph editor: nodes with input/output ports, wires drawn as cubic curves, pan and zoom,
# rubber-band selection, dragging, undo by command objects, evaluation and JSON save/load.

import math
import json
from draw import text_width, line_h
from core import Widget, Signal, KEY_DELETE, KEY_BACKSPACE, KEY_HOME, MOD_SHIFT, MOD_CTRL
from widgets import TEXT, TEXT_DIM, PANEL, PANEL_BORDER, FIELD, FOCUS, ACCENT, ACCENT_HI, SEL

NODE_W = 120
HEADER = 20
PORT_GAP = 18
PORT_R = 5
WIRE = 0xFF9AA0A6
WIRE_HOT = 0xFFFFC857
GRID = 0xFF26282C

# node kind -> [inputs, outputs, function]
KINDS = {
    "value": [[], ["out"]],
    "add": [["a", "b"], ["sum"]],
    "mul": [["a", "b"], ["prod"]],
    "clamp": [["x", "lo", "hi"], ["out"]],
    "sin": [["deg"], ["out"]],
    "dist": [["x", "y"], ["len", "angle"]],
    "out": [["in"], []],
}


def run_kind(kind, ins, param):
    if kind == "value":
        return [param]
    if kind == "add":
        return [ins[0] + ins[1]]
    if kind == "mul":
        return [ins[0] * ins[1]]
    if kind == "clamp":
        return [max(ins[1], min(ins[2], ins[0]))]
    if kind == "sin":
        return [round(math.sin(math.radians(ins[0])), 6)]
    if kind == "dist":
        return [math.hypot(ins[0], ins[1]), math.degrees(math.atan2(ins[1], ins[0]))]
    return [ins[0]]


class GraphError(Exception):
    pass


class Node:
    next_id = [1]

    def __init__(self, kind, x, y, param=0.0, ident=0):
        if kind not in KINDS:
            raise GraphError("no node kind %r" % kind)
        if ident == 0:
            ident = Node.next_id[0]
        Node.next_id[0] = max(Node.next_id[0], ident + 1)
        self.id = ident
        self.kind = kind
        self.x = float(x)
        self.y = float(y)
        self.param = param
        self.inputs = KINDS[kind][0]
        self.outputs = KINDS[kind][1]

    def height(self):
        return HEADER + PORT_GAP * max(len(self.inputs), len(self.outputs), 1) + 6

    def in_pos(self, i):
        return [self.x, self.y + HEADER + PORT_GAP * i + PORT_GAP / 2]

    def out_pos(self, i):
        return [self.x + NODE_W, self.y + HEADER + PORT_GAP * i + PORT_GAP / 2]

    def title(self):
        if self.kind == "value":
            return "value %g" % self.param
        return self.kind

    def to_dict(self):
        return {"id": self.id, "kind": self.kind, "x": round(self.x, 2), "y": round(self.y, 2), "param": self.param}


class Graph:
    def __init__(self):
        self.nodes = {}
        self.wires = []           # [from_id, out_index, to_id, in_index]
        self.changed = Signal()

    def add(self, node):
        self.nodes[node.id] = node
        self.changed.emit("add")
        return node

    def remove(self, ident):
        node = self.nodes.pop(ident)
        gone = [w for w in self.wires if w[0] == ident or w[2] == ident]
        self.wires = [w for w in self.wires if w[0] != ident and w[2] != ident]
        self.changed.emit("remove")
        return [node, gone]

    def wire_into(self, to_id, in_index):
        for w in self.wires:
            if w[2] == to_id and w[3] == in_index:
                return w
        return None

    def upstream(self, ident, seen=None):
        if seen is None:
            seen = set()
        for w in self.wires:
            if w[2] == ident and w[0] not in seen:
                seen.add(w[0])
                self.upstream(w[0], seen)
        return seen

    def connect(self, from_id, out_index, to_id, in_index):
        # an input takes one wire (the new one replaces the old); no cycles
        if from_id == to_id or to_id in self.upstream(from_id):
            raise GraphError("cycle %d -> %d" % (from_id, to_id))
        old = self.wire_into(to_id, in_index)
        if old is not None:
            self.wires.remove(old)
        w = [from_id, out_index, to_id, in_index]
        self.wires.append(w)
        self.changed.emit("connect")
        return old

    def order(self):
        # Kahn's algorithm, ties by id so the order is the same everywhere
        indeg = {i: 0 for i in self.nodes}
        outs = {}
        for w in self.wires:
            indeg[w[2]] += 1
            outs.setdefault(w[0], []).append(w[2])
        ready = sorted(i for i in indeg if indeg[i] == 0)
        result = []
        while ready:
            i = ready.pop(0)
            result.append(i)
            for j in sorted(outs.get(i, [])):
                indeg[j] -= 1
                if indeg[j] == 0:
                    ready.append(j)
                    ready.sort()
        return result

    def evaluate(self):
        values = {}
        for i in self.order():
            n = self.nodes[i]
            ins = []
            for k in range(len(n.inputs)):
                w = self.wire_into(i, k)
                ins.append(values[w[0]][w[1]] if w is not None else 0)
            values[i] = run_kind(n.kind, ins, n.param)
        return values

    def to_json(self):
        data = {
            "nodes": [self.nodes[i].to_dict() for i in sorted(self.nodes)],
            "wires": sorted(self.wires),
        }
        return json.dumps(data)

    def load_json(self, text):
        data = json.loads(text)
        self.nodes = {}
        self.wires = []
        for d in data["nodes"]:
            n = Node(d["kind"], d["x"], d["y"], d["param"], d["id"])
            self.nodes[n.id] = n
        for w in data["wires"]:
            self.wires.append(list(w))
        self.changed.emit("load")


def bezier(p0, p3, steps):
    # the wire from an output to an input: horizontal tangents
    dx = max(30.0, abs(p3[0] - p0[0]) * 0.5)
    p1 = [p0[0] + dx, p0[1]]
    p2 = [p3[0] - dx, p3[1]]
    pts = []
    for s in range(steps + 1):
        t = s / steps
        u = 1 - t
        a = u * u * u
        b = 3 * u * u * t
        c = 3 * u * t * t
        d = t * t * t
        pts.append([a * p0[0] + b * p1[0] + c * p2[0] + d * p3[0],
                    a * p0[1] + b * p1[1] + c * p2[1] + d * p3[1]])
    return pts


def seg_dist(px, py, a, b):
    vx = b[0] - a[0]
    vy = b[1] - a[1]
    l2 = vx * vx + vy * vy
    t = 0.0 if l2 == 0 else max(0.0, min(1.0, ((px - a[0]) * vx + (py - a[1]) * vy) / l2))
    return math.hypot(px - (a[0] + t * vx), py - (a[1] + t * vy))


# --- commands (undo) -----------------------------------------------------------

class Command:
    name = "?"

    def do(self, g):
        pass

    def undo(self, g):
        pass


class AddNode(Command):
    name = "add"

    def __init__(self, node):
        self.node = node

    def do(self, g):
        g.add(self.node)

    def undo(self, g):
        g.remove(self.node.id)


class DeleteNodes(Command):
    name = "delete"

    def __init__(self, ids):
        self.ids = sorted(ids)
        self.saved = []

    def do(self, g):
        self.saved = [g.remove(i) for i in self.ids]

    def undo(self, g):
        for node, wires in reversed(self.saved):
            g.nodes[node.id] = node
            g.wires.extend(wires)
        g.wires.sort()
        g.changed.emit("restore")


class MoveNodes(Command):
    name = "move"

    def __init__(self, ids, dx, dy):
        self.ids = ids
        self.dx = dx
        self.dy = dy

    def do(self, g):
        for i in self.ids:
            g.nodes[i].x += self.dx
            g.nodes[i].y += self.dy

    def undo(self, g):
        for i in self.ids:
            g.nodes[i].x -= self.dx
            g.nodes[i].y -= self.dy


class Connect(Command):
    name = "connect"

    def __init__(self, wire):
        self.wire = wire
        self.replaced = None

    def do(self, g):
        self.replaced = g.connect(*self.wire)

    def undo(self, g):
        g.wires.remove(list(self.wire))
        if self.replaced is not None:
            g.wires.append(self.replaced)
        g.changed.emit("disconnect")


# --- view ---------------------------------------------------------------------

class GraphView(Widget):
    # World coordinates (node x/y) map to the screen as screen = origin + world * zoom.
    def __init__(self, graph, parent=None):
        Widget.__init__(self, parent)
        self.graph = graph
        self.focusable = True
        self.ox = 0.0
        self.oy = 0.0
        self.zoom = 1.0
        self.selected = set()
        self.mode = ""           # "", "move", "pan", "band", "wire"
        self.press = [0, 0]
        self.last = [0, 0]
        self.band = None         # [x0, y0, x1, y1] screen
        self.wire_from = None    # [node id, out index]
        self.wire_end = [0, 0]
        self.moved = [0.0, 0.0]
        self.done = []
        self.undone = []
        self.errors = []
        self.selection_changed = Signal()
        graph.changed.connect(self.graph_changed)

    def graph_changed(self, what):
        self.update()

    def size_hint(self):
        return [400, 300]

    def to_screen(self, wx, wy):
        return [self.x + self.ox + wx * self.zoom, self.y + self.oy + wy * self.zoom]

    def to_world(self, sx, sy):
        return [(sx - self.x - self.ox) / self.zoom, (sy - self.y - self.oy) / self.zoom]

    def run(self, cmd):
        cmd.do(self.graph)
        self.done.append(cmd)
        self.undone = []
        self.update()

    def undo(self):
        if not self.done:
            return ""
        cmd = self.done.pop()
        cmd.undo(self.graph)
        self.undone.append(cmd)
        self.update()
        return cmd.name

    def redo(self):
        if not self.undone:
            return ""
        cmd = self.undone.pop()
        cmd.do(self.graph)
        self.done.append(cmd)
        self.update()
        return cmd.name

    def node_at(self, sx, sy):
        w = self.to_world(sx, sy)
        hits = [n for n in self.graph.nodes.values()
                if n.x <= w[0] < n.x + NODE_W and n.y <= w[1] < n.y + n.height()]
        return max(hits, key=lambda n: n.id, default=None)

    def port_at(self, sx, sy):
        # [node id, "in"/"out", index] of the port under the point, nearest first
        w = self.to_world(sx, sy)
        best = None
        best_d = PORT_R * 2.0
        for n in self.graph.nodes.values():
            for kind, count, pos in [["in", len(n.inputs), n.in_pos], ["out", len(n.outputs), n.out_pos]]:
                for i in range(count):
                    p = pos(i)
                    d = math.hypot(p[0] - w[0], p[1] - w[1])
                    if d < best_d:
                        best_d = d
                        best = [n.id, kind, i]
        return best

    def wire_at(self, sx, sy):
        for w in self.graph.wires:
            a = self.graph.nodes[w[0]].out_pos(w[1])
            b = self.graph.nodes[w[2]].in_pos(w[3])
            pts = bezier(a, b, 16)
            wp = self.to_world(sx, sy)
            if min(seg_dist(wp[0], wp[1], p, q) for p, q in zip(pts, pts[1:])) < 4 / self.zoom:
                return w
        return None

    def select(self, ids):
        ids = set(ids)
        if ids != self.selected:
            self.selected = ids
            self.update()
            self.selection_changed.emit(sorted(ids))

    def paint(self, p):
        p.rect(self.x, self.y, self.w, self.h, FIELD)
        step = 40 * self.zoom
        if step >= 8:
            gx = self.ox % step
            while gx < self.w:
                p.rect(int(self.x + gx), self.y, 1, self.h, GRID)
                gx += step
        for w in self.graph.wires:
            a = self.graph.nodes[w[0]].out_pos(w[1])
            b = self.graph.nodes[w[2]].in_pos(w[3])
            hot = w[0] in self.selected or w[2] in self.selected
            prev = None
            for q in bezier(a, b, 12):
                s = self.to_screen(q[0], q[1])
                if prev is not None:
                    p.line(int(prev[0]), int(prev[1]), int(s[0]), int(s[1]), 2, WIRE_HOT if hot else WIRE)
                prev = s
        for i in sorted(self.graph.nodes):
            n = self.graph.nodes[i]
            s = self.to_screen(n.x, n.y)
            x = int(s[0])
            y = int(s[1])
            w = int(NODE_W * self.zoom)
            h = int(n.height() * self.zoom)
            p.rect(x, y, w, h, PANEL)
            p.gradient(x, y, w, int(HEADER * self.zoom), ACCENT_HI if i in self.selected else ACCENT, ACCENT)
            p.frame(x, y, w, h, 1, FOCUS if i in self.selected else PANEL_BORDER)
            if self.zoom >= 0.6:
                p.text_in(x + 4, y, w - 8, int(HEADER * self.zoom), TEXT, n.title(), 0)
            for k, name in enumerate(n.inputs):
                q = self.to_screen(*n.in_pos(k))
                p.rect(int(q[0]) - 3, int(q[1]) - 3, 6, 6, TEXT)
            for k, name in enumerate(n.outputs):
                q = self.to_screen(*n.out_pos(k))
                p.rect(int(q[0]) - 3, int(q[1]) - 3, 6, 6, TEXT)
        if self.mode == "wire":
            a = self.graph.nodes[self.wire_from[0]].out_pos(self.wire_from[1])
            s = self.to_screen(a[0], a[1])
            p.line(int(s[0]), int(s[1]), self.wire_end[0], self.wire_end[1], 2, WIRE_HOT)
        if self.band is not None:
            b = self.band
            p.frame(min(b[0], b[2]), min(b[1], b[3]), abs(b[2] - b[0]) + 1, abs(b[3] - b[1]) + 1, 1, SEL)

    def mouse_press(self, ev):
        self.press = [ev.x, ev.y]
        self.last = [ev.x, ev.y]
        if ev.button == 2:
            self.mode = "pan"
            return
        if ev.button != 1:
            ev.ignore()
            return
        port = self.port_at(ev.x, ev.y)
        if port is not None and port[1] == "out":
            self.mode = "wire"
            self.wire_from = [port[0], port[2]]
            self.wire_end = [ev.x, ev.y]
            self.update()
            return
        n = self.node_at(ev.x, ev.y)
        if n is not None:
            if (ev.mods & MOD_SHIFT) != 0:
                self.select(self.selected ^ {n.id})
            elif n.id not in self.selected:
                self.select([n.id])
            self.mode = "move"
            self.moved = [0.0, 0.0]
            return
        if (ev.mods & MOD_SHIFT) == 0:
            self.select([])
        self.mode = "band"
        self.band = [ev.x, ev.y, ev.x, ev.y]

    def mouse_move(self, ev):
        dx = ev.x - self.last[0]
        dy = ev.y - self.last[1]
        self.last = [ev.x, ev.y]
        if self.mode == "pan":
            self.ox += dx
            self.oy += dy
            self.update()
        elif self.mode == "move":
            wdx = dx / self.zoom
            wdy = dy / self.zoom
            for i in self.selected:
                self.graph.nodes[i].x += wdx
                self.graph.nodes[i].y += wdy
            self.moved[0] += wdx
            self.moved[1] += wdy
            self.update()
        elif self.mode == "band":
            self.band[2] = ev.x
            self.band[3] = ev.y
            a = self.to_world(min(self.band[0], ev.x), min(self.band[1], ev.y))
            b = self.to_world(max(self.band[0], ev.x), max(self.band[1], ev.y))
            inside = [n.id for n in self.graph.nodes.values()
                      if a[0] <= n.x and n.x + NODE_W <= b[0] and a[1] <= n.y and n.y + n.height() <= b[1]]
            self.select(inside)
            self.update()
        elif self.mode == "wire":
            self.wire_end = [ev.x, ev.y]
            self.update()
        else:
            ev.ignore()

    def mouse_release(self, ev):
        mode = self.mode
        self.mode = ""
        if mode == "move" and (self.moved[0] != 0 or self.moved[1] != 0):
            # already moved while dragging: record the command without doing it again
            cmd = MoveNodes(sorted(self.selected), self.moved[0], self.moved[1])
            self.done.append(cmd)
            self.undone = []
        elif mode == "band":
            self.band = None
        elif mode == "wire":
            port = self.port_at(ev.x, ev.y)
            if port is not None and port[1] == "in":
                try:
                    self.run(Connect([self.wire_from[0], self.wire_from[1], port[0], port[2]]))
                except GraphError as e:
                    self.errors.append(str(e))
            self.wire_from = None
        self.update()

    def wheel(self, ev):
        # zoom around the mouse: the world point under it stays put
        before = self.to_world(ev.x, ev.y)
        z = self.zoom * (1.25 ** ev.delta)
        self.zoom = max(0.25, min(4.0, z))
        self.ox = ev.x - self.x - before[0] * self.zoom
        self.oy = ev.y - self.y - before[1] * self.zoom
        self.update()

    def frame_all(self):
        # zoom and pan so every node fits, with a margin
        if not self.graph.nodes:
            return
        ns = list(self.graph.nodes.values())
        x0 = min(n.x for n in ns)
        y0 = min(n.y for n in ns)
        x1 = max(n.x + NODE_W for n in ns)
        y1 = max(n.y + n.height() for n in ns)
        z = min((self.w - 40) / (x1 - x0), (self.h - 40) / (y1 - y0))
        self.zoom = max(0.25, min(4.0, z))
        self.ox = (self.w - (x1 - x0) * self.zoom) / 2 - x0 * self.zoom
        self.oy = (self.h - (y1 - y0) * self.zoom) / 2 - y0 * self.zoom
        self.update()

    def key_press(self, ev):
        k = ev.key
        ctrl = (ev.mods & MOD_CTRL) != 0
        if (k == KEY_DELETE or k == KEY_BACKSPACE) and self.selected:
            self.run(DeleteNodes(self.selected))
            self.select([])
        elif ctrl and k == ord("z"):
            self.undo()
        elif ctrl and k == ord("y"):
            self.redo()
        elif ctrl and k == ord("a"):
            self.select(self.graph.nodes.keys())
        elif k == KEY_HOME:
            self.frame_all()
        else:
            ev.ignore()
