# RadioButton/ButtonGroup, SpinBox, Splitter, TreeView and TableView. Must print the same in
# CPython and zen:   python3 gui/headless5.py   and   zen gui/headless5.py

from draw import digest, count_commands
from core import Application, KEY_LEFT, KEY_RIGHT, KEY_UP, KEY_DOWN, KEY_HOME, KEY_END, KEY_ENTER
from core import KEY_PAGE_UP, KEY_PAGE_DOWN, KEY_BACKSPACE, KEY_SPACE, KEY_TAB, MOD_CTRL
from layout import VBox, HBox
from widgets import Panel, Label, BG
from views import ButtonGroup, RadioButton, SpinBox, Splitter, TreeNode, TreeView, TableView
from views import count_nodes

step_no = [0]
t_now = [0]
log = []


def clock():
    return t_now[0]


def show(app, what):
    built = app.build_frame()
    step_no[0] += 1
    c = count_commands(app.frame)
    print("%2d %-26s built=%s cmds=%d rects=%d text=%d digest=%s" % (
        step_no[0], what, str(built), len(app.frame), c[2], c[5], digest(app.frame)))


def key(app, k, mods=0):
    return app.key_press(k, "", mods)


def typ(app, s):
    for ch in s:
        app.key_press(ord(ch), ch, 0)


def click(app, x, y, double=False):
    t_now[0] += 1000
    app.mouse_move(x, y)
    app.mouse_press(x, y, 1)
    app.mouse_release(x, y, 1)
    if double:
        t_now[0] += 100
        app.mouse_press(x, y, 1)
        app.mouse_release(x, y, 1)


