# More widgets: RadioButton + ButtonGroup, SpinBox, Splitter, TreeView, TableView.

from draw import text_width, line_h, char_w
from core import Widget, Signal, KEY_ENTER, KEY_SPACE, KEY_LEFT, KEY_RIGHT, KEY_UP, KEY_DOWN
from core import KEY_HOME, KEY_END, KEY_PAGE_UP, KEY_PAGE_DOWN, KEY_BACKSPACE, MOD_SHIFT, MOD_CTRL
from widgets import LineEdit, TEXT, TEXT_DIM, PANEL, PANEL_BORDER, FIELD, FOCUS, ACCENT, ACCENT_HI
from widgets import SEL, ROW_ALT, BTN_TOP, BTN_BOTTOM, BTN_DOWN

HANDLE = 6               # splitter handle thickness
INDENT = 16              # tree indent per level


class ButtonGroup:
    # Exclusive radio buttons: checking one unchecks the others.
    def __init__(self):
        self.buttons = []
        self.checked_id = -1
        self.changed = Signal()

    def add(self, button, ident):
        button.group = self
        button.ident = ident
        self.buttons.append(button)
        if button.checked:
            self.check(button)

    def check(self, button):
        for b in self.buttons:
            if b is not button and b.checked:
                b.checked = False
                b.update()
        if self.checked_id != button.ident:
            self.checked_id = button.ident
            self.changed.emit(button.ident)

    def button(self, ident):
        for b in self.buttons:
            if b.ident == ident:
                return b
        return None


class RadioButton(Widget):
    def __init__(self, text, parent=None, checked=False):
        Widget.__init__(self, parent)
        self.text = text
        self.checked = checked
        self.focusable = True
        self.group = None
        self.ident = 0

    def size_hint(self):
        return [line_h() + 6 + text_width(self.text), line_h() + 4]

    def set_checked(self):
        if not self.checked:
            self.checked = True
            self.update()
        if self.group is not None:
            self.group.check(self)

    def paint(self, p):
        s = line_h() - 2
        bx = self.x
        by = self.y + (self.h - s) // 2
        ring = FOCUS if self.focused else (ACCENT_HI if self.hovered else TEXT_DIM)
        p.rect(bx, by, s, s, FIELD)
        p.frame(bx, by, s, s, 1, ring)
        if self.checked:
            p.rect(bx + 4, by + 4, s - 8, s - 8, ACCENT)
        p.text_in(self.x + s + 6, self.y, self.w - s - 6, self.h, TEXT if self.enabled else TEXT_DIM, self.text, 0)

    def mouse_press(self, ev):
        if ev.button != 1:
            ev.ignore()

    def mouse_release(self, ev):
        if self.contains(ev.x, ev.y):
            self.set_checked()

    def key_press(self, ev):
        k = ev.key
        if k == KEY_SPACE:
            self.set_checked()
        elif self.group is not None and k in (KEY_UP, KEY_DOWN, KEY_LEFT, KEY_RIGHT):
            # arrows move inside the group and check the one they land on
            bs = [b for b in self.group.buttons if b.visible and b.enabled]
            i = bs.index(self)
            step = -1 if k == KEY_UP or k == KEY_LEFT else 1
            nxt = bs[(i + step) % len(bs)]
            nxt.set_checked()
            self.app.set_focus(nxt)
        else:
            ev.ignore()


