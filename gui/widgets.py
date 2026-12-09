# Standard widgets: Panel, Label, Button, CheckBox, Slider, ProgressBar, LineEdit, ListView.

from draw import text_width, line_h, char_w, elide, fit_chars
from core import Widget, Signal, KEY_ENTER, KEY_SPACE, KEY_LEFT, KEY_RIGHT, KEY_UP, KEY_DOWN
from core import KEY_HOME, KEY_END, KEY_BACKSPACE, KEY_DELETE, KEY_PAGE_UP, KEY_PAGE_DOWN, MOD_SHIFT, MOD_CTRL

# Theme (0xAARRGGBB)
BG = 0xFF2B2D31
PANEL = 0xFF313338
PANEL_BORDER = 0xFF1E1F22
TEXT = 0xFFDBDEE1
TEXT_DIM = 0xFF80848E
ACCENT = 0xFF5865F2
ACCENT_HI = 0xFF7983F5
BTN_TOP = 0xFF4E5058
BTN_BOTTOM = 0xFF41434A
BTN_HOVER_TOP = 0xFF5D6069
BTN_DOWN = 0xFF383A40
FIELD = 0xFF1E1F22
FOCUS = 0xFF00A8FC
SEL = 0xFF404EED
ROW_ALT = 0xFF2E3035


class Panel(Widget):
    def __init__(self, parent=None, color=PANEL, border=PANEL_BORDER):
        Widget.__init__(self, parent)
        self.color = color
        self.border = border
        self.clips = True

    def paint(self, p):
        p.rect(self.x, self.y, self.w, self.h, self.color)
        if self.border != 0:
            p.frame(self.x, self.y, self.w, self.h, 1, self.border)


class Label(Widget):
    def __init__(self, text, parent=None, align=0, color=TEXT):
        Widget.__init__(self, parent)
        self.text = text
        self.align = align
        self.color = color

    def set_text(self, text):
        if text != self.text:
            grew = text_width(text) > self.w
            self.text = text
            self.update()
            if grew:
                self.invalidate_layout()

    def size_hint(self):
        return [text_width(self.text), line_h() + 4]

    def paint(self, p):
        c = self.color if self.enabled else TEXT_DIM
        p.text_in(self.x, self.y, self.w, self.h, c, self.text, self.align)


class Button(Widget):
    def __init__(self, text, parent=None):
        Widget.__init__(self, parent)
        self.text = text
        self.focusable = True
        self.down = False
        self.clicked = Signal()

    def size_hint(self):
        return [text_width(self.text) + 24, line_h() + 12]

    def paint(self, p):
        x = self.x
        y = self.y
        w = self.w
        h = self.h
        if not self.enabled:
            p.rect(x, y, w, h, BTN_DOWN)
        elif self.down:
            p.rect(x, y, w, h, BTN_DOWN)
        elif self.hovered:
            p.gradient(x, y, w, h, BTN_HOVER_TOP, BTN_TOP)
        else:
            p.gradient(x, y, w, h, BTN_TOP, BTN_BOTTOM)
        p.frame(x, y, w, h, 1, FOCUS if self.focused else PANEL_BORDER)
        off = 1 if self.down else 0
        p.text_in(x + 4 + off, y + off, w - 8, h, TEXT if self.enabled else TEXT_DIM, self.text, 1)

    def mouse_press(self, ev):
        if ev.button != 1:
            ev.ignore()
            return
        self.down = True
        self.update()

    def mouse_move(self, ev):
        if self.down != self.contains(ev.x, ev.y) and self.app.grab is self:
            self.down = not self.down
            self.update()

    def mouse_release(self, ev):
        was = self.down
        self.down = False
        self.update()
        if was and self.contains(ev.x, ev.y):
            self.clicked.emit()

    def key_press(self, ev):
        if ev.key == KEY_SPACE or ev.key == KEY_ENTER:
            self.clicked.emit()
        else:
            ev.ignore()


