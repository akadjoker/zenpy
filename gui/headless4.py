# Undo/redo and Shift+click in LineEdit and TextEdit. Must print the same in CPython and zen:
#   python3 gui/headless4.py   and   zen gui/headless4.py

from draw import digest, count_commands
from core import Application, KEY_LEFT, KEY_RIGHT, KEY_HOME, KEY_END, KEY_ENTER
from core import KEY_BACKSPACE, KEY_DELETE, MOD_SHIFT, MOD_CTRL
from layout import VBox
from widgets import Panel, LineEdit, BG
from textedit import TextEdit

step_no = [0]
t_now = [0]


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


def ctrl(app, ch, mods=0):
    return app.key_press(ord(ch), "", MOD_CTRL | mods)


def typ(app, s):
    for ch in s:
        app.key_press(ord(ch), ch, 0)


def click(app, x, y, mods=0):
    t_now[0] += 1000           # never a double click
    app.mouse_move(x, y)
    app.mouse_press(x, y, 1, mods)
    app.mouse_release(x, y, 1)


def le_state(e):
    return "text=%r cursor=%d sel=%r undo=%d redo=%d" % (
        e.text, e.cursor, e.selected_text(), len(e.undo_stack.done), len(e.undo_stack.undone))


def te_state(t):
    return "text=%r row=%d col=%d sel=%r undo=%d redo=%d" % (
        t.text()[:60], t.row, t.col, t.selected_text()[:30], len(t.undo_stack.done),
        len(t.undo_stack.undone))


def main():
    app = Application(480, 360)
    app.clock = clock
    root = Panel(None, BG, 0)
    box = VBox(8, 6)
    name = LineEdit("")
    box.add(name)
    ed = TextEdit("alpha beta\ngamma delta\nepsilon")
    box.add(ed, 1)
    root.set_layout(box)
    app.set_root(root)
    changes = [0]

    def count_change(*a):
        changes[0] += 1
    name.text_changed.connect(count_change)
    ed.text_changed.connect(count_change)
    show(app, "first frame")

    # LineEdit: a run of typing is one undo step per word; Backspace runs are one step
    click(app, name.x + 4, name.y + 4)
    typ(app, "hello world")
    print("     " + le_state(name))
    ctrl(app, "z")
    print("     " + le_state(name))
    ctrl(app, "z")
    print("     " + le_state(name))
    ctrl(app, "z")                       # nothing left: no change
    print("     " + le_state(name))
    ctrl(app, "y")
    ctrl(app, "z", MOD_SHIFT)            # Ctrl+Shift+Z redoes too
    print("     " + le_state(name))
    show(app, "line edit redone")
    key(app, KEY_BACKSPACE)
    key(app, KEY_BACKSPACE)
    key(app, KEY_BACKSPACE)
    print("     " + le_state(name))
    ctrl(app, "z")
    print("     " + le_state(name))
    # moving the cursor ends the run; typing after an undo drops the redo
    key(app, KEY_HOME)
    typ(app, "say ")
    key(app, KEY_END)
    typ(app, "!")
    print("     " + le_state(name))
    ctrl(app, "z")
    ctrl(app, "z")
    print("     " + le_state(name))
    typ(app, "X")
    print("     " + le_state(name))
    # typing over a selection is its own step and undo brings the selection back
    key(app, KEY_HOME)
    key(app, KEY_RIGHT, MOD_SHIFT | MOD_CTRL)
    typ(app, "hi")
    print("     " + le_state(name))
    ctrl(app, "z")
    print("     " + le_state(name))
    show(app, "line edit selection back")
    # Shift+click extends the selection from the cursor
    key(app, KEY_HOME)
    ty = name.y + name.h // 2
    click(app, name.x + name.w - 4, ty, MOD_SHIFT)
    print("     " + le_state(name))
    show(app, "line edit shift click")
    name.set_text("fresh")
    print("     " + le_state(name))

    # TextEdit
    click(app, ed.x + 10, ed.y + 6)
    key(app, KEY_END)
    typ(app, " one")
    key(app, KEY_ENTER)
    typ(app, "two")
    print("     " + te_state(ed))
    ctrl(app, "z")
    print("     " + te_state(ed))
    ctrl(app, "z")
    print("     " + te_state(ed))
    ctrl(app, "z")
    print("     " + te_state(ed))
    show(app, "text edit undone")
    ctrl(app, "y")
    ctrl(app, "y")
    print("     " + te_state(ed))
    # Backspace across a line break is in the same run
    key(app, KEY_BACKSPACE)
    key(app, KEY_BACKSPACE)
    key(app, KEY_BACKSPACE)
    key(app, KEY_BACKSPACE)
    print("     " + te_state(ed))
    ctrl(app, "z")
    print("     " + te_state(ed))
    key(app, KEY_DELETE, MOD_CTRL)
    print("     " + te_state(ed))
    ctrl(app, "z")
    print("     " + te_state(ed))
    # Shift+click selects across lines from the cursor
    key(app, KEY_HOME, MOD_CTRL)
    click(app, ed.x + 30, ed.y + 4 + ed.line_h * 2 + 3, MOD_SHIFT)
    print("     " + te_state(ed))
    show(app, "text edit shift click")
    ctrl(app, "x")
    print("     " + te_state(ed))
    ctrl(app, "z")
    print("     " + te_state(ed))
    show(app, "text edit cut undone")
    # paste is one step, read-only refuses undo
    key(app, KEY_END, MOD_CTRL)
    app.set_clipboard_text("p1\np2\np3")
    ctrl(app, "v")
    print("     " + te_state(ed))
    ed.read_only = True
    ctrl(app, "z")
    print("     " + te_state(ed))
    ed.read_only = False
    ctrl(app, "z")
    print("     " + te_state(ed))

    # big text: 10k lines, 300 edits; undo states share the line lists
    big = []
    for i in range(10000):
        big.append("row %d of the big text" % i)
    ed.set_text("\n".join(big))
    click(app, ed.x + 10, ed.y + 6)
    for i in range(300):
        key(app, KEY_END)
        typ(app, " x")
        key(app, KEY_RIGHT)
    print("     " + te_state(ed))
    print("     row 150: %r" % ed.lines[150])
    for i in range(250):
        ctrl(app, "z")
    print("     " + te_state(ed))
    print("     row 150: %r  row 10: %r" % (ed.lines[150], ed.lines[10]))
    for i in range(100):
        ctrl(app, "y")
    print("     " + te_state(ed))
    show(app, "big text")
    print("changes=%d repaints=%d" % (changes[0], app.repaints))


main()
