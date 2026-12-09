# The spreadsheet (sheet.py) driven by keys and clicks, and its formula engine on its own.
# Must print the same in CPython and zen:   python3 gui/headless6.py   and   zen gui/headless6.py

from draw import digest, count_commands
from core import Application, KEY_LEFT, KEY_RIGHT, KEY_UP, KEY_DOWN, KEY_HOME, KEY_ENTER, KEY_TAB
from core import KEY_ESCAPE, KEY_DELETE, MOD_SHIFT, MOD_CTRL
from layout import VBox
from widgets import Panel, Label, BG
from sheet import Sheet, SheetView, SheetError, tokenize, Parser, shift_formula, col_name, col_index
from sheet import parse_ref, to_text, cell_name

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


def ctrl(app, ch):
    return app.key_press(ord(ch), "", MOD_CTRL)


def typ(app, s):
    for ch in s:
        app.key_press(ord(ch), ch, 0)


def enter_cell(app, s):
    typ(app, s)
    key(app, KEY_ENTER)


def click(app, x, y, mods=0, double=False):
    t_now[0] += 1000
    app.mouse_move(x, y)
    app.mouse_press(x, y, 1, mods)
    app.mouse_release(x, y, 1)
    if double:
        t_now[0] += 50
        app.mouse_press(x, y, 1, mods)
        app.mouse_release(x, y, 1)


def engine_checks():
    print("     cols: %s" % ([col_name(c) for c in [0, 1, 25, 26, 27, 51, 52, 701, 702, 18277]],))
    print("     back: %s" % ([col_index(col_name(c)) for c in [0, 25, 26, 701, 702, 18277]],))
    print("     refs: %s" % ([parse_ref(s) for s in ["A1", "$B$7", "AA10", "A0", "ABCD1", "Z", "c3", "$C9"]],))
    for src in ["1+2*3", "2^3^2", "-2^2", "(1+2)*3", "\"a\"&\"b\"", "SUM(A1:B2, 4)", "1<>2", "A1>=B$3",
                "1..2", "\"open", "1 # 2", "IF(1,2", "1+", "FOO", "MAX()"]:
        try:
            tree = Parser(tokenize(src)).parse()
            print("     parse %-14s -> %s" % (src, tree))
        except SheetError as e:
            print("     parse %-14s -> %s %s" % (src, e.code, e.detail))
    for src, dr, dc in [["A1+B2", 1, 1], ["$A1+B$2+$C$3", 2, 2], ["SUM(A1:A3)&\"A1\"", 0, 3], ["A1", -1, 0],
                        ["b2*2", 1, 0]]:
        print("     shift %-18s %d,%d -> %s" % (src, dr, dc, shift_formula(src, dr, dc)))


def model_checks():
    s = Sheet(50, 10)
    log = []
    s.changed.connect(lambda name: log.append(name))
    s.set(0, 0, "10")
    s.set(1, 0, "32")
    s.set(2, 0, "2.5")
    s.set(3, 0, "=SUM(A1:A3)")
    s.set(4, 0, "=A4/COUNT(A1:A3)")
    s.set(5, 0, "=A5*2-A1")
    print("     " + s.dump())
    s.set(0, 0, "20")
    print("     " + s.dump() + " evals=%d" % s.evals)
    # errors travel through the cells that read them
    s.set(0, 1, "=A1/0")
    s.set(1, 1, "=B1+1")
    s.set(2, 1, "=IF(A1>5, \"big\", B1)")
    s.set(3, 1, "=NOPE(1)")
    s.set(4, 1, "=A1+\"x\"")
    s.set(5, 1, "=Z99")
    s.set(6, 1, "=1+")
    print("     " + " ".join("%s=%s" % (cell_name(r, 1), to_text(s.value(r, 1))) for r in range(7)))
    # a cycle, then breaking it
    s.set(0, 2, "=C2+1")
    s.set(1, 2, "=C3+1")
    s.set(2, 2, "=C1+1")
    s.set(3, 2, "=C1*2")
    print("     cycle: " + " ".join(to_text(s.value(r, 2)) for r in range(4)))
    s.set(2, 2, "5")
    print("     broken: " + " ".join(to_text(s.value(r, 2)) for r in range(4)))
    # text, comparisons and functions
    s.set(0, 3, "apple")
    s.set(1, 3, "Banana")
    s.set(2, 3, "=D1<D2")
    s.set(3, 3, "=UPPER(D1)&\"-\"&LEN(D2)")
    s.set(4, 3, "=CONCAT(D1, 1, 2.5, \"!\")")
    s.set(5, 3, "=ROUND(A3*1.2345, 2)")
    s.set(6, 3, "=ABS(-A2)+MIN(A1:A3)+MAX(A1:A3)")
    s.set(7, 3, "=AVG(E1:E3)")
    s.set(8, 3, "=2^0.5")
    s.set(9, 3, "=10/4")
    s.set(10, 3, "=7/7")
    s.set(11, 3, "=TRUE+TRUE")
    print("     " + " ".join("%s=%s" % (cell_name(r, 3), to_text(s.value(r, 3))) for r in range(12)))
    # a long chain: every cell reads the one above
    s.set(0, 5, "1")
    for r in range(1, 40):
        s.set(r, 5, "=F%d+%d" % (r, r))
    before = s.evals
    s.set(0, 5, "100")
    print("     chain end=%s evals=%d log=%d last=%s" % (to_text(s.value(39, 5)), s.evals - before, len(log), log[-1]))
    s.set(0, 0, "")
    print("     A1 cleared: A4=%s A6=%s cells=%d" % (to_text(s.value(3, 0)), to_text(s.value(5, 0)), len(s.cells)))