class CheckBox(Widget):
    def __init__(self, text, parent=None, checked=False):
        Widget.__init__(self, parent)
        self.text = text
        self.checked = checked
        self.focusable = True
        self.toggled = Signal()

    def size_hint(self):
        return [line_h() + 6 + text_width(self.text), line_h() + 4]

    def set_checked(self, v):
        if v != self.checked:
            self.checked = v
            self.update()
            self.toggled.emit(v)

    def paint(self, p):
        s = line_h() - 2
        bx = self.x
        by = self.y + (self.h - s) // 2
        p.rect(bx, by, s, s, FIELD)
        p.frame(bx, by, s, s, 1, FOCUS if self.focused else (ACCENT_HI if self.hovered else TEXT_DIM))
        if self.checked:
            p.rect(bx + 3, by + 3, s - 6, s - 6, ACCENT)
        p.text_in(self.x + s + 6, self.y, self.w - s - 6, self.h, TEXT if self.enabled else TEXT_DIM, self.text, 0)

    def mouse_press(self, ev):
        if ev.button != 1:
            ev.ignore()

    def mouse_release(self, ev):
        if self.contains(ev.x, ev.y):
            self.set_checked(not self.checked)

    def key_press(self, ev):
        if ev.key == KEY_SPACE:
            self.set_checked(not self.checked)
        else:
            ev.ignore()


