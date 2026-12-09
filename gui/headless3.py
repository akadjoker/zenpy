# Text editing and timers: LineEdit selection and clipboard, double/triple clicks, TextEdit
# (multi-line editing, selection, scrolling, 10k lines) and tooltips, with a clock moved by
# hand. Must print the same in CPython and zen:   python3 gui/headless3.py   and   zen gui/headless3.py

from draw import digest, count_commands
from core import Application, KEY_LEFT, KEY_RIGHT, KEY_UP, KEY_DOWN, KEY_HOME, KEY_END, KEY_ENTER
from core import KEY_BACKSPACE, KEY_DELETE, KEY_PAGE_DOWN, KEY_TAB, MOD_SHIFT, MOD_CTRL
from layout import VBox, HBox
from widgets import Panel, Label, Button, LineEdit, BG
from textedit import TextEdit

step_no = [0]


def show(app, what):
    built = app.build_frame()
    step_no[0] += 1
    c = count_commands(app.frame)
    print("%2d %-26s built=%s cmds=%d rects=%d text=%d repaints=%d digest=%s" % (
        step_no[0], what, str(built), len(app.frame), c[2], c[5], app.repaints, digest(app.frame)))


def key(app, k, mods=0):
    return app.key_press(k, "", mods)


def typ(app, s):
    for ch in s:
        app.key_press(ord(ch), ch, 0)


def press(app, x, y):
    app.mouse_move(x, y)
    app.mouse_press(x, y, 1)
    app.mouse_release(x, y, 1)


def le_state(e):
    return "text=%r cursor=%d sel=%r scroll=%d" % (e.text, e.cursor, e.selected_text(), e.scroll)


def te_state(t):
    return "lines=%d row=%d col=%d sel=%r top=%d left=%d bar=%s" % (
        len(t.lines), t.row, t.col, t.selected_text()[:40], t.top, t.left, str(t.vbar.visible))