class SpinBox(Widget):
    # An integer field with up/down buttons, wheel and arrow keys; typed text is parsed on Enter.
    def __init__(self, lo, hi, value, parent=None):
        Widget.__init__(self, parent)
        self.lo = lo
        self.hi = hi
        self.value = value
        self.step = 1
        self.suffix = ""
        self.focusable = True
        self.edit = LineEdit(self.format(value), self)
        self.edit.return_pressed.connect(self.commit)
        self.pressed = 0         # -1 down button, 1 up button, 0 none
        self.errors = 0          # texts that did not parse
        self.value_changed = Signal()

    def format(self, v):
        return "%d%s" % (v, self.suffix)

    def size_hint(self):
        digits = max(len(str(self.lo)), len(str(self.hi))) + len(self.suffix)
        return [digits * char_w() + 40, line_h() + 10]

    def resized(self):
        self.edit.set_geometry(self.x, self.y, self.w - 18, self.h)

    def set_value(self, v):
        v = max(self.lo, min(self.hi, v))
        changed = v != self.value
        self.value = v
        self.edit.set_text(self.format(v))
        if changed:
            self.update()
            self.value_changed.emit(v)

    def parse(self, s):
        s = s.strip()
        if self.suffix != "" and s.endswith(self.suffix):
            s = s[:len(s) - len(self.suffix)].strip()
        try:
            return int(s)
        except ValueError:
            self.errors += 1
            return None

    def commit(self):
        v = self.parse(self.edit.text)
        if v is None:
            self.set_value(self.value)   # put the old text back
        else:
            self.set_value(v)

    def paint(self, p):
        bx = self.x + self.w - 18
        half = self.h // 2
        for i in range(2):
            down = (self.pressed == 1 and i == 0) or (self.pressed == -1 and i == 1)
            by = self.y + i * half
            if down:
                p.rect(bx, by, 18, half, BTN_DOWN)
            else:
                p.gradient(bx, by, 18, half, BTN_TOP, BTN_BOTTOM)
            p.frame(bx, by, 18, half, 1, PANEL_BORDER)
            p.text_in(bx, by, 18, half, TEXT, "^" if i == 0 else "v", 1)

    def mouse_press(self, ev):
        if ev.button != 1 or ev.x < self.x + self.w - 18:
            ev.ignore()
            return
        self.pressed = 1 if ev.y < self.y + self.h // 2 else -1
        self.set_value(self.value + self.pressed * self.step)
        self.update()

    def mouse_release(self, ev):
        self.pressed = 0
        self.update()

    def wheel(self, ev):
        self.set_value(self.value + ev.delta * self.step)

    def key_press(self, ev):
        k = ev.key
        if k == KEY_UP:
            self.set_value(self.value + self.step)
        elif k == KEY_DOWN:
            self.set_value(self.value - self.step)
        elif k == KEY_PAGE_UP:
            self.set_value(self.value + self.step * 10)
        elif k == KEY_PAGE_DOWN:
            self.set_value(self.value - self.step * 10)
        else:
            ev.ignore()