class Slider(Widget):
    def __init__(self, lo, hi, value, parent=None):
        Widget.__init__(self, parent)
        self.lo = lo
        self.hi = hi
        self.value = value
        self.step = 1
        self.focusable = True
        self.dragging = False
        self.value_changed = Signal()

    def size_hint(self):
        return [120, line_h() + 4]

    def set_value(self, v):
        v = max(self.lo, min(self.hi, v))
        if v != self.value:
            self.value = v
            self.update()
            self.value_changed.emit(v)

    def knob_x(self):
        span = self.hi - self.lo
        track = self.w - 10
        if span <= 0:
            return self.x
        return self.x + (self.value - self.lo) * track // span

    def value_at(self, px):
        track = self.w - 10
        if track <= 0:
            return self.lo
        rel = max(0, min(track, px - self.x - 5))
        return self.lo + (rel * (self.hi - self.lo) + track // 2) // track

    def paint(self, p):
        cy = self.y + self.h // 2
        kx = self.knob_x()
        p.rect(self.x + 5, cy - 2, self.w - 10, 4, FIELD)
        p.rect(self.x + 5, cy - 2, kx - self.x, 4, ACCENT)
        color = FOCUS if self.focused else (ACCENT_HI if self.hovered or self.dragging else TEXT)
        p.rect(kx, cy - 7, 10, 14, color)

    def mouse_press(self, ev):
        if ev.button != 1:
            ev.ignore()
            return
        self.dragging = True
        self.set_value(self.value_at(ev.x))
        self.update()

    def mouse_move(self, ev):
        if self.dragging:
            self.set_value(self.value_at(ev.x))

    def mouse_release(self, ev):
        self.dragging = False
        self.update()

    def wheel(self, ev):
        self.set_value(self.value + ev.delta * self.step)

    def key_press(self, ev):
        k = ev.key
        if k == KEY_LEFT or k == KEY_DOWN:
            self.set_value(self.value - self.step)
        elif k == KEY_RIGHT or k == KEY_UP:
            self.set_value(self.value + self.step)
        elif k == KEY_HOME:
            self.set_value(self.lo)
        elif k == KEY_END:
            self.set_value(self.hi)
        else:
            ev.ignore()


class ProgressBar(Widget):
    def __init__(self, lo, hi, value, parent=None):
        Widget.__init__(self, parent)
        self.lo = lo
        self.hi = hi
        self.value = value

    def size_hint(self):
        return [120, line_h() + 6]

    def set_value(self, v):
        v = max(self.lo, min(self.hi, v))
        if v != self.value:
            self.value = v
            self.update()

    def paint(self, p):
        p.rect(self.x, self.y, self.w, self.h, FIELD)
        span = self.hi - self.lo
        fill = 0 if span <= 0 else (self.w - 2) * (self.value - self.lo) // span
        p.gradient(self.x + 1, self.y + 1, fill, self.h - 2, ACCENT_HI, ACCENT)
        pct = 0 if span <= 0 else (self.value - self.lo) * 100 // span
        p.text_in(self.x, self.y, self.w, self.h, TEXT, str(pct) + "%", 1)


def is_word_char(ch):
    return (ch >= "a" and ch <= "z") or (ch >= "A" and ch <= "Z") or (ch >= "0" and ch <= "9") or ch == "_"


def word_left(t, c):
    # start of the word before c (skipping spaces first)
    while c > 0 and not is_word_char(t[c - 1]):
        c -= 1
    while c > 0 and is_word_char(t[c - 1]):
        c -= 1
    return c


def word_right(t, c):
    n = len(t)
    while c < n and not is_word_char(t[c]):
        c += 1
    while c < n and is_word_char(t[c]):
        c += 1
    return c


def word_at(t, c):
    # [start, end] of the word (or run of other chars) at c
    n = len(t)
    if n == 0:
        return [0, 0]
    if c >= n:
        c = n - 1
    w = is_word_char(t[c])
    a = c
    while a > 0 and is_word_char(t[a - 1]) == w:
        a -= 1
    b = c
    while b < n and is_word_char(t[b]) == w:
        b += 1
    return [a, b]


def printable(s, newlines):
    # pasted text: printable ASCII only; newlines kept or turned into spaces
    out = []
    for ch in s:
        if ch == "\n":
            out.append("\n" if newlines else " ")
        elif ch == "\t":
            out.append("    ")
        elif ch >= " " and ch <= "~":
            out.append(ch)
    return "".join(out)


class UndoStack:
    # Undo/redo for the text widgets. A state is whatever the widget gives (taken before each
    # edit); edits of the same group in a row (typing, Backspace, Delete) are one undo step.
    def __init__(self):
        self.done = []
        self.undone = []
        self.group = ""          # group of the last edit; "" once the cursor moved
        self.limit = 200

    def push(self, state, group):
        self.undone = []
        if group != "" and group == self.group:
            return               # same run of typing: the state before the run stays
        self.done.append(state)
        if len(self.done) > self.limit:
            self.done.pop(0)

    def undo(self, current):
        self.group = ""
        if len(self.done) == 0:
            return None
        self.undone.append(current)
        return self.done.pop()

    def redo(self, current):
        self.group = ""
        if len(self.undone) == 0:
            return None
        self.done.append(current)
        return self.undone.pop()

    def clear(self):
        self.done = []
        self.undone = []
        self.group = ""


class LineEdit(Widget):
    def __init__(self, text="", parent=None):
        Widget.__init__(self, parent)
        self.text = text
        self.cursor = len(text)
        self.anchor = self.cursor  # the other end of the selection (== cursor: none)
        self.scroll = 0          # first visible char
        self.max_len = 256
        self.placeholder = ""
        self.focusable = True
        self.dragging = False
        self.undo_stack = UndoStack()
        self.text_changed = Signal()
        self.return_pressed = Signal()

    def size_hint(self):
        return [160, line_h() + 10]

    def set_text(self, text):
        self.text = text[:self.max_len]
        self.cursor = len(self.text)
        self.anchor = self.cursor
        self.scroll = 0
        self.undo_stack.clear()
        self.fix_scroll()
        self.update()
        self.text_changed.emit(self.text)

    def has_selection(self):
        return self.anchor != self.cursor

    def selection(self):
        return [min(self.anchor, self.cursor), max(self.anchor, self.cursor)]

    def selected_text(self):
        r = self.selection()
        return self.text[r[0]:r[1]]

    def select(self, a, b):
        # anchor at a, cursor at b
        n = len(self.text)
        self.anchor = max(0, min(n, a))
        self.cursor = max(0, min(n, b))
        self.undo_stack.group = ""
        self.fix_scroll()
        self.update()

    def select_all(self):
        self.select(0, len(self.text))

    def move(self, c, extend):
        self.cursor = max(0, min(len(self.text), c))
        if not extend:
            self.anchor = self.cursor
        self.undo_stack.group = ""
        self.fix_scroll()
        self.update()

    def fix_scroll(self):
        # keep the cursor inside the field: scroll is the first char shown
        room = self.w - 10
        if self.cursor < self.scroll:
            self.scroll = self.cursor
        while self.scroll < self.cursor and text_width(self.text[self.scroll:self.cursor]) > room:
            self.scroll += 1

    def resized(self):
        self.scroll = 0
        self.fix_scroll()

    def paint(self, p):
        p.rect(self.x, self.y, self.w, self.h, FIELD)
        p.frame(self.x, self.y, self.w, self.h, 1, FOCUS if self.focused else PANEL_BORDER)
        ty = self.y + (self.h - line_h()) // 2
        if len(self.text) == 0 and not self.focused:
            p.text(self.x + 4, ty, TEXT_DIM, elide(self.placeholder, self.w - 8))
            return
        s = self.scroll
        n = fit_chars(self.text, s, self.w - 8)
        if self.focused and self.has_selection():
            r = self.selection()
            a = max(r[0], s)
            b = min(r[1], s + n)
            if a < b:
                sx = self.x + 4 + text_width(self.text[s:a])
                p.rect(sx, ty, text_width(self.text[a:b]), line_h(), SEL)
        p.text(self.x + 4, ty, TEXT, self.text[s:s + n])
        if self.focused:
            cx = self.x + 4 + text_width(self.text[s:self.cursor])
            p.rect(cx, ty, 1, line_h(), TEXT)

    def pos_at(self, px):
        # nearest char boundary to window x px (left of the field: before the first shown char)
        rel = px - self.x - 4
        pos = self.scroll
        if rel < 0:
            return max(0, pos - 1)
        while pos < len(self.text):
            a = text_width(self.text[self.scroll:pos])
            b = text_width(self.text[self.scroll:pos + 1])
            if rel < (a + b) // 2:
                break
            pos += 1
        return pos

    def mouse_press(self, ev):
        if ev.button != 1:
            ev.ignore()
            return
        pos = self.pos_at(ev.x)
        if ev.clicks == 2:
            r = word_at(self.text, pos)
            self.select(r[0], r[1])
        elif ev.clicks >= 3:
            self.select_all()
        else:
            self.move(pos, (ev.mods & MOD_SHIFT) != 0)
            self.dragging = True

    def mouse_move(self, ev):
        if self.dragging:
            self.move(self.pos_at(ev.x), True)

    def mouse_release(self, ev):
        self.dragging = False

    def focus_out(self):
        self.dragging = False

    def edit(self, text, cursor, group=""):
        # group: "type", "back", "del" join a run of edits into one undo step
        if self.has_selection():
            self.undo_stack.group = ""   # replacing a selection starts a new step
        self.undo_stack.push([self.text, self.cursor, self.anchor], group)
        self.text = text
        self.cursor = cursor
        self.anchor = cursor
        self.undo_stack.group = group
        self.fix_scroll()
        self.update()
        self.text_changed.emit(text)

    def restore(self, st):
        if st is None:
            return
        self.text = st[0]
        self.cursor = st[1]
        self.anchor = st[2]
        self.fix_scroll()
        self.update()
        self.text_changed.emit(self.text)

    def undo(self):
        self.restore(self.undo_stack.undo([self.text, self.cursor, self.anchor]))

    def redo(self):
        self.restore(self.undo_stack.redo([self.text, self.cursor, self.anchor]))

    def insert(self, s, group=""):
        # replaces the selection with s (cut to max_len)
        r = self.selection()
        t = self.text
        room = self.max_len - (len(t) - (r[1] - r[0]))
        s = s[:max(0, room)]
        if len(s) == 0 and r[0] == r[1]:
            return
        self.edit(t[:r[0]] + s + t[r[1]:], r[0] + len(s), group)

    def copy(self):
        if self.has_selection():
            self.app.set_clipboard_text(self.selected_text())

    def cut(self):
        if self.has_selection():
            self.copy()
            self.insert("")

    def paste(self):
        self.insert(printable(self.app.clipboard_text(), False))

    def key_press(self, ev):
        k = ev.key
        t = self.text
        c = self.cursor
        shift = (ev.mods & MOD_SHIFT) != 0
        ctrl = (ev.mods & MOD_CTRL) != 0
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
                ev.ignore()     # other Ctrl+letters are application shortcuts
            return
        if k == KEY_LEFT:
            if ctrl:
                self.move(word_left(t, c), shift)
            elif self.has_selection() and not shift:
                self.move(self.selection()[0], False)
            else:
                self.move(c - 1, shift)
        elif k == KEY_RIGHT:
            if ctrl:
                self.move(word_right(t, c), shift)
            elif self.has_selection() and not shift:
                self.move(self.selection()[1], False)
            else:
                self.move(c + 1, shift)
        elif k == KEY_HOME:
            self.move(0, shift)
        elif k == KEY_END:
            self.move(len(t), shift)
        elif k == KEY_BACKSPACE:
            if self.has_selection():
                self.insert("")
            elif c > 0:
                a = word_left(t, c) if ctrl else c - 1
                self.edit(t[:a] + t[c:], a, "" if ctrl else "back")
        elif k == KEY_DELETE:
            if self.has_selection():
                self.insert("")
            elif c < len(t):
                b = word_right(t, c) if ctrl else c + 1
                self.edit(t[:c] + t[b:], c, "" if ctrl else "del")
        elif k == KEY_ENTER:
            self.return_pressed.emit()
        elif len(ev.text) > 0 and ev.key >= 32 and ev.key < 127:
            if c > 0 and t[c - 1] == " " and ev.text != " ":
                self.undo_stack.group = ""    # a word and its spaces are one undo step
            self.insert(ev.text, "type")
        else:
            ev.ignore()


class ListView(Widget):
    # Virtual list: paints only the visible rows, so 100k items cost the same as 20.
    def __init__(self, items, parent=None):
        Widget.__init__(self, parent)
        self.items = items
        self.current = -1
        self.top = 0              # first visible row
        self.focusable = True
        self.row_h = line_h() + 4
        self.single_click = False   # a click activates (combo box lists)
        self.track_hover = False    # the current row follows the mouse
        self.current_changed = Signal()
        self.activated = Signal()

    def size_hint(self):
        return [160, self.row_h * 6 + 2]

    def set_items(self, items):
        self.items = items
        self.current = -1
        self.top = 0
        self.update()

    def rows_visible(self):
        return max(1, (self.h - 2) // self.row_h)

    def max_top(self):
        return max(0, len(self.items) - self.rows_visible())

    def scroll_to(self, top):
        top = max(0, min(self.max_top(), top))
        if top != self.top:
            self.top = top
            self.update()

    def set_current(self, i):
        if len(self.items) == 0:
            return
        i = max(0, min(len(self.items) - 1, i))
        if i != self.current:
            self.current = i
            n = self.rows_visible()
            if i < self.top:
                self.scroll_to(i)
            elif i >= self.top + n:
                self.scroll_to(i - n + 1)
            self.update()
            self.current_changed.emit(i)

    def paint(self, p):
        p.rect(self.x, self.y, self.w, self.h, FIELD)
        p.frame(self.x, self.y, self.w, self.h, 1, FOCUS if self.focused else PANEL_BORDER)
        n = self.rows_visible()
        sb = 8 if len(self.items) > n else 0
        rw = self.w - 2 - sb
        end = min(len(self.items), self.top + n)
        y = self.y + 1
        for i in range(self.top, end):
            if i == self.current:
                p.rect(self.x + 1, y, rw, self.row_h, SEL)
            elif i % 2 == 1:
                p.rect(self.x + 1, y, rw, self.row_h, ROW_ALT)
            p.text_in(self.x + 5, y, rw - 8, self.row_h, TEXT, self.items[i], 0)
            y += self.row_h
        if sb > 0:
            track = self.h - 2
            total = len(self.items)
            th = max(12, track * n // total)
            ty = self.y + 1 + (track - th) * self.top // max(1, self.max_top())
            p.rect(self.x + self.w - 1 - sb, self.y + 1, sb, track, PANEL)
            p.rect(self.x + self.w - 1 - sb + 1, ty, sb - 2, th, TEXT_DIM)

    def row_at(self, py):
        r = (py - self.y - 1) // self.row_h
        if r < 0 or r >= self.rows_visible():
            return -1
        i = self.top + r
        return i if i < len(self.items) else -1

    def mouse_press(self, ev):
        if ev.button != 1:
            ev.ignore()
            return
        i = self.row_at(ev.y)
        if i >= 0:
            if self.single_click:
                self.set_current(i)
                self.activated.emit(i)
                return
            if i == self.current:
                self.activated.emit(i)
            self.set_current(i)

    def mouse_move(self, ev):
        if self.track_hover and self.contains(ev.x, ev.y):
            i = self.row_at(ev.y)
            if i >= 0:
                self.set_current(i)

    def wheel(self, ev):
        self.scroll_to(self.top - ev.delta * 3)

    def key_press(self, ev):
        k = ev.key
        n = self.rows_visible()
        if k == KEY_UP:
            self.set_current(self.current - 1)
        elif k == KEY_DOWN:
            self.set_current(self.current + 1)
        elif k == KEY_PAGE_UP:
            self.set_current(self.current - n)
        elif k == KEY_PAGE_DOWN:
            self.set_current(self.current + n)
        elif k == KEY_HOME:
            self.set_current(0)
        elif k == KEY_END:
            self.set_current(len(self.items) - 1)
        elif k == KEY_ENTER:
            if self.current >= 0:
                self.activated.emit(self.current)
        else:
            ev.ignore()