def main():
    app = Application(480, 360)
    root = Panel(None, BG, 0)
    box = VBox(8, 6)
    row = HBox(0, 6)
    name = LineEdit("hello world foo_bar 42")
    other = LineEdit("")
    ok = Button("OK")
    ok.tooltip = "Accept the changes"
    row.add(name, 1)
    row.add(other, 1)
    row.add(ok)
    rp = Panel(None, BG, 0)
    rp.set_layout(row)
    box.add(rp)
    ed = TextEdit("first line\nsecond line here\n\nfourth")
    box.add(ed, 1)
    status = Label("tips", None)
    status.tooltip = "The status line"
    box.add(status)
    root.set_layout(box)
    app.set_root(root)
    changes = [0]

    def count_change():
        changes[0] += 1
    ed.text_changed.connect(count_change)
    show(app, "first frame")

    # LineEdit: click puts the cursor, shift+arrows select, typing replaces the selection
    ty = name.y + name.h // 2
    press(app, name.x + 4 + 3 * 8 + 2, ty)
    print("     " + le_state(name))
    key(app, KEY_RIGHT, MOD_SHIFT)
    key(app, KEY_RIGHT, MOD_SHIFT)
    show(app, "shift right x2")
    print("     " + le_state(name))
    typ(app, "LP")
    show(app, "type over selection")
    print("     " + le_state(name))
    key(app, KEY_RIGHT, MOD_CTRL | MOD_SHIFT)
    key(app, KEY_RIGHT, MOD_CTRL | MOD_SHIFT)
    print("     ctrl+shift right x2: " + le_state(name))
    key(app, KEY_LEFT)
    print("     left collapses: " + le_state(name))
    key(app, KEY_BACKSPACE, MOD_CTRL)
    print("     ctrl+backspace: " + le_state(name))

    # clipboard: Ctrl+A Ctrl+C, paste into the other field, cut, paste with newlines
    key(app, ord("a"), MOD_CTRL)
    key(app, ord("c"), MOD_CTRL)
    print("     clipboard=%r" % app.clipboard_text())
    app.set_focus(other)
    key(app, ord("v"), MOD_CTRL)
    key(app, ord("v"), MOD_CTRL)
    show(app, "paste twice")
    print("     other: " + le_state(other))
    key(app, KEY_HOME, MOD_SHIFT)
    key(app, ord("x"), MOD_CTRL)
    print("     cut all: other=%r clipboard=%r" % (other.text, app.clipboard_text()[:20]))
    app.set_clipboard_text("a\nb\tc")
    key(app, ord("v"), MOD_CTRL)
    print("     pasted newline/tab: %r" % other.text)
    print("     ctrl+s left to the app: used=%s" % str(key(app, ord("s"), MOD_CTRL)))

    # double click selects a word, triple click the whole line; slow clicks stay single
    app.set_focus(name)
    x = name.x + 4 + 10 * 8
    app.time_ms = 1000
    press(app, x, ty)
    app.time_ms = 1200
    press(app, x, ty)
    show(app, "double click")
    print("     " + le_state(name))
    app.time_ms = 1300
    press(app, x, ty)
    print("     triple: " + le_state(name))
    app.time_ms = 3000
    press(app, x, ty)
    app.time_ms = 3600
    press(app, x, ty)
    print("     slow: " + le_state(name))

    # drag selects, also past the right edge (scrolls)
    name.set_text("the quick brown fox jumps over the lazy dog again and again and again")
    key(app, KEY_HOME)
    app.time_ms = 10000
    app.mouse_move(name.x + 6, ty)
    app.mouse_press(name.x + 6, ty, 1)
    app.mouse_move(name.x + 60, ty)
    print("     drag: " + le_state(name))
    for i in range(30):
        app.mouse_move(name.x + name.w + 40, ty)
    app.mouse_release(name.x + name.w + 40, ty, 1)
    show(app, "drag past the edge")
    print("     " + le_state(name))

    # TextEdit: click, type, Enter splits, Backspace joins, arrows across lines
    app.time_ms = 20000
    press(app, ed.x + 4 + 6 * 8, ed.y + 4 + 2)
    print("     " + te_state(ed))
    typ(app, "XY")
    key(app, KEY_ENTER)
    typ(app, "Z")
    show(app, "type + enter")
    print("     " + te_state(ed) + " text=%r" % ed.text())
    key(app, KEY_HOME)
    key(app, KEY_BACKSPACE)
    print("     join: " + te_state(ed) + " text=%r" % ed.text())
    key(app, KEY_DOWN)
    key(app, KEY_DOWN)
    key(app, KEY_DOWN)
    print("     down x3 (goal column kept): " + te_state(ed))
    key(app, KEY_HOME)
    key(app, KEY_LEFT)
    key(app, KEY_LEFT)
    print("     left over two line breaks: " + te_state(ed))
    key(app, KEY_RIGHT)
    print("     right over one: " + te_state(ed))

    # multi-line selection, copy, delete, paste back
    key(app, KEY_HOME, MOD_CTRL)
    key(app, KEY_DOWN, MOD_SHIFT)
    key(app, KEY_END, MOD_SHIFT)
    show(app, "select two lines")
    print("     " + te_state(ed))
    key(app, ord("c"), MOD_CTRL)
    key(app, KEY_DELETE)
    print("     delete: " + te_state(ed) + " text=%r" % ed.text())
    key(app, KEY_END, MOD_CTRL)
    key(app, KEY_ENTER)
    key(app, ord("v"), MOD_CTRL)
    show(app, "paste at the end")
    print("     " + te_state(ed) + " text=%r" % ed.text())
    print("     text_changed=%d" % changes[0])

    # double click a word, triple click a line, drag across lines
    wx = ed.x + 4 + 2 * 8
    wy = ed.y + 4 + ed.line_h * 2 + 3
    app.time_ms = 30000
    press(app, wx, wy)
    app.time_ms = 30100
    press(app, wx, wy)
    print("     double: " + te_state(ed))
    app.time_ms = 30200
    press(app, wx, wy)
    print("     triple: " + te_state(ed))
    app.time_ms = 40000
    app.mouse_move(ed.x + 6, ed.y + 6)
    app.mouse_press(ed.x + 6, ed.y + 6, 1)
    app.mouse_move(ed.x + 40, ed.y + 4 + ed.line_h * 2 + 2)
    app.mouse_release(ed.x + 40, ed.y + 4 + ed.line_h * 2 + 2, 1)
    show(app, "drag two lines")
    print("     " + te_state(ed))

    # a long text: scroll bar, PgDn, wheel, Ctrl+End, long line scrolls sideways
    big = []
    for i in range(10000):
        big.append("line %d %s" % (i, "x" * (i % 7)))
    big[9999] = "the end " + "abcdefghij" * 12
    ed.set_text("\n".join(big))
    show(app, "10k lines")
    print("     " + te_state(ed) + " rows=%d" % ed.rows_visible())
    key(app, KEY_PAGE_DOWN)
    key(app, KEY_PAGE_DOWN)
    show(app, "PgDn x2")
    print("     " + te_state(ed))
    c = [ed.x + ed.w // 2, ed.y + ed.h // 2]
    for i in range(5):
        app.wheel(c[0], c[1], -1)
    show(app, "wheel down x5")
    print("     " + te_state(ed) + " bar=%d" % ed.vbar.value)
    key(app, KEY_END, MOD_CTRL)
    show(app, "Ctrl+End")
    print("     " + te_state(ed) + " bar=%d" % ed.vbar.value)
    vb = ed.vbar
    t = vb.thumb()
    app.mouse_move(vb.x + 5, vb.y + t[0] + 3)
    app.mouse_press(vb.x + 5, vb.y + t[0] + 3, 1)
    app.mouse_move(vb.x + 5, vb.y + vb.h // 2)
    app.mouse_release(vb.x + 5, vb.y + vb.h // 2, 1)
    show(app, "drag the bar")
    print("     " + te_state(ed))
    key(app, KEY_HOME)
    print("     Home on the long line: " + te_state(ed))
    print("     Tab moves focus: used=%s focus=%s" % (str(key(app, KEY_TAB)), type(app.focus).__name__))

    # tooltips: they show after resting TIP_DELAY on a widget and hide on a move to another,
    # on a press and on a key; tick says how long to wait
    app.time_ms = 50000
    oc = [ok.x + ok.w // 2, ok.y + ok.h // 2]
    app.mouse_move(oc[0], oc[1])
    print("     tick right away=%d" % app.tick())
    app.time_ms = 50300
    print("     tick at 300 ms=%d tip=%s" % (app.tick(), str(app.tip_for is not None)))
    app.mouse_move(oc[0] + 1, oc[1])
    app.time_ms = 50500
    app.tick()
    show(app, "tip on OK")
    print("     tip=%s %r at %d,%d %dx%d" % (str(app.tip_for is ok), app.tip.text, app.tip.x, app.tip.y,
                                              app.tip.w, app.tip.h))
    app.time_ms = 52000
    print("     tick while shown=%d" % app.tick())
    app.mouse_move(status.x + 5, status.y + 3)
    show(app, "move to the status")
    print("     tip=%s" % str(app.tip_for is not None))
    app.time_ms = 52600
    app.tick()
    show(app, "tip on status (flips up)")
    print("     tip %r at %d,%d" % (app.tip.text, app.tip.x, app.tip.y))
    key(app, KEY_LEFT)
    show(app, "key hides it")
    app.time_ms = 60000
    print("     tip=%s tick=%d (not again until the mouse moves on)" % (str(app.tip_for is not None), app.tick()))
    app.mouse_move(name.x + 5, name.y + 5)
    app.time_ms = 61000
    print("     no tooltip on the field: tick=%d" % app.tick())
    print("     frames=%d rebuilds=%d repaints=%d" % (app.frames, app.rebuilds, app.repaints))


main()