class Splitter(Widget):
    # Children side by side (or stacked) with handles to drag between them. sizes[i] is the
    # length of child i along the main axis; dragging a handle moves length between two neighbours.
    def __init__(self, horizontal, parent=None):
        Widget.__init__(self, parent)
        self.horizontal = horizontal
        self.sizes = []
        self.drag = -1           # handle being dragged
        self.drag_from = 0
        self.drag_sizes = []
        self.min_size = 20
        self.moved = Signal()

    def add_pane(self, w, size):
        self.add(w)
        self.sizes.append(size)

    def size_hint(self):
        main = sum(self.sizes) + HANDLE * max(0, len(self.sizes) - 1)
        cross = 0
        for c in self.children:
            h = c.hint()
            cross = max(cross, h[1] if self.horizontal else h[0])
        return [main, cross] if self.horizontal else [cross, main]

    def length(self):
        return self.w if self.horizontal else self.h

    def fit(self):
        # stretch or shrink the last panes so the sizes fill the widget
        avail = self.length() - HANDLE * max(0, len(self.sizes) - 1)
        extra = avail - sum(self.sizes)
        i = len(self.sizes) - 1
        while extra != 0 and i >= 0:
            new = max(self.min_size, self.sizes[i] + extra)
            extra -= new - self.sizes[i]
            self.sizes[i] = new
            i -= 1

    def relayout(self):
        if self.w <= 0 or len(self.children) == 0:
            return
        self.fit()
        pos = self.x if self.horizontal else self.y
        for c, s in zip(self.children, self.sizes):
            if self.horizontal:
                c.set_geometry(pos, self.y, s, self.h)
            else:
                c.set_geometry(self.x, pos, self.w, s)
            pos += s + HANDLE

    def handle_at(self, px, py):
        pos = self.x if self.horizontal else self.y
        at = px if self.horizontal else py
        for i, s in enumerate(self.sizes[:-1]):
            pos += s
            if pos <= at < pos + HANDLE:
                return i
            pos += HANDLE
        return -1

    def paint(self, p):
        pos = self.x if self.horizontal else self.y
        for i, s in enumerate(self.sizes[:-1]):
            pos += s
            color = ACCENT if i == self.drag else PANEL_BORDER
            if self.horizontal:
                p.rect(pos, self.y, HANDLE, self.h, color)
            else:
                p.rect(self.x, pos, self.w, HANDLE, color)
            pos += HANDLE

    def mouse_press(self, ev):
        i = self.handle_at(ev.x, ev.y)
        if ev.button != 1 or i < 0:
            ev.ignore()
            return
        self.drag = i
        self.drag_from = ev.x if self.horizontal else ev.y
        self.drag_sizes = list(self.sizes)
        self.update()

    def mouse_move(self, ev):
        if self.drag < 0:
            ev.ignore()
            return
        i = self.drag
        d = (ev.x if self.horizontal else ev.y) - self.drag_from
        a = self.drag_sizes[i]
        b = self.drag_sizes[i + 1]
        d = max(self.min_size - a, min(b - self.min_size, d))
        if self.sizes[i] != a + d:
            self.sizes[i] = a + d
            self.sizes[i + 1] = b - d
            self.relayout()
            self.update()
            self.moved.emit(i, self.sizes[i])

    def mouse_release(self, ev):
        if self.drag >= 0:
            self.drag = -1
            self.update()


class TreeNode:
    def __init__(self, text, children=None):
        self.text = text
        self.children = children if children is not None else []
        self.expanded = False
        self.parent = None
        for c in self.children:
            c.parent = self

    def add(self, node):
        node.parent = self
        self.children.append(node)
        return node

    def depth(self):
        d = 0
        n = self.parent
        while n is not None:
            d += 1
            n = n.parent
        return d

    def path(self):
        parts = []
        n = self
        while n is not None:
            parts.append(n.text)
            n = n.parent
        return "/".join(reversed(parts))


def walk_visible(nodes):
    # the rows a tree shows: each node, then its children when it is expanded
    for n in nodes:
        yield n
        if n.expanded and n.children:
            for c in walk_visible(n.children):
                yield c


def count_nodes(nodes):
    return sum(1 + count_nodes(n.children) for n in nodes)


