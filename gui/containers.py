# Containers: ScrollBar, ScrollArea, TabWidget, Dialog and message boxes.

from draw import text_width, line_h
from core import Widget, Signal, KEY_ENTER, KEY_LEFT, KEY_RIGHT, KEY_UP, KEY_DOWN, KEY_ESCAPE
from core import KEY_HOME, KEY_END, KEY_PAGE_UP, KEY_PAGE_DOWN
from layout import VBox, HBox
from widgets import Panel, Label, Button, TEXT, TEXT_DIM, PANEL, PANEL_BORDER, FIELD, FOCUS, ACCENT, ACCENT_HI
from widgets import BTN_TOP, BTN_BOTTOM, BG

SB = 10                  # scroll bar thickness
THUMB = 0xFF5C5F66
THUMB_HI = 0xFF7A7E87
TAB_BG = 0xFF26282C
TITLE_TOP = 0xFF3A3C43
TITLE_BOTTOM = 0xFF2F3136


class ScrollBar(Widget):
    def __init__(self, vertical, parent=None):
        Widget.__init__(self, parent)
        self.vertical = vertical
        self.total = 0           # content length
        self.page = 0            # visible length
        self.value = 0           # first visible pixel
        self.step = 3 * (line_h() + 4)
        self.drag = -1           # pointer offset inside the thumb while dragging
        self.value_changed = Signal()

    def size_hint(self):
        return [SB, 60] if self.vertical else [60, SB]

    def max_value(self):
        return max(0, self.total - self.page)

    def set_range(self, total, page):
        if total != self.total or page != self.page:
            self.total = total
            self.page = page
            self.update()
        self.set_value(self.value)

    def set_value(self, v):
        v = max(0, min(self.max_value(), v))
        if v != self.value:
            self.value = v
            self.update()
            self.value_changed.emit(v)

    def length(self):
        return self.h if self.vertical else self.w

    def thumb(self):
        # [start offset, length] along the bar
        track = self.length()
        if self.total <= 0 or self.page >= self.total:
            return [0, track]
        tl = max(16, track * self.page // self.total)
        mv = self.max_value()
        return [(track - tl) * self.value // mv if mv > 0 else 0, tl]

    def paint(self, p):
        p.rect(self.x, self.y, self.w, self.h, FIELD)
        t = self.thumb()
        c = THUMB_HI if self.hovered or self.drag >= 0 else THUMB
        if self.vertical:
            p.rect(self.x + 2, self.y + t[0], self.w - 4, t[1], c)
        else:
            p.rect(self.x + t[0], self.y + 2, t[1], self.h - 4, c)

    def pos_of(self, ev):
        return ev.y - self.y if self.vertical else ev.x - self.x

    def mouse_press(self, ev):
        if ev.button != 1:
            ev.ignore()
            return
        t = self.thumb()
        pos = self.pos_of(ev)
        if pos < t[0]:
            self.set_value(self.value - self.page)
        elif pos >= t[0] + t[1]:
            self.set_value(self.value + self.page)
        else:
            self.drag = pos - t[0]
            self.update()

    def mouse_move(self, ev):
        if self.drag < 0:
            return
        t = self.thumb()
        room = self.length() - t[1]
        if room <= 0:
            return
        start = self.pos_of(ev) - self.drag
        self.set_value((start * self.max_value() + room // 2) // room)

    def mouse_release(self, ev):
        if self.drag >= 0:
            self.drag = -1
            self.update()

    def wheel(self, ev):
        self.set_value(self.value - ev.delta * self.step)


class ScrollArea(Widget):
    # Shows one content widget through a viewport. Scrolling moves the content with
    # translate() (positions and cached commands shift, nothing is laid out or repainted).
    def __init__(self, parent=None):
        Widget.__init__(self, parent)
        self.clips = True
        self.content = None
        self.sx = 0
        self.sy = 0
        self.vw = 0              # viewport size
        self.vh = 0
        self.vbar = ScrollBar(True, self)
        self.hbar = ScrollBar(False, self)
        self.vbar.visible = False
        self.hbar.visible = False
        self.vbar.value_changed.connect(lambda v: self.scroll_to(self.sx, v))
        self.hbar.value_changed.connect(lambda v: self.scroll_to(v, self.sy))

    def set_widget(self, w):
        if self.content is not None:
            self.remove(self.content)
        self.add(w)
        # content first, so the bars stay on top for drawing and hit tests
        self.children.remove(w)
        self.children.insert(0, w)
        self.content = w
        self.invalidate_layout()

    def size_hint(self):
        if self.content is None:
            return [100, 100]
        h = self.content.hint()
        return [min(h[0] + SB, 400), min(h[1], 300)]

    def relayout(self):
        c = self.content
        if c is None or self.w <= 0:
            return
        ch = c.hint()
        need_v = ch[1] > self.h
        need_h = ch[0] > self.w - (SB if need_v else 0)
        if need_h and not need_v:
            need_v = ch[1] > self.h - SB
        vw = self.w - (SB if need_v else 0)
        vh = self.h - (SB if need_h else 0)
        self.vw = vw
        self.vh = vh
        cw = max(vw, ch[0])
        chh = max(vh, ch[1])
        self.sx = max(0, min(self.sx, cw - vw))
        self.sy = max(0, min(self.sy, chh - vh))
        c.set_geometry(self.x - self.sx, self.y - self.sy, cw, chh)
        c.relayout()
        self.vbar.set_visible(need_v)
        self.hbar.set_visible(need_h)
        self.vbar.set_geometry(self.x + vw, self.y, SB, vh)
        self.hbar.set_geometry(self.x, self.y + vh, vw, SB)
        self.vbar.set_range(chh, vh)
        self.hbar.set_range(cw, vw)

    def scroll_to(self, sx, sy):
        c = self.content
        if c is None:
            return
        sx = max(0, min(sx, c.w - self.vw))
        sy = max(0, min(sy, c.h - self.vh))
        if sx == self.sx and sy == self.sy:
            return
        c.translate(self.sx - sx, self.sy - sy)
        self.sx = sx
        self.sy = sy
        self.index = None
        self.structure_changed()
        self.vbar.set_value(sy)
        self.hbar.set_value(sx)

    def wheel(self, ev):
        if self.vbar.visible:
            self.scroll_to(self.sx, self.sy - ev.delta * self.vbar.step)
        elif self.hbar.visible:
            self.scroll_to(self.sx - ev.delta * self.hbar.step, self.sy)
        else:
            ev.ignore()

    def child_focused(self, w):
        # bring the focused descendant into view
        if self.content is None or not self.app.is_inside(w, self.content):
            return
        sx = self.sx
        sy = self.sy
        if w.y < self.y:
            sy -= self.y - w.y
        elif w.y + w.h > self.y + self.vh:
            sy += min(w.y - self.y, w.y + w.h - self.y - self.vh)
        if w.x < self.x:
            sx -= self.x - w.x
        elif w.x + w.w > self.x + self.vw:
            sx += min(w.x - self.x, w.x + w.w - self.x - self.vw)
        self.scroll_to(sx, sy)


class TabWidget(Widget):
    def __init__(self, parent=None):
        Widget.__init__(self, parent)
        self.titles = []
        self.pages = []
        self.current = -1
        self.focusable = True
        self.clips = True
        self.current_changed = Signal()

    def bar_h(self):
        return line_h() + 10

    def add_tab(self, page, title):
        self.titles.append(title)
        self.pages.append(page)
        self.add(page)
        page.visible = len(self.pages) == 1
        if self.current < 0:
            self.current = 0
        self.invalidate_layout()
        return page

    def tab_w(self, i):
        return text_width(self.titles[i]) + 20

    def tab_at(self, px, py):
        if py < self.y or py >= self.y + self.bar_h():
            return -1
        x = self.x
        for i in range(len(self.titles)):
            w = self.tab_w(i)
            if px >= x and px < x + w:
                return i
            x += w
        return -1

    def size_hint(self):
        w = 0
        for i in range(len(self.titles)):
            w += self.tab_w(i)
        h = 0
        for p in self.pages:
            ph = p.hint()
            w = max(w, ph[0] + 2)
            h = max(h, ph[1])
        return [w, h + self.bar_h() + 2]

    def relayout(self):
        if self.current >= 0 and self.w > 0:
            b = self.bar_h()
            self.pages[self.current].set_geometry(self.x + 1, self.y + b + 1, self.w - 2, self.h - b - 2)

    def set_current(self, i):
        if i < 0 or i >= len(self.pages) or i == self.current:
            return
        self.pages[self.current].set_visible(False)
        self.current = i
        self.pages[i].set_visible(True)
        self.relayout()
        self.update()
        self.current_changed.emit(i)

    def paint(self, p):
        b = self.bar_h()
        p.rect(self.x, self.y, self.w, b, TAB_BG)
        p.rect(self.x, self.y + b, self.w, self.h - b, PANEL)
        p.frame(self.x, self.y + b, self.w, self.h - b, 1, PANEL_BORDER)
        x = self.x
        for i in range(len(self.titles)):
            w = self.tab_w(i)
            if i == self.current:
                p.rect(x, self.y, w, b + 1, PANEL)
                p.rect(x, self.y, w, 2, FOCUS if self.focused else ACCENT)
            p.text_in(x, self.y, w, b, TEXT if i == self.current else TEXT_DIM, self.titles[i], 1)
            x += w

    def mouse_press(self, ev):
        i = self.tab_at(ev.x, ev.y)
        if i < 0:
            ev.ignore()
            return
        self.set_current(i)

    def key_press(self, ev):
        if ev.key == KEY_LEFT:
            self.set_current(self.current - 1)
        elif ev.key == KEY_RIGHT:
            self.set_current(self.current + 1)
        else:
            ev.ignore()


class Dialog(Panel):
    # A modal popup with a title bar; drag it by the title. open() shows it centered;
    # accept()/reject()/done(r) close it and emit finished(r).
    def __init__(self, title):
        Panel.__init__(self, None, PANEL, PANEL_BORDER)
        self.title = title
        self.result = 0
        self.reject_result = 0
        self.default_button = None
        self.drag = None         # [dx, dy] while dragging the title bar
        self.finished = Signal()

    def bar_h(self):
        return line_h() + 10

    def size_hint(self):
        h = [160, 40]
        if self.layout is not None:
            h = self.layout.size_hint()
        return [max(h[0], text_width(self.title) + 40), h[1] + self.bar_h()]

    def relayout(self):
        if self.layout is not None and self.w > 0:
            b = self.bar_h()
            self.layout.apply(self.x, self.y + b, self.w, self.h - b)

    def paint(self, p):
        b = self.bar_h()
        p.rect(self.x, self.y, self.w, self.h, self.color)
        p.gradient(self.x, self.y, self.w, b, TITLE_TOP, TITLE_BOTTOM)
        p.text_in(self.x + 10, self.y, self.w - 20, b, TEXT, self.title, 0)
        p.frame(self.x, self.y, self.w, self.h, 1, ACCENT)

    def open(self, app):
        h = self.hint()
        app.open_popup(self, (app.w - h[0]) // 2, (app.h - h[1]) // 3, True, None)
        if self.default_button is not None:
            app.set_focus(self.default_button)

    def done(self, r):
        self.result = r
        if self.app is not None:
            self.app.close_popup(self)
        self.finished.emit(r)

    def accept(self):
        self.done(1)

    def reject(self):
        self.done(self.reject_result)

    def mouse_press(self, ev):
        if ev.button == 1 and ev.y < self.y + self.bar_h():
            self.drag = [ev.x - self.x, ev.y - self.y]

    def mouse_move(self, ev):
        if self.drag is None:
            return
        a = self.app
        nx = max(0, min(a.w - self.w, ev.x - self.drag[0]))
        ny = max(0, min(a.h - self.h, ev.y - self.drag[1]))
        if nx != self.x or ny != self.y:
            self.translate(nx - self.x, ny - self.y)
            self.structure_changed()

    def mouse_release(self, ev):
        self.drag = None

    def key_press(self, ev):
        if ev.key == KEY_ESCAPE:
            self.reject()
        elif ev.key == KEY_ENTER and self.default_button is not None:
            self.default_button.clicked.emit()
        else:
            ev.ignore()


def message_box(app, title, text, buttons, fn=None):
    # Opens a modal box with a message and a row of buttons; fn(index) gets the button
    # pressed (-1 for Escape). Returns the dialog.
    d = Dialog(title)
    box = VBox(10, 12)
    msg = Label(text)
    box.add(msg, 1)
    row = HBox(8, 0)
    row.add_stretch()
    holder = Panel(None, PANEL, 0)
    btns = []
    for i in range(len(buttons)):
        b = Button(buttons[i])
        b.min_w = 72
        b.clicked.connect(make_done(d, i))
        row.add(b)
        btns.append(b)
    holder.set_layout(row)
    box.add(holder)
    d.set_layout(box)
    d.reject_result = -1
    if len(btns) > 0:
        d.default_button = btns[0]
    if fn is not None:
        d.finished.connect(fn)
    d.open(app)
    return d


def make_done(d, i):
    return lambda: d.done(i)
