# The node graph editor (graph.py): building, wiring, cycles, evaluation, drag, pan/zoom, rubber band,
# delete/undo/redo and JSON round trip. Must print the same in CPython and zen:
#   python3 gui/headless8.py   and   zen gui/headless8.py

import math
from draw import digest, count_commands
from core import Application, KEY_DELETE, KEY_HOME, MOD_SHIFT, MOD_CTRL
from layout import VBox
from widgets import Panel, Label, BG
from graph import Graph, Node, GraphView, GraphError, AddNode, bezier, seg_dist, run_kind, NODE_W

step_no = [0]
t_now = [0]


def clock():
    return t_now[0]


def show(app, what):
    built = app.build_frame()
    step_no[0] += 1
    c = count_commands(app.frame)
    print("%2d %-26s built=%s cmds=%d rects=%d lines=%d text=%d digest=%s" % (
        step_no[0], what, str(built), len(app.frame), c[2], c[4], c[5], digest(app.frame)))


def fmt(v):
    if isinstance(v, float):
        return "%.4f" % v
    return str(v)


def values_text(g):
    vals = g.evaluate()
    return " ".join("%d:%s" % (i, "/".join(fmt(x) for x in vals[i])) for i in sorted(vals) if vals[i])


def drag(app, x0, y0, x1, y1, steps=4, button=1, mods=0):
    t_now[0] += 1000
    app.mouse_move(x0, y0)
    app.mouse_press(x0, y0, button, mods)
    for i in range(1, steps + 1):
        app.mouse_move(x0 + (x1 - x0) * i // steps, y0 + (y1 - y0) * i // steps)
    app.mouse_release(x1, y1, button)


def click(app, x, y, mods=0):
    drag(app, x, y, x, y, 1, 1, mods)


def scr(view, wx, wy):
    s = view.to_screen(wx, wy)
    return [int(round(s[0])), int(round(s[1]))]


def math_checks():
    print("     kinds: sin30=%s dist=%s clamp=%s" % (run_kind("sin", [30], 0), [fmt(v) for v in run_kind("dist", [3, 4], 0)],
          run_kind("clamp", [15, 0, 10], 0)))
    pts = bezier([0.0, 0.0], [100.0, 50.0], 4)
    print("     bezier: %s" % " ".join("(%.3f,%.3f)" % (p[0], p[1]) for p in pts))
    print("     segdist: %.4f %.4f %.4f" % (seg_dist(5, 5, [0, 0], [10, 0]), seg_dist(-3, 4, [0, 0], [10, 0]),
          seg_dist(1, 1, [2, 2], [2, 2])))
    print("     round: %s %s %s %s" % (round(2.5), round(3.5), round(-0.5), round(1.005, 2)))
    print("     floor: %s %s %s %s" % (-7 // 2, -7.5 // 2, 7 % -3, -7.5 % 2))
    print("     fmt: %g %g %g %.3e %s" % (1e-5, 123456789.0, 0.1 + 0.2, 12345.678, 1.25 ** -2))
    print("     trig: %.6f %.6f %.6f" % (math.atan2(-1, -1), math.degrees(math.pi / 3), math.hypot(5, 12)))


def main():
    math_checks()
    app = Application(640, 420)
    app.clock = clock
    root = Panel(None, BG, 0)
    box = VBox(4, 4)
    info = Label("")
    box.add(info)
    g = Graph()
    view = GraphView(g)
    box.add(view, 1)
    root.set_layout(box)
    app.set_root(root)
    picks = []
    view.selection_changed.connect(lambda ids: picks.append(len(ids)))

    # build: value 3, value 4 -> dist -> clamp(lo=value 0, hi=value 4) -> out; add/mul on the side
    va = view.run(AddNode(Node("value", 20, 20, 3.0)))
    vb = view.run(AddNode(Node("value", 20, 90, 4.0)))
    ids = sorted(g.nodes)
    for kind, x, y, param in [["dist", 180, 40, 0], ["clamp", 340, 40, 0], ["value", 180, 160, 0.5],
                              ["value", 180, 230, 4.0], ["out", 500, 60, 0], ["mul", 340, 180, 0], ["sin", 500, 200, 0]]:
        view.run(AddNode(Node(kind, x, y, param)))
    ids = sorted(g.nodes)
    print("     ids=%s order=%s" % (ids, g.order()))
    show(app, "nodes")

    def wire(a, ai, b, bi):
        p = g.nodes[a].out_pos(ai)
        q = g.nodes[b].in_pos(bi)
        s = scr(view, p[0], p[1])
        t = scr(view, q[0], q[1])
        drag(app, s[0], s[1], t[0], t[1], 5)

    n = ids
    wire(n[0], 0, n[2], 0)        # 3 -> dist.x
    wire(n[1], 0, n[2], 1)        # 4 -> dist.y
    wire(n[2], 0, n[3], 0)        # len -> clamp.x
    wire(n[4], 0, n[3], 1)        # 0.5 -> clamp.lo
    wire(n[5], 0, n[3], 2)        # 4 -> clamp.hi
    wire(n[3], 0, n[6], 0)        # clamp -> out
    wire(n[2], 1, n[7], 0)        # angle -> mul.a
    wire(n[4], 0, n[7], 1)        # 0.5 -> mul.b
    wire(n[7], 0, n[8], 0)        # mul -> sin
    print("     wires=%d order=%s" % (len(g.wires), g.order()))
    print("     values " + values_text(g))
    # a cycle is refused; replacing a wire into the same input
    wire(n[6 - 3], 0, n[2], 0)    # clamp -> dist.x: cycle
    wire(n[5], 0, n[2], 0)        # 4 -> dist.x replaces 3
    print("     errors=%s wires=%d" % (view.errors, len(g.wires)))
    print("     values " + values_text(g))
    show(app, "wired")

    # hit tests: a wire, a port, a node and empty space
    w = g.wires[0]
    mid = bezier(g.nodes[w[0]].out_pos(w[1]), g.nodes[w[2]].in_pos(w[3]), 2)[1]
    ms = scr(view, mid[0], mid[1])
    hit = view.wire_at(ms[0], ms[1])
    print("     wire_at=%s port_at=%s node_at=%s empty=%s" % (
        hit, view.port_at(*scr(view, *g.nodes[n[3]].in_pos(2))), view.node_at(*scr(view, 350, 50)).kind,
        view.node_at(view.x + 630, view.y + 400)))

    # drag a node, then undo/redo the move
    s = scr(view, g.nodes[n[6]].x + 30, g.nodes[n[6]].y + 8)
    drag(app, s[0], s[1], s[0] + 37, s[1] - 21, 6)
    out = g.nodes[n[6]]
    print("     out at %.1f,%.1f undo=%d" % (out.x, out.y, len(view.done)))
    view.undo()
    print("     undo move: %.1f,%.1f" % (out.x, out.y))
    view.redo()
    print("     redo move: %.1f,%.1f" % (out.x, out.y))
    show(app, "dragged")

    # zoom around a point, pan with the middle button, then frame everything
    app.wheel(view.x + 200, view.y + 100, 2)
    print("     zoom=%.4f origin=%.2f,%.2f world under mouse=%s" % (
        view.zoom, view.ox, view.oy, [fmt(v) for v in view.to_world(view.x + 200, view.y + 100)]))
    app.wheel(view.x + 200, view.y + 100, -9)
    print("     zoom=%.4f (clamped)" % view.zoom)
    drag(app, view.x + 300, view.y + 300, view.x + 250, view.y + 280, 3, 2)
    print("     pan origin=%.2f,%.2f" % (view.ox, view.oy))
    show(app, "zoomed out")
    app.set_focus(view)
    app.key_press(KEY_HOME, "", 0)
    print("     framed zoom=%.4f origin=%.2f,%.2f" % (view.zoom, view.ox, view.oy))
    show(app, "framed")

    # rubber band around the left column, shift-click adds one, delete, undo
    a = scr(view, 10, 10)
    b = scr(view, 20 + NODE_W + 5, 90 + g.nodes[n[1]].height() + 5)
    drag(app, a[0], a[1], b[0], b[1], 4)
    print("     band selected=%s" % (sorted(view.selected),))
    s = scr(view, g.nodes[n[8]].x + 20, g.nodes[n[8]].y + 5)
    click(app, s[0], s[1], MOD_SHIFT)
    print("     plus shift=%s" % (sorted(view.selected),))
    app.key_press(KEY_DELETE, "", 0)
    print("     after delete nodes=%d wires=%d values %s" % (len(g.nodes), len(g.wires), values_text(g)))
    show(app, "deleted")
    app.key_press(ord("z"), "", MOD_CTRL)
    print("     undo delete nodes=%d wires=%d values %s" % (len(g.nodes), len(g.wires), values_text(g)))
    app.key_press(ord("a"), "", MOD_CTRL)
    print("     select all=%d picks=%s" % (len(view.selected), picks))

    # JSON round trip into a second graph gives the same values and the same file
    text = g.to_json()
    print("     json %d chars, starts %s" % (len(text), text[:60]))
    g2 = Graph()
    g2.load_json(text)
    print("     same values=%s same json=%s" % (values_text(g2) == values_text(g), g2.to_json() == text))
    try:
        Node("teleport", 0, 0)
    except GraphError as e:
        print("     GraphError: %s" % e)
    # 200 nodes in a chain: order and evaluation stay linear enough
    big = Graph()
    prev = big.add(Node("value", 0, 0, 1.0))
    for i in range(200):
        nx = big.add(Node("add" if i % 2 == 0 else "mul", 150 * (i + 1), 0))
        big.connect(prev.id, 0, nx.id, 0)
        big.connect(prev.id, 0, nx.id, 1)
        prev = nx
    vals = big.evaluate()
    print("     chain last=%s order len=%d" % (fmt(vals[prev.id][0]), len(big.order())))
    print("undo=%d redo=%d repaints=%d" % (len(view.done), len(view.undone), app.repaints))


main()
