# TextEdit: multi-line plain text editor. Virtual like ListView: it paints only the visible
# lines, so a 100k-line text costs the same as a short one. No wrapping; long lines scroll
# sideways by whole chars to keep the cursor in view.

from draw import text_width, line_h, fit_chars
from core import Widget, Signal, KEY_ENTER, KEY_LEFT, KEY_RIGHT, KEY_UP, KEY_DOWN, KEY_TAB
from core import KEY_HOME, KEY_END, KEY_BACKSPACE, KEY_DELETE, KEY_PAGE_UP, KEY_PAGE_DOWN
from core import MOD_SHIFT, MOD_CTRL
from widgets import FIELD, FOCUS, PANEL_BORDER, TEXT, TEXT_DIM, SEL
from widgets import word_left, word_right, word_at, printable, UndoStack
from containers import ScrollBar, SB

PAD = 4


class TextEdit(Widget):
    def __init__(self, text="", parent=None):
        Widget.__init__(self, parent)
        self.lines = [""]
        self.row = 0             # cursor
        self.col = 0
        self.arow = 0            # anchor (== cursor: no selection)
        self.acol = 0
        self.goal_x = -1         # pixel column Up/Down try to keep
        self.top = 0             # first visible line
        self.left = 0            # first visible char of every line
        self.focusable = True
        self.read_only = False
        self.tab_inserts = False   # Tab types spaces instead of moving the focus
        self.dragging = False
        self.undo_stack = UndoStack()   # states share the line lists: insert never changes one
        self.line_h = line_h() + 2
        self.text_changed = Signal()
        self.vbar = ScrollBar(True, self)
        self.vbar.step = 3
        self.vbar.visible = False
        self.vbar.value_changed.connect(self.bar_moved)
        self.set_text(text)

    # --- content --------------------------------------------------------------

    def size_hint(self):
        return [240, self.line_h * 8 + 2 * PAD]

    def text(self):
        return "\n".join(self.lines)

    def set_text(self, text):
        self.lines = printable(text, True).split("\n")
        self.row = 0
        self.col = 0
        self.arow = 0
        self.acol = 0
        self.top = 0
        self.left = 0
        self.goal_x = -1
        self.undo_stack.clear()
        self.sync_bar()
        self.update()
        self.text_changed.emit()

    def line_count(self):
        return len(self.lines)

    # --- geometry and scrolling --------------------------------------------------

    def rows_visible(self):
        return max(1, (self.h - 2 * PAD) // self.line_h)

    def text_w(self):
        return self.w - 2 * PAD - (SB if self.vbar.visible else 0)

    def max_top(self):
        return max(0, len(self.lines) - self.rows_visible())

    def relayout(self):
        self.vbar.set_geometry(self.x + self.w - 1 - SB, self.y + 1, SB, max(0, self.h - 2))

    def resized(self):
        self.sync_bar()
        self.scroll_to_cursor()

    def sync_bar(self):
        need = len(self.lines) > self.rows_visible()
        if need != self.vbar.visible:
            self.vbar.set_visible(need)
        self.vbar.set_range(len(self.lines), self.rows_visible())
        self.vbar.set_value(self.top)

    def bar_moved(self, v):
        if v != self.top:
            self.top = v
            self.update()

    def scroll_to(self, top):
        top = max(0, min(self.max_top(), top))
        if top != self.top:
            self.top = top
            self.update()
        self.vbar.set_value(self.top)

    def scroll_to_cursor(self):
        n = self.rows_visible()
        top = self.top
        if self.row < top:
            top = self.row
        elif self.row >= top + n:
            top = self.row - n + 1
        line = self.lines[self.row]
        room = self.text_w() - 2
        if self.col < self.left:
            self.left = max(0, self.col - 4)
        while self.left < self.col and text_width(line[self.left:self.col]) > room:
            self.left += 1
        self.scroll_to(top)

    # --- selection ---------------------------------------------------------------

    def has_selection(self):
        return self.row != self.arow or self.col != self.acol

    def selection(self):
        # [row0, col0, row1, col1], start before end
        if self.arow < self.row or (self.arow == self.row and self.acol < self.col):
            return [self.arow, self.acol, self.row, self.col]
        return [self.row, self.col, self.arow, self.acol]

    def selected_text(self):
        r = self.selection()
        if r[0] == r[2]:
            return self.lines[r[0]][r[1]:r[3]]
        out = [self.lines[r[0]][r[1]:]]
        for i in range(r[0] + 1, r[2]):
            out.append(self.lines[i])
        out.append(self.lines[r[2]][:r[3]])
        return "\n".join(out)

    def move(self, row, col, extend, keep_goal=False):
        row = max(0, min(len(self.lines) - 1, row))
        col = max(0, min(len(self.lines[row]), col))
        self.row = row
        self.col = col
        if not extend:
            self.arow = row
            self.acol = col
        self.undo_stack.group = ""
        if not keep_goal:
            self.goal_x = -1
        self.scroll_to_cursor()
        self.update()

    def select_all(self):
        self.arow = 0
        self.acol = 0
        last = len(self.lines) - 1
        self.move(last, len(self.lines[last]), True)

    # --- editing -----------------------------------------------------------------

    def state(self):
        return [self.lines, self.row, self.col, self.arow, self.acol]

    def restore(self, st):
        if st is None or self.read_only:
            return
        self.lines = st[0]
        self.row = st[1]
        self.col = st[2]
        self.arow = st[3]
        self.acol = st[4]
        self.goal_x = -1
        self.sync_bar()
        self.scroll_to_cursor()
        self.update()
        self.text_changed.emit()

    def undo(self):
        if not self.read_only:
            self.restore(self.undo_stack.undo(self.state()))

    def redo(self):
        if not self.read_only:
            self.restore(self.undo_stack.redo(self.state()))

    def insert(self, s, group="", before=None):
        # replaces the selection with s (which may hold newlines). group: "type", "back",
        # "del" join a run of edits into one undo step
        if self.read_only:
            return
        if s == "" and not self.has_selection():
            return
        self.undo_stack.push(self.state() if before is None else before, group)
        r = self.selection()
        head = self.lines[r[0]][:r[1]]
        tail = self.lines[r[2]][r[3]:]
        parts = s.split("\n")
        new = []
        if len(parts) == 1:
            new.append(head + parts[0] + tail)
            row = r[0]
            col = len(head) + len(parts[0])
        else:
            new.append(head + parts[0])
            for i in range(1, len(parts) - 1):
                new.append(parts[i])
            new.append(parts[-1] + tail)
            row = r[0] + len(parts) - 1
            col = len(parts[-1])
        self.lines = self.lines[:r[0]] + new + self.lines[r[2] + 1:]
        self.sync_bar()
        self.move(row, col, False)
        self.undo_stack.group = group
        self.text_changed.emit()

    def delete_back(self, ctrl):
        if self.has_selection():
            self.insert("")
            return
        before = self.state()
        if self.col > 0:
            c = word_left(self.lines[self.row], self.col) if ctrl else self.col - 1
            self.arow = self.row
            self.acol = c
        elif self.row > 0:
            self.arow = self.row - 1
            self.acol = len(self.lines[self.row - 1])
        else:
            return
        self.insert("", "" if ctrl else "back", before)

    def delete_forward(self, ctrl):
        if self.has_selection():
            self.insert("")
            return
        before = self.state()
        line = self.lines[self.row]
        if self.col < len(line):
            self.arow = self.row
            self.acol = word_right(line, self.col) if ctrl else self.col + 1
        elif self.row < len(self.lines) - 1:
            self.arow = self.row + 1
            self.acol = 0
        else:
            return
        self.insert("", "" if ctrl else "del", before)

    def copy(self):
        if self.has_selection():
            self.app.set_clipboard_text(self.selected_text())

    def cut(self):
        if self.has_selection():
            self.copy()
            self.insert("")

    def paste(self):
        self.insert(printable(self.app.clipboard_text(), True))

    # --- painting ----------------------------------------------------------------

    def col_x(self, row, col):
        # window x of a char boundary on a visible line
        line = self.lines[row]
        if col <= self.left:
            return self.x + PAD
        return self.x + PAD + text_width(line[self.left:col])

    def paint(self, p):
        p.rect(self.x, self.y, self.w, self.h, FIELD)
        p.frame(self.x, self.y, self.w, self.h, 1, FOCUS if self.focused else PANEL_BORDER)
        n = self.rows_visible()
        end = min(len(self.lines), self.top + n)
        room = self.text_w()
        sel = self.selection() if self.focused and self.has_selection() else None
        y = self.y + PAD
        for i in range(self.top, end):
            line = self.lines[i]
            k = fit_chars(line, self.left, room) if self.left < len(line) else 0
            if sel is not None and i >= sel[0] and i <= sel[2]:
                a = sel[1] if i == sel[0] else 0
                b = sel[3] if i == sel[2] else len(line)
                a = max(a, self.left)
                b = min(b, self.left + k)
                x0 = self.col_x(i, a)
                x1 = self.col_x(i, b) if b > a else x0
                if i < sel[2] and b >= len(line):
                    x1 += 6      # the selected line break
                if x1 > x0:
                    p.rect(x0, y, min(x1, self.x + PAD + room) - x0, self.line_h, SEL)
            if k > 0:
                p.text(self.x + PAD, y + 1, TEXT, line[self.left:self.left + k])
            y += self.line_h
        if self.focused and self.row >= self.top and self.row < end:
            cx = self.col_x(self.row, self.col)
            p.rect(cx, self.y + PAD + (self.row - self.top) * self.line_h, 1, self.line_h, TEXT)

    # --- mouse -------------------------------------------------------------------

    def pos_at(self, px, py):
        # [row, col] nearest to window point px, py
        r = self.top + (py - self.y - PAD) // self.line_h
        r = max(0, min(len(self.lines) - 1, r))
        return [r, self.col_at(r, px)]

    def col_at(self, r, px):
        line = self.lines[r]
        rel = px - self.x - PAD
        pos = self.left
        if rel < 0:
            return max(0, pos - 1)
        while pos < len(line):
            a = text_width(line[self.left:pos])
            b = text_width(line[self.left:pos + 1])
            if rel < (a + b) // 2:
                break
            pos += 1
        return pos

    def mouse_press(self, ev):
        if ev.button != 1:
            ev.ignore()
            return
        rc = self.pos_at(ev.x, ev.y)
        if ev.clicks == 2:
            w = word_at(self.lines[rc[0]], rc[1])
            self.arow = rc[0]
            self.acol = w[0]
            self.move(rc[0], w[1], True)
        elif ev.clicks >= 3:
            self.arow = rc[0]
            self.acol = 0
            if rc[0] + 1 < len(self.lines):
                self.move(rc[0] + 1, 0, True)
            else:
                self.move(rc[0], len(self.lines[rc[0]]), True)
        else:
            self.move(rc[0], rc[1], (ev.mods & MOD_SHIFT) != 0)
            self.dragging = True

    def mouse_move(self, ev):
        if self.dragging:
            rc = self.pos_at(ev.x, ev.y)
            self.move(rc[0], rc[1], True)

    def mouse_release(self, ev):
        self.dragging = False

    def focus_out(self):
        self.dragging = False

    def wheel(self, ev):
        self.scroll_to(self.top - ev.delta * 3)

    # --- keys --------------------------------------------------------------------

    def vertical(self, d, extend):
        # Up/Down/PgUp/PgDn keep the pixel column the cursor started from
        if self.goal_x < 0:
            self.goal_x = text_width(self.lines[self.row][:self.col])
        r = max(0, min(len(self.lines) - 1, self.row + d))
        line = self.lines[r]
        c = 0
        prev = 0
        while c < len(line):
            nxt = text_width(line[:c + 1])
            if (prev + nxt) // 2 > self.goal_x:
                break
            prev = nxt
            c += 1
        self.move(r, c, extend, True)

    def key_press(self, ev):
        k = ev.key
        shift = (ev.mods & MOD_SHIFT) != 0
        ctrl = (ev.mods & MOD_CTRL) != 0
        line = self.lines[self.row]
        if ctrl and k >= 97 and k <= 122:
            if k == 97:
                self.select_all()
            elif k == 99:
                self.copy()
            elif k == 120:
                self.cut()
            elif k == 118:
                self.paste()
            elif k == 122 and shift or k == 121:
                self.redo()
            elif k == 122:
                self.undo()
            else:
                ev.ignore()
            return
        if k == KEY_LEFT:
            if ctrl:
                if self.col == 0 and self.row > 0:
                    self.move(self.row - 1, len(self.lines[self.row - 1]), shift)
                else:
                    self.move(self.row, word_left(line, self.col), shift)
            elif self.has_selection() and not shift:
                r = self.selection()
                self.move(r[0], r[1], False)
            elif self.col == 0 and self.row > 0:
                self.move(self.row - 1, len(self.lines[self.row - 1]), shift)
            else:
                self.move(self.row, self.col - 1, shift)
        elif k == KEY_RIGHT:
            if ctrl:
                if self.col == len(line) and self.row + 1 < len(self.lines):
                    self.move(self.row + 1, 0, shift)
                else:
                    self.move(self.row, word_right(line, self.col), shift)
            elif self.has_selection() and not shift:
                r = self.selection()
                self.move(r[2], r[3], False)
            elif self.col == len(line) and self.row + 1 < len(self.lines):
                self.move(self.row + 1, 0, shift)
            else:
                self.move(self.row, self.col + 1, shift)
        elif k == KEY_UP:
            self.vertical(-1, shift)
        elif k == KEY_DOWN:
            self.vertical(1, shift)
        elif k == KEY_PAGE_UP:
            self.vertical(-self.rows_visible(), shift)
        elif k == KEY_PAGE_DOWN:
            self.vertical(self.rows_visible(), shift)
        elif k == KEY_HOME:
            if ctrl:
                self.move(0, 0, shift)
            else:
                self.move(self.row, 0, shift)
        elif k == KEY_END:
            if ctrl:
                last = len(self.lines) - 1
                self.move(last, len(self.lines[last]), shift)
            else:
                self.move(self.row, len(line), shift)
        elif k == KEY_BACKSPACE:
            self.delete_back(ctrl)
        elif k == KEY_DELETE:
            self.delete_forward(ctrl)
        elif k == KEY_ENTER:
            self.insert("\n")
        elif k == KEY_TAB and self.tab_inserts and not self.read_only:
            self.insert("    ")
        elif len(ev.text) > 0 and k >= 32 and k < 127:
            c = self.col
            if self.has_selection() or (c > 0 and line[c - 1] == " " and ev.text != " "):
                self.undo_stack.group = ""    # a word and its spaces are one undo step
            self.insert(ev.text, "type")
        else:
            ev.ignore()