def ui_checks():
    app = Application(520, 340)
    app.clock = clock
    root = Panel(None, BG, 0)
    box = VBox(4, 4)
    where = Label("A1")
    box.add(where)
    sheet = Sheet(100, 26)
    view = SheetView(sheet)
    box.add(view, 1)
    root.set_layout(box)
    app.set_root(root)
    view.current_changed.connect(where.set_text)
    app.set_focus(view)
    show(app, "empty sheet")

    # type a column of numbers and a total
    for v in ["12", "30", "8.5", "=SUM(A1:A3)"]:
        enter_cell(app, v)
    print("     cur=%s %s" % (where.text, sheet.dump()))
    # Tab moves right while editing; Escape cancels
    key(app, KEY_UP)
    key(app, KEY_RIGHT)
    enter_cell(app, "=A4*2")
    typ(app, "junk")
    key(app, KEY_ESCAPE)
    print("     cur=%s %s editing=%s" % (where.text, sheet.dump(), view.editing))
    show(app, "typed")

    # copy A1:B4, paste at C1: formulas shift
    click(app, view.x + view.head_w + 5, view.y + view.row_h + 5)
    key(app, KEY_DOWN, MOD_SHIFT)
    key(app, KEY_DOWN, MOD_SHIFT)
    key(app, KEY_DOWN, MOD_SHIFT)
    key(app, KEY_RIGHT, MOD_SHIFT)
    print("     block=%s" % (view.block(),))
    ctrl(app, "c")
    print("     clipboard=%r" % app.clipboard_text())
    key(app, KEY_HOME)
    key(app, KEY_UP)
    key(app, KEY_UP)
    key(app, KEY_UP)
    key(app, KEY_RIGHT)
    key(app, KEY_RIGHT)
    ctrl(app, "v")
    print("     " + sheet.dump())
    print("     C4 src=%r D4 src=%r" % (sheet.src(3, 2), sheet.src(3, 3)))
    show(app, "pasted")
    # change a source cell: both copies update
    click(app, view.x + view.head_w + 5, view.y + view.row_h * 2 + 5, 0, True)
    print("     editing=%s text=%r" % (view.editing, view.editor.text))
    for i in range(2):
        key(app, 8)
    enter_cell(app, "100")
    print("     " + sheet.dump())
    # undo the edit and the paste, redo the paste
    ctrl(app, "z")
    print("     undo1 " + sheet.dump())
    ctrl(app, "z")
    print("     undo2 " + sheet.dump())
    ctrl(app, "y")
    print("     redo  " + sheet.dump())
    show(app, "undo redo")
    # delete a block, cells reading it see empty
    click(app, view.x + view.head_w + 5, view.y + view.row_h + 5)
    key(app, KEY_DOWN, MOD_SHIFT)
    key(app, KEY_DELETE)
    print("     deleted " + sheet.dump())
    ctrl(app, "z")
    print("     back    " + sheet.dump())
    # walk far right and down: the view scrolls
    for i in range(30):
        key(app, KEY_RIGHT)
    for i in range(60):
        key(app, KEY_DOWN)
    print("     cur=%s top=%d left=%d" % (where.text, view.top, view.left))
    enter_cell(app, "=A4+C4")
    print("     Z62=%s" % to_text(sheet.value(61, 25)))
    show(app, "scrolled")
    print("undo=%d redo=%d evals=%d repaints=%d" % (len(view.undo_stack.done), len(view.undo_stack.undone),
          sheet.evals, app.repaints))


engine_checks()
model_checks()
ui_checks()