def drag(app, x0, y0, x1, y1, steps):
    t_now[0] += 1000
    app.mouse_move(x0, y0)
    app.mouse_press(x0, y0, 1)
    for i in range(1, steps + 1):
        app.mouse_move(x0 + (x1 - x0) * i // steps, y0 + (y1 - y0) * i // steps)
    app.mouse_release(x1, y1, 1)


def recorder(name):
    def rec(*args):
        log.append(name + ":" + ",".join(str(a) for a in args))
    return rec


def flush_log():
    if log:
        print("     log " + " | ".join(log))
        log.clear()


def make_tree():
    # a small file system: 3 levels plus one wide directory
    src = TreeNode("src", [TreeNode("core.py"), TreeNode("draw.py"),
                           TreeNode("ui", [TreeNode("menus.py"), TreeNode("views.py")])])
    docs = TreeNode("docs", [TreeNode("README.md")])
    big = TreeNode("assets")
    for i in range(40):
        d = big.add(TreeNode("pack%02d" % i))
        for j in range(i % 4):
            d.add(TreeNode("img%d_%d.png" % (i, j)))
    return [src, docs, big, TreeNode("setup.cfg")]


def make_table():
    names = ["delta", "Alpha", "charlie", "bravo", "Echo", "foxtrot", "golf", "Hotel", "india", "Juliet"]
    rows = []
    for i in range(60):
        name = names[i % len(names)] + str(i // len(names))
        score = (i * 37) % 23
        ratio = ((i * 13) % 17) / 4.0
        rows.append([name, score, ratio, "on" if i % 3 == 0 else "off"])
    return rows


def main():
    app = Application(640, 480)
    app.clock = clock
    root = Panel(None, BG, 0)
    top = HBox(6, 6)

    # left: radio buttons and spin boxes
    left = Panel()
    lbox = VBox(4, 6)
    group = ButtonGroup()
    radios = []
    for i, t in enumerate(["Low", "Medium", "High", "Ultra"]):
        r = RadioButton(t, None, i == 1)
        group.add(r, i)
        lbox.add(r)
        radios.append(r)
    group.changed.connect(recorder("quality"))
    radios[3].set_enabled(False)
    spin = SpinBox(0, 100, 50)
    spin.value_changed.connect(recorder("spin"))
    lbox.add(spin)
    fps = SpinBox(15, 240, 60)
    fps.suffix = " fps"
    fps.set_value(60)
    fps.value_changed.connect(recorder("fps"))
    lbox.add(fps)
    status = Label("ready")
    lbox.add(status)
    lbox.add_stretch()
    left.set_layout(lbox)
    top.add(left)

    # right: splitter with the tree above and the table below
    split = Splitter(False)
    tree = TreeView(make_tree())
    tree.current_changed.connect(recorder("cur"))
    tree.toggled.connect(recorder("toggle"))
    tree.activated.connect(recorder("open"))
    table = TableView([["name", 90], ["score", 60], ["ratio", 60], ["flag", 50]], make_table())
    table.sorted_by.connect(recorder("sort"))
    table.current_changed.connect(recorder("row"))
    split.add_pane(tree, 180)
    split.add_pane(table, 200)
    split.moved.connect(recorder("split"))
    top.add(split, 1)
    root.set_layout(top)
    app.set_root(root)
    show(app, "first frame")
    print("     nodes=%d rows=%d tree=%r table=%r" % (count_nodes(tree.roots), len(tree.rows),
          [tree.x, tree.y, tree.w, tree.h], [table.x, table.y, table.w, table.h]))

    # radio buttons: click, arrows wrap and skip the disabled one, space
    click(app, radios[0].x + 4, radios[0].y + 4)
    print("     checked=%s id=%d" % ([r.checked for r in radios], group.checked_id))
    key(app, KEY_UP)
    key(app, KEY_UP)
    print("     checked=%s id=%d focus=%s" % ([r.checked for r in radios], group.checked_id,
          app.focus.text if app.focus is not None else None))
    key(app, KEY_DOWN)
    key(app, KEY_SPACE)
    flush_log()
    show(app, "radios")

    # spin box: buttons, wheel, keys, clamping, typed text good and bad
    bx = spin.x + spin.w - 9
    click(app, bx, spin.y + 3)
    click(app, bx, spin.y + 3)
    click(app, bx, spin.y + spin.h - 3)
    app.wheel(spin.x + 5, spin.y + 5, 3)
    app.set_focus(spin)
    key(app, KEY_PAGE_UP)
    key(app, KEY_PAGE_UP)
    key(app, KEY_DOWN)
    print("     spin=%d text=%r" % (spin.value, spin.edit.text))
    click(app, spin.edit.x + 4, spin.edit.y + 4)
    key(app, KEY_END)
    for i in range(5):
        key(app, KEY_BACKSPACE)
    typ(app, " 42 ")
    key(app, KEY_ENTER)
    print("     spin=%d text=%r errors=%d" % (spin.value, spin.edit.text, spin.errors))
    key(app, KEY_HOME)
    typ(app, "x")
    key(app, KEY_ENTER)
    print("     spin=%d text=%r errors=%d" % (spin.value, spin.edit.text, spin.errors))
    key(app, KEY_END)
    for i in range(5):
        key(app, KEY_BACKSPACE)
    typ(app, "-7")
    key(app, KEY_ENTER)
    print("     spin=%d text=%r errors=%d" % (spin.value, spin.edit.text, spin.errors))
    click(app, fps.edit.x + 4, fps.edit.y + 4)
    key(app, KEY_END)
    for i in range(8):
        key(app, KEY_BACKSPACE)
    typ(app, "144 fps")
    key(app, KEY_ENTER)
    app.wheel(fps.x + 5, fps.y + 5, -200)
    print("     fps=%d text=%r errors=%d" % (fps.value, fps.edit.text, fps.errors))
    flush_log()
    show(app, "spin boxes")

    # tree: keys open and close, current moves out of a closed branch, double click, wheel
    click(app, tree.x + 40, tree.y + 4)
    key(app, KEY_RIGHT)
    key(app, KEY_RIGHT)
    key(app, KEY_DOWN)
    key(app, KEY_DOWN)
    key(app, KEY_RIGHT)
    key(app, KEY_RIGHT)
    key(app, KEY_DOWN)
    print("     rows=%d cur=%s top=%d" % (len(tree.rows), tree.current.path(), tree.top))
    tree.set_expanded(tree.roots[0], False)
    print("     rows=%d cur=%s" % (len(tree.rows), tree.current.path()))
    flush_log()
    show(app, "tree src closed")
    assets = tree.roots[2]
    tree.set_current(assets)
    key(app, KEY_RIGHT)
    key(app, KEY_END)
    print("     rows=%d cur=%s top=%d" % (len(tree.rows), tree.current.path(), tree.top))
    app.wheel(tree.x + 20, tree.y + 20, 2)
    ry = tree.y + 1 + 3 * tree.row_h + 2
    click(app, tree.x + 60, ry, True)
    print("     rows=%d cur=%s top=%d" % (len(tree.rows), tree.current.path(), tree.top))
    tree.expand_all()
    print("     all open rows=%d" % len(tree.rows))
    tree.expand_all(None, False)
    print("     all closed rows=%d cur=%s" % (len(tree.rows), tree.current.path()))
    key(app, KEY_ENTER)
    flush_log()
    show(app, "tree")

    # splitter: drag the handle down, past the limit, then up
    hy = split.y + split.sizes[0] + 2
    drag(app, split.x + 50, hy, split.x + 50, hy + 60, 4)
    print("     sizes=%s tree.h=%d table.y=%d" % (split.sizes, tree.h, table.y))
    hy = split.y + split.sizes[0] + 2
    drag(app, split.x + 50, hy, split.x + 50, hy + 1000, 3)
    print("     sizes=%s tree.h=%d table.h=%d" % (split.sizes, tree.h, table.h))
    hy = split.y + split.sizes[0] + 2
    drag(app, split.x + 50, hy, split.x + 50, split.y + 100, 5)
    print("     sizes=%s rows_visible=%d" % (split.sizes, tree.rows_visible()))
    flush_log()
    show(app, "splitter")

    # table: sort by each column, reverse, current row follows its data
    click(app, table.x + 20, table.y + table.row_h + 10)
    key(app, KEY_DOWN)
    key(app, KEY_DOWN)
    cur_row = table.order[table.current]
    for col in range(4):
        cx = table.x + 1 + sum(c[1] for c in table.columns[:col]) + 10
        click(app, cx, table.y + 4)
        first = [table.rows[i][0] for i in table.order[:5]]
        print("     sort %s: %s cur=%d" % (table.columns[col][0], first, table.current))
    rx = table.x + 1 + 90 + 60 + 10
    click(app, rx, table.y + 4)
    click(app, rx, table.y + 4)
    first = [table.cell_text(table.rows[i][2]) for i in table.order[:8]]
    print("     ratio desc: %s same row=%s" % (first, table.order[table.current] == cur_row))
    key(app, KEY_END)
    key(app, KEY_PAGE_UP)
    print("     current=%d top=%d stats=%s" % (table.current, table.top, table.column_stats(1)))
    st = table.column_stats(2)
    print("     ratio min=%.2f max=%.2f mean=%.4f none=%s" % (st["min"], st["max"], st["mean"],
          table.column_stats(0)))
    flush_log()
    show(app, "table")

    # resize the window: splitter keeps the first pane, the last one absorbs the change
    app.resize(800, 600)
    show(app, "resized")
    print("     sizes=%s split=%r" % (split.sizes, [split.x, split.y, split.w, split.h]))
    app.resize(300, 200)
    show(app, "small")
    print("     sizes=%s split=%r" % (split.sizes, [split.x, split.y, split.w, split.h]))
    print("repaints=%d" % app.repaints)


main()
