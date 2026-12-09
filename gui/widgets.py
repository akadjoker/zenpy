# Standard widgets: Panel, Label, Button, CheckBox, Slider, ProgressBar, LineEdit, ListView.

from draw import text_width, line_h, char_w, elide, fit_chars
from core import Widget, Signal, KEY_ENTER, KEY_SPACE, KEY_LEFT, KEY_RIGHT, KEY_UP, KEY_DOWN
from core import KEY_HOME, KEY_END, KEY_BACKSPACE, KEY_DELETE, KEY_PAGE_UP, KEY_PAGE_DOWN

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


class LineEdit(Widget):
    def __init__(self, text="", parent=None):
        Widget.__init__(self, parent)
        self.text = text
        self.cursor = len(text)
        self.scroll = 0          # first visible char
        self.max_len = 256
        self.placeholder = ""
        self.focusable = True
        self.text_changed = Signal()
        self.return_pressed = Signal()

    def size_hint(self):
        return [160, line_h() + 10]

    def set_text(self, text):
        self.text = text[:self.max_len]
        self.cursor = len(self.text)
        self.scroll = 0
        self.fix_scroll()
        self.update()
        self.text_changed.emit(self.text)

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
        else:
            n = fit_chars(self.text, self.scroll, self.w - 8)
            p.text(self.x + 4, ty, TEXT, self.text[self.scroll:self.scroll + n])
        if self.focused:
            cx = self.x + 4 + text_width(self.text[self.scroll:self.cursor])
            p.rect(cx, ty, 1, line_h(), TEXT)

    def mouse_press(self, ev):
        if ev.button != 1:
            ev.ignore()
            return
        # nearest char boundary to the click
        rel = ev.x - self.x - 4
        pos = self.scroll
        while pos < len(self.text):
            a = text_width(self.text[self.scroll:pos])
            b = text_width(self.text[self.scroll:pos + 1])
            if rel < (a + b) // 2:
                break
            pos += 1
        self.cursor = pos
        self.update()

    def edit(self, text, cursor):
        self.text = text
        self.cursor = cursor
        self.fix_scroll()
        self.update()
        self.text_changed.emit(text)

    def key_press(self, ev):
        k = ev.key
        t = self.text
        c = self.cursor
        if k == KEY_LEFT:
            self.cursor = max(0, c - 1)
        elif k == KEY_RIGHT:
            self.cursor = min(len(t), c + 1)
        elif k == KEY_HOME:
            self.cursor = 0
        elif k == KEY_END:
            self.cursor = len(t)
        elif k == KEY_BACKSPACE:
            if c > 0:
                self.edit(t[:c - 1] + t[c:], c - 1)
            return
        elif k == KEY_DELETE:
            if c < len(t):
                self.edit(t[:c] + t[c + 1:], c)
            return
        elif k == KEY_ENTER:
            self.return_pressed.emit()
            return
        elif len(ev.text) > 0 and ev.key >= 32 and ev.key < 127:
            if len(t) + len(ev.text) <= self.max_len:
                self.edit(t[:c] + ev.text + t[c:], c + len(ev.text))
            return
        else:
            ev.ignore()
            return
        self.fix_scroll()
        self.update()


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
