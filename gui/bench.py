# Toolkit workload for timing: a 40x25 grid of buttons, hover sweeps, resizes, typing,
# a 100k-item list scrolled by keys. Prints only deterministic counts and digests (same in
# CPython and zen); time it from outside:  time zen gui/bench.py  /  time python3 gui/bench.py

from draw import digest
from core import Application, KEY_DOWN, KEY_PAGE_DOWN
from layout import VBox, GridLayout
from widgets import Panel, Button, LineEdit, ListView, Label, BG

COLS = 40
ROWS = 25


def build(app):
    root = Panel(None, BG, 0)
    box = VBox(4, 4)
    grid = GridLayout(2, 0)
    buttons = []
    clicks = [0]

    def clicked():
        clicks[0] += 1

    for r in range(ROWS):
        for c in range(COLS):
            b = Button("%d" % (r * COLS + c))
            b.clicked.connect(clicked)
            grid.add(b, r, c)
            buttons.append(b)
    for c in range(COLS):
        grid.set_col_stretch(c, 1)
    holder = Panel(None, BG, 0)
    holder.set_layout(grid)
    box.add(holder, 1)
    edit = LineEdit("")
    box.add(edit)
    items = []
    for i in range(100000):
        items.append("row %d" % i)
    lst = ListView(items)
    box.add(lst, 1)
    status = Label("ready")
    box.add(status)
    root.set_layout(box)
    app.set_root(root)
    return [buttons, edit, lst, status, clicks]


def main():
    app = Application(1600, 1000)
    parts = build(app)
    buttons = parts[0]
    edit = parts[1]
    lst = parts[2]
    status = parts[3]
    clicks = parts[4]
    app.build_frame()
    print("first: cmds=%d repaints=%d digest=%s" % (len(app.frame), app.repaints, digest(app.frame)))

    # hover sweep over the grid: two widgets change per move at most
    r0 = app.repaints
    f0 = app.frames
    for k in range(20000):
        x = (k * 37) % 1600
        y = (k * 11) % 500
        app.mouse_move(x, y)
        app.build_frame()
    print("sweep: frames=%d repaints=%d" % (app.frames - f0, app.repaints - r0))

    # click every 7th button
    for i in range(0, len(buttons), 7):
        b = buttons[i]
        cx = b.x + b.w // 2
        cy = b.y + b.h // 2
        app.mouse_move(cx, cy)
        app.mouse_press(cx, cy, 1)
        app.mouse_release(cx, cy, 1)
        app.build_frame()
    print("clicks=%d" % clicks[0])

    # resizes: full layout of 1000+ widgets each time
    r0 = app.repaints
    for k in range(40):
        app.resize(1200 + k * 10, 800 + k * 5)
        app.build_frame()
    print("resize: repaints=%d digest=%s" % (app.repaints - r0, digest(app.frame)))

    # typing
    app.set_focus(edit)
    for k in range(3000):
        ch = chr(97 + k % 26)
        app.key_press(ord(ch), ch, 0)
        app.build_frame()
    print("typed=%d scroll=%d" % (len(edit.text), edit.scroll))

    # list navigation
    app.set_focus(lst)
    for k in range(5000):
        app.key_press(KEY_DOWN, "", 0)
        if k % 10 == 0:
            app.key_press(KEY_PAGE_DOWN, "", 0)
        app.build_frame()
    status.set_text("current %d" % lst.current)
    app.build_frame()
    print("list: current=%d top=%d frames=%d digest=%s" % (lst.current, lst.top, app.frames, digest(app.frame)))


main()