class TreeView(Widget):
    # Rows come from walk_visible() and are cached until a node opens or closes.
    def __init__(self, roots, parent=None):
        Widget.__init__(self, parent)
        self.roots = roots
        self.rows = []
        self.current = None
        self.top = 0
        self.focusable = True
        self.row_h = line_h() + 4
        self.current_changed = Signal()
        self.activated = Signal()
        self.toggled = Signal()
        self.refresh()

    def refresh(self):
        self.rows = list(walk_visible(self.roots))
        self.top = max(0, min(self.top, len(self.rows) - self.rows_visible()))
        self.update()

    def size_hint(self):
        return [200, self.row_h * 8 + 2]

    def rows_visible(self):
        return max(1, (self.h - 2) // self.row_h)

    def row_of(self, node):
        for i, n in enumerate(self.rows):
            if n is node:
                return i
        return -1

    def set_current(self, node):
        if node is self.current or node is None:
            return
        self.current = node
        i = self.row_of(node)
        n = self.rows_visible()
        if i < self.top:
            self.top = i
        elif i >= self.top + n:
            self.top = i - n + 1
        self.update()
        self.current_changed.emit(node.path())

    def set_expanded(self, node, v):
        if not node.children or node.expanded == v:
            return
        node.expanded = v
        if not v and self.current is not None:
            # a closed branch cannot keep the current row: it goes to the node closed
            p = self.current.parent
            while p is not None:
                if p is node:
                    self.current = node
                    break
                p = p.parent
        self.refresh()
        self.toggled.emit(node.path(), v)

    def expand_all(self, nodes=None, v=True):
        for n in (self.roots if nodes is None else nodes):
            if n.children:
                n.expanded = v
                self.expand_all(n.children, v)
        if nodes is None:
            self.refresh()

    def paint(self, p):
        p.rect(self.x, self.y, self.w, self.h, FIELD)
        p.frame(self.x, self.y, self.w, self.h, 1, FOCUS if self.focused else PANEL_BORDER)
        y = self.y + 1
        for i, node in enumerate(self.rows[self.top:self.top + self.rows_visible()]):
            if node is self.current:
                p.rect(self.x + 1, y, self.w - 2, self.row_h, SEL)
            elif (self.top + i) % 2 == 1:
                p.rect(self.x + 1, y, self.w - 2, self.row_h, ROW_ALT)
            tx = self.x + 4 + node.depth() * INDENT
            if node.children:
                p.text(tx, y + 2, TEXT_DIM, "-" if node.expanded else "+")
            p.text_in(tx + 12, y, self.w - (tx - self.x) - 16, self.row_h, TEXT, node.text, 0)
            y += self.row_h

    def node_at(self, py):
        r = (py - self.y - 1) // self.row_h
        if r < 0 or r >= self.rows_visible() or self.top + r >= len(self.rows):
            return None
        return self.rows[self.top + r]

    def mouse_press(self, ev):
        if ev.button != 1:
            ev.ignore()
            return
        node = self.node_at(ev.y)
        if node is None:
            return
        tx = self.x + 4 + node.depth() * INDENT
        if node.children and tx <= ev.x < tx + 12:
            self.set_expanded(node, not node.expanded)
        elif ev.clicks == 2:
            self.set_expanded(node, not node.expanded)
            self.activated.emit(node.path())
        self.set_current(node)

    def wheel(self, ev):
        top = max(0, min(len(self.rows) - self.rows_visible(), self.top - ev.delta * 3))
        if top != self.top:
            self.top = top
            self.update()

    def key_press(self, ev):
        k = ev.key
        cur = self.current
        i = self.row_of(cur) if cur is not None else -1
        if k == KEY_DOWN:
            self.set_current(self.rows[min(len(self.rows) - 1, i + 1)])
        elif k == KEY_UP:
            self.set_current(self.rows[max(0, i - 1)])
        elif k == KEY_HOME and self.rows:
            self.set_current(self.rows[0])
        elif k == KEY_END and self.rows:
            self.set_current(self.rows[-1])
        elif k == KEY_RIGHT and cur is not None:
            if cur.children and not cur.expanded:
                self.set_expanded(cur, True)
            elif cur.children:
                self.set_current(cur.children[0])
        elif k == KEY_LEFT and cur is not None:
            if cur.expanded:
                self.set_expanded(cur, False)
            elif cur.parent is not None:
                self.set_current(cur.parent)
        elif k == KEY_ENTER and cur is not None:
            self.activated.emit(cur.path())
        else:
            ev.ignore()


class TableView(Widget):
    # Rows of cells under a header; clicking a header sorts by that column (again: reverse).
    # Numbers sort as numbers, text without case; ties keep their order (stable sort).
    def __init__(self, columns, rows, parent=None):
        Widget.__init__(self, parent)
        self.columns = columns          # [[title, width], ...]
        self.rows = rows
        self.order = list(range(len(rows)))
        self.sort_col = -1
        self.sort_desc = False
        self.current = -1               # index into order
        self.top = 0
        self.focusable = True
        self.row_h = line_h() + 4
        self.sorted_by = Signal()
        self.current_changed = Signal()

    def size_hint(self):
        return [sum(c[1] for c in self.columns) + 2, self.row_h * 8 + 2]

    def rows_visible(self):
        return max(1, (self.h - 2) // self.row_h - 1)

    def sort_key(self, col):
        def key(i):
            v = self.rows[i][col]
            if isinstance(v, str):
                return (1, v.lower(), 0)
            return (0, "", v)
        return key

    def sort_by(self, col, desc=False):
        cur = self.order[self.current] if self.current >= 0 else -1
        self.order.sort(key=self.sort_key(col), reverse=desc)
        self.sort_col = col
        self.sort_desc = desc
        self.current = self.order.index(cur) if cur >= 0 else -1
        self.update()
        self.sorted_by.emit(self.columns[col][0], desc)

    def cell_text(self, v):
        if isinstance(v, float):
            return "%.2f" % v
        return str(v)

    def column_at(self, px):
        x = self.x + 1
        for i, c in enumerate(self.columns):
            if x <= px < x + c[1]:
                return i
            x += c[1]
        return -1

    def paint(self, p):
        p.rect(self.x, self.y, self.w, self.h, FIELD)
        p.frame(self.x, self.y, self.w, self.h, 1, FOCUS if self.focused else PANEL_BORDER)
        x = self.x + 1
        for i, c in enumerate(self.columns):
            title = c[0]
            if i == self.sort_col:
                title += " v" if self.sort_desc else " ^"
            p.gradient(x, self.y + 1, c[1], self.row_h, BTN_TOP, BTN_BOTTOM)
            p.text_in(x + 4, self.y + 1, c[1] - 8, self.row_h, TEXT, title, 0)
            x += c[1]
        y = self.y + 1 + self.row_h
        for r in range(self.top, min(len(self.order), self.top + self.rows_visible())):
            if r == self.current:
                p.rect(self.x + 1, y, self.w - 2, self.row_h, SEL)
            elif r % 2 == 1:
                p.rect(self.x + 1, y, self.w - 2, self.row_h, ROW_ALT)
            x = self.x + 1
            row = self.rows[self.order[r]]
            for c, v in zip(self.columns, row):
                align = 2 if not isinstance(v, str) else 0
                p.text_in(x + 4, y, c[1] - 8, self.row_h, TEXT, self.cell_text(v), align)
                x += c[1]
            y += self.row_h

    def set_current(self, r):
        if not self.order:
            return
        r = max(0, min(len(self.order) - 1, r))
        if r == self.current:
            return
        self.current = r
        n = self.rows_visible()
        if r < self.top:
            self.top = r
        elif r >= self.top + n:
            self.top = r - n + 1
        self.update()
        self.current_changed.emit(self.order[r])

    def mouse_press(self, ev):
        if ev.button != 1:
            ev.ignore()
            return
        if ev.y < self.y + 1 + self.row_h:
            col = self.column_at(ev.x)
            if col >= 0:
                self.sort_by(col, not self.sort_desc if col == self.sort_col else False)
            return
        r = self.top + (ev.y - self.y - 1 - self.row_h) // self.row_h
        if r < len(self.order):
            self.set_current(r)

    def key_press(self, ev):
        k = ev.key
        n = self.rows_visible()
        if k == KEY_DOWN:
            self.set_current(self.current + 1)
        elif k == KEY_UP:
            self.set_current(self.current - 1)
        elif k == KEY_PAGE_DOWN:
            self.set_current(self.current + n)
        elif k == KEY_PAGE_UP:
            self.set_current(self.current - n)
        elif k == KEY_HOME:
            self.set_current(0)
        elif k == KEY_END:
            self.set_current(len(self.order) - 1)
        else:
            ev.ignore()

    def column_stats(self, col):
        nums = [r[col] for r in self.rows if not isinstance(r[col], str)]
        if not nums:
            return None
        return {"min": min(nums), "max": max(nums), "sum": sum(nums), "mean": sum(nums) / len(nums)}
