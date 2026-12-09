# Rich text (richtext.py): markdown subset parsing, word wrap at several widths, links, drag selection,
# find, scrolling. Must print the same in CPython and zen:   python3 gui/headless9.py   and   zen gui/headless9.py

from draw import digest, count_commands
from core import Application, KEY_DOWN, KEY_END, KEY_HOME, KEY_PAGE_DOWN, MOD_CTRL
from layout import VBox
from widgets import Panel, Label, BG
from richtext import RichView, parse, parse_inline, split_words, wrap_runs, BOLD, ITALIC, CODE, LINKED

DOC = """# Zen GUI

A *retained* toolkit written in **pure zenpy**, tested against `CPython` line by line.
It keeps a cache of the commands each widget painted, and repaints only what changed.

## Features

- widgets: buttons, sliders, [lists](widgets.py) and trees
- text editing with **undo** and *selection*
  - nested items keep their own indent
- a spreadsheet, a node graph and forms
1. first build the tree
2. then call `app.set_root(root)`
10. ten is still a number

> Quotes are indented and marked with a bar on the left side of the view.

```
def main():
    app = Application(640, 480)
    app.run()
```

### Escapes and edge cases

Stars \\*not italic\\*, a [broken link(no.py) and an averyveryverylongwordthatcannotfitinasinglelineofthenarrowview.
Unclosed **bold runs to the end
"""


def show(app, what):
    built = app.build_frame()
    c = count_commands(app.frame)
    print("   %-24s built=%s cmds=%d rects=%d text=%d digest=%s" % (
        what, str(built), len(app.frame), c[2], c[5], digest(app.frame)))


def style_name(s):
    names = []
    for bit, name in [[BOLD, "b"], [ITALIC, "i"], [CODE, "c"], [LINKED, "l"]]:
        if s & bit:
            names.append(name)
    return "".join(names) or "-"


def runs_text(runs):
    return " ".join("%s:%r%s" % (style_name(r[1]), r[0], "->" + r[2] if r[2] else "") for r in runs)


def parser_checks():
    for src in ["plain", "**b** and *i*", "`co*de*` x", "a [t](u) b", "**bold *both* bold**", "\\*x\\*", "[a](b", "***"]:
        print("   inline %-24r %s" % (src, runs_text(parse_inline(src))))
    print("   words %r" % (split_words("  two  words here "),))
    for b in parse(DOC):
        print("   block %-5s lvl=%d mk=%-3s %s" % (b.kind, b.level, b.marker, b.plain()[:50].replace("\n", "|")))
    lines = wrap_runs(parse_inline("aaa bbb ccc **ddd eee** fff"), 80, 0)
    print("   wrap80 %s" % " / ".join("".join(pc[1] for pc in ln) for ln in lines))
    lines = wrap_runs([["abcdefghijklmnopqrstuvwxyz", 0, ""]], 60, 0)
    print("   cut %s" % " / ".join("%s@%d" % (ln[0][1], ln[0][4]) for ln in lines))


def main():
    parser_checks()
    app = Application(420, 300)
    t = [0]
    app.clock = lambda: t[0]
    root = Panel(None, BG, 0)
    box = VBox(4, 4)
    status = Label("")
    box.add(status)
    view = RichView(DOC)
    box.add(view, 1)
    root.set_layout(box)
    app.set_root(root)
    clicked = []
    view.link_clicked.connect(clicked.append)
    show(app, "first")
    print("   height=%d lines=%d" % (view.height, sum(len(b.lines) for b in view.blocks)))

    # widths: narrower view wraps more lines; layout stays the same for the same width
    for w in [420, 300, 200, 140]:
        app.resize(w, 300)
        app.build_frame()
        print("   width %d: height=%d lines=%s" % (w, view.height, [len(b.lines) for b in view.blocks]))
    app.resize(420, 300)
    show(app, "back to 420")

    # link: hover then click
    b = view.blocks[3]
    link_piece = None
    for y, pieces in b.lines:
        for pc in pieces:
            if pc[3] != "":
                link_piece = [y, pc]
    lx = view.x + 8 + link_piece[1][0] + 3
    ly = view.y + link_piece[0] - view.top + 3
    app.mouse_move(lx, ly)
    print("   hover=%r" % view.hover_url)
    t[0] += 1000
    app.mouse_press(lx, ly, 1)
    app.mouse_release(lx, ly, 1)
    print("   clicked=%s" % (clicked,))
    show(app, "link")

    # drag a selection across two blocks and copy it
    p0 = view.blocks[1].lines[0]
    p1 = view.blocks[1].lines[1]
    x0 = view.x + 8 + 20
    y0 = view.y + p0[0] - view.top + 3
    y1 = view.y + view.blocks[2].lines[0][0] - view.top + 3
    t[0] += 1000
    app.mouse_move(x0, y0)
    app.mouse_press(x0, y0, 1)
    for k in range(1, 5):
        app.mouse_move(x0 + 10 * k, y0 + (y1 - y0) * k // 4)
    app.mouse_release(x0 + 40, y1, 1)
    print("   sel=%s" % (view.sel,))
    app.set_focus(view)
    app.key_press(ord("c"), "", MOD_CTRL)
    print("   copied=%r" % app.clipboard_text())
    show(app, "selected")

    # find: case-insensitive, scrolls to the first match
    for word in ["the", "ZEN", "nothing here", "", "line"]:
        n = view.find(word)
        print("   find %r: %d top=%d first=%s" % (word, n, view.top, view.found[0] if view.found else None))
    show(app, "found")

    # scroll by keys and wheel
    view.find("")
    app.key_press(KEY_END, "", 0)
    print("   end top=%d max=%d" % (view.top, view.max_top()))
    app.key_press(KEY_HOME, "", 0)
    app.key_press(KEY_PAGE_DOWN, "", 0)
    app.key_press(KEY_DOWN, "", 0)
    print("   page+down top=%d" % view.top)
    app.wheel(view.x + 50, view.y + 50, -2)
    print("   wheel top=%d" % view.top)
    show(app, "scrolled")

    # a long generated document
    parts = []
    for i in range(300):
        parts.append("## Section %d" % i)
        parts.append("Paragraph %d has **some bold** words, a [link %d](s%d) and `code %d` in it. " % (i, i, i, i) * 3)
        if i % 10 == 0:
            parts.append("- item a\n- item b\n  - nested\n")
        parts.append("")
    view.set_markdown("\n".join(parts))
    print("   big: blocks=%d height=%d lines=%d" % (len(view.blocks), view.height, sum(len(b.lines) for b in view.blocks)))
    n = view.find("link 299")
    print("   find last: %d top=%d" % (n, view.top))
    show(app, "big")
    print("   repaints=%d" % app.repaints)


main()
