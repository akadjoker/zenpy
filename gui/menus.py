# Actions, popup menus (with submenus), the menu bar and the combo box.
#
# Menus are transient popups (see Application.open_popup): a click outside closes the whole
# chain, Escape closes the innermost one. The menu bar is the owner of the menu it opened, so
# moving over another title while a menu is open switches to that title's menu.

from draw import text_width, line_h
from core import Widget, Signal, KEY_ENTER, KEY_SPACE, KEY_LEFT, KEY_RIGHT, KEY_UP, KEY_DOWN
from core import KEY_HOME, KEY_END, KEY_ESCAPE, KEY_F1, MOD_CTRL, MOD_SHIFT
from widgets import ListView, TEXT, TEXT_DIM, PANEL, PANEL_BORDER, FIELD, FOCUS, SEL, ACCENT, ACCENT_HI
from widgets import BTN_TOP, BTN_BOTTOM, BTN_HOVER_TOP

MENU_BG = 0xFF232428
MENU_SEP = 0xFF3F4147
BAR_BG = 0xFF1E1F22


def parse_shortcut(s):
    # "Ctrl+Shift+S" -> [mods, key]; [0, 0] when empty or not understood.
    if len(s) == 0:
        return [0, 0]
    mods = 0
    parts = s.split("+")
    for i in range(len(parts) - 1):
        p = parts[i].lower()
        if p == "ctrl":
            mods |= MOD_CTRL
        elif p == "shift":
            mods |= MOD_SHIFT
        else:
            return [0, 0]
    k = parts[len(parts) - 1]
    if len(k) >= 2 and len(k) <= 3 and k[0] == "F" and k[1:].isdigit():
        n = int(k[1:])
        if n >= 1 and n <= 12:
            return [mods, KEY_F1 + n - 1]
    if len(k) != 1:
        return [0, 0]
    return [mods, ord(k.lower())]


class Action:
    def __init__(self, text, shortcut="", checkable=False, checked=False):
        self.text = text
        self.shortcut = shortcut
        self.enabled = True
        self.checkable = checkable
        self.checked = checked
        self.menu = None        # submenu
        self.triggered = Signal()

    def trigger(self):
        if not self.enabled:
            return
        if self.checkable:
            self.checked = not self.checked
        self.triggered.emit()


class Menu(Widget):
    def __init__(self, title=""):
        Widget.__init__(self, None)
        self.title = title
        self.items = []          # Action, or None for a separator
        self.current = -1
        self.focusable = True
        self.parent_menu = None
        self.sub = None          # open submenu
        self.bar = None          # menu bar that opened it
        self.triggered = Signal()   # action, emitted by the menu the chain started from

    # --- building ---------------------------------------------------------

    def add(self, action):
        self.items.append(action)
        return action

    def add_action(self, text, shortcut="", fn=None):
        a = Action(text, shortcut)
        if fn is not None:
            a.triggered.connect(fn)
        return self.add(a)

    def add_separator(self):
        self.items.append(None)

    def add_menu(self, title):
        a = Action(title)
        a.menu = Menu(title)
        self.add(a)
        return a.menu

    def actions(self, out):
        # every action in this menu and its submenus (for shortcuts)
        for a in self.items:
            if a is not None:
                if a.menu is not None:
                    a.menu.actions(out)
                else:
                    out.append(a)
        return out

    # --- geometry ---------------------------------------------------------

    def row_h(self):
        return line_h() + 6

    def item_h(self, a):
        return 7 if a is None else self.row_h()

    def size_hint(self):
        tw = 0
        sw = 0
        h = 4
        for a in self.items:
            h += self.item_h(a)
            if a is not None:
                tw = max(tw, text_width(a.text))
                sw = max(sw, text_width(a.shortcut))
        gap = 24 if sw > 0 else 0
        return [24 + tw + gap + sw + 20, h]

    def row_y(self, i):
        y = self.y + 2
        for j in range(i):
            y += self.item_h(self.items[j])
        return y

    def row_at(self, py):
        y = self.y + 2
        for i in range(len(self.items)):
            h = self.item_h(self.items[i])
            if py >= y and py < y + h:
                return i
            y += h
        return -1

    def selectable(self, i):
        if i < 0 or i >= len(self.items):
            return False
        a = self.items[i]
        return a is not None and a.enabled

    # --- painting ---------------------------------------------------------

    def paint(self, p):
        p.rect(self.x, self.y, self.w, self.h, MENU_BG)
        p.frame(self.x, self.y, self.w, self.h, 1, PANEL_BORDER)
        rh = self.row_h()
        y = self.y + 2
        for i in range(len(self.items)):
            a = self.items[i]
            if a is None:
                p.rect(self.x + 6, y + 3, self.w - 12, 1, MENU_SEP)
                y += 7
                continue
            if i == self.current and a.enabled:
                p.rect(self.x + 2, y, self.w - 4, rh, SEL)
            color = TEXT if a.enabled else TEXT_DIM
            if a.checkable:
                s = line_h() - 6
                bx = self.x + 6
                by = y + (rh - s) // 2
                p.frame(bx, by, s, s, 1, color)
                if a.checked:
                    p.rect(bx + 3, by + 3, s - 6, s - 6, ACCENT_HI)
            p.text_in(self.x + 24, y, self.w - 44, rh, color, a.text, 0)
            if len(a.shortcut) > 0:
                p.text_in(self.x + 24, y, self.w - 36, rh, TEXT_DIM, a.shortcut, 2)
            if a.menu is not None:
                ax = self.x + self.w - 14
                ay = y + rh // 2 - 4
                p.rect(ax, ay, 2, 9, color)
                p.rect(ax + 2, ay + 2, 2, 5, color)
                p.rect(ax + 4, ay + 4, 1, 1, color)
            y += rh

    # --- behaviour ----------------------------------------------------------

    def set_current(self, i):
        if i != self.current:
            self.current = i
            self.update()

    def chain_root(self):
        m = self
        while m.parent_menu is not None:
            m = m.parent_menu
        return m

    def open_sub(self, i, select_first):
        a = self.items[i]
        if self.sub is a.menu:
            return
        self.close_sub()
        m = a.menu
        m.parent_menu = self
        m.bar = self.bar
        m.current = -1
        self.sub = m
        self.app.open_popup(m, self.x + self.w - 2, self.row_y(i) - 2, False, None)
        if select_first:
            m.move_current(1)

    def close_sub(self):
        if self.sub is not None:
            self.app.close_popup(self.sub)

    def popup_closed(self):
        self.sub = None
        if self.parent_menu is not None:
            if self.parent_menu.sub is self:
                self.parent_menu.sub = None
            self.parent_menu = None
        elif self.bar is not None:
            self.bar.menu_closed(self)

    def activate(self, i):
        a = self.items[i]
        if a.menu is not None:
            self.open_sub(i, True)
            return
        root = self.chain_root()
        self.app.close_popup(root)
        a.trigger()
        root.triggered.emit(a)

    def move_current(self, d):
        n = len(self.items)
        if n == 0:
            return
        i = self.current
        for k in range(n):
            i = (i + d) % n if i >= 0 else (0 if d > 0 else n - 1)
            if self.selectable(i):
                self.set_current(i)
                return

    def mouse_move(self, ev):
        if not self.contains(ev.x, ev.y):
            return
        i = self.row_at(ev.y)
        if not self.selectable(i):
            i = -1
        if i == self.current:
            return
        self.set_current(i)
        if i >= 0 and self.items[i].menu is not None:
            self.open_sub(i, False)
        else:
            self.close_sub()

    def leave(self):
        if self.sub is None:
            self.set_current(-1)

    def mouse_press(self, ev):
        pass

    def mouse_release(self, ev):
        if not self.contains(ev.x, ev.y):
            return
        i = self.row_at(ev.y)
        if self.selectable(i):
            self.activate(i)

    def key_press(self, ev):
        k = ev.key
        if k == KEY_DOWN:
            self.move_current(1)
        elif k == KEY_UP:
            self.move_current(-1)
        elif k == KEY_HOME:
            self.current = -1
            self.move_current(1)
        elif k == KEY_END:
            self.current = -1
            self.move_current(-1)
        elif k == KEY_ENTER or k == KEY_SPACE:
            if self.selectable(self.current):
                self.activate(self.current)
        elif k == KEY_RIGHT:
            if self.selectable(self.current) and self.items[self.current].menu is not None:
                self.open_sub(self.current, True)
            elif self.bar is not None:
                self.bar.step(1)
        elif k == KEY_LEFT:
            if self.parent_menu is not None:
                self.app.close_popup(self)
            elif self.bar is not None:
                self.bar.step(-1)
        elif k == KEY_ESCAPE:
            self.app.close_popup(self)
        else:
            ev.ignore()

    def popup(self, app, x, y):
        # as a context menu
        self.parent_menu = None
        self.bar = None
        self.current = -1
        app.open_popup(self, x, y, False, None)


class MenuBar(Widget):
    def __init__(self, parent=None):
        Widget.__init__(self, parent)
        self.menus = []
        self.open_i = -1
        self.hover_i = -1

    def add_menu(self, title):
        m = Menu(title)
        m.bar = self
        self.menus.append(m)
        self.update()
        self.invalidate_layout()
        return m

    def actions(self):
        out = []
        for m in self.menus:
            m.actions(out)
        return out

    def install_shortcuts(self, app):
        # every action with a shortcut text becomes an application shortcut
        for a in self.actions():
            sc = parse_shortcut(a.shortcut)
            if sc[1] != 0:
                app.add_shortcut(sc[0], sc[1], a.trigger)

    def item_w(self, i):
        return text_width(self.menus[i].title) + 16

    def item_x(self, i):
        x = self.x + 4
        for j in range(i):
            x += self.item_w(j)
        return x

    def item_at(self, px, py):
        if not self.contains(px, py):
            return -1
        x = self.x + 4
        for i in range(len(self.menus)):
            w = self.item_w(i)
            if px >= x and px < x + w:
                return i
            x += w
        return -1

    def size_hint(self):
        w = 8
        for i in range(len(self.menus)):
            w += self.item_w(i)
        return [w, line_h() + 8]

    def paint(self, p):
        p.rect(self.x, self.y, self.w, self.h, BAR_BG)
        x = self.x + 4
        for i in range(len(self.menus)):
            w = self.item_w(i)
            if i == self.open_i:
                p.rect(x, self.y + 2, w, self.h - 4, SEL)
            elif i == self.hover_i:
                p.rect(x, self.y + 2, w, self.h - 4, BTN_TOP)
            p.text_in(x, self.y, w, self.h, TEXT, self.menus[i].title, 1)
            x += w

    def open(self, i, select_first):
        if self.open_i >= 0:
            self.app.close_popup(self.menus[self.open_i])
        m = self.menus[i]
        m.current = -1
        m.parent_menu = None
        m.bar = self
        self.app.open_popup(m, self.item_x(i), self.y + self.h, False, self)
        self.open_i = i
        self.update()
        if select_first:
            m.move_current(1)

    def step(self, d):
        if self.open_i >= 0 and len(self.menus) > 0:
            self.open((self.open_i + d) % len(self.menus), True)

    def menu_closed(self, m):
        if self.open_i >= 0 and self.menus[self.open_i] is m:
            self.open_i = -1
            self.update()

    def mouse_press(self, ev):
        i = self.item_at(ev.x, ev.y)
        if i < 0:
            ev.ignore()
            return
        if i == self.open_i:
            self.app.close_popup(self.menus[i])
        else:
            self.open(i, False)

    def mouse_move(self, ev):
        i = self.item_at(ev.x, ev.y)
        if i != self.hover_i:
            self.hover_i = i
            self.update()
        if i >= 0 and self.open_i >= 0 and i != self.open_i:
            self.open(i, False)

    def leave(self):
        if self.hover_i >= 0:
            self.hover_i = -1
            self.update()


class ComboBox(Widget):
    def __init__(self, items, parent=None):
        Widget.__init__(self, parent)
        self.items = items
        self.current = 0 if len(items) > 0 else -1
        self.focusable = True
        self.max_rows = 10
        self.list = ListView([])
        self.list.single_click = True
        self.list.track_hover = True
        self.list.activated.connect(self.picked)
        self.current_changed = Signal()

    def text(self):
        return self.items[self.current] if self.current >= 0 else ""

    def size_hint(self):
        w = 40
        for s in self.items:
            w = max(w, text_width(s))
        return [w + 34, line_h() + 12]

    def set_current(self, i):
        if len(self.items) == 0:
            return
        i = max(0, min(len(self.items) - 1, i))
        if i != self.current:
            self.current = i
            self.update()
            self.current_changed.emit(i)

    def is_open(self):
        return self.app is not None and self.app.popup_index(self.list) >= 0

    def show_list(self):
        lv = self.list
        if lv.items is not self.items:
            lv.set_items(self.items)
        rows = max(1, min(self.max_rows, len(self.items)))
        h = rows * lv.row_h + 2
        lv.set_fixed_size(self.w, h)
        lv.current = -1
        lv.top = 0
        lv.h = h
        lv.set_current(self.current)
        y = self.y + self.h
        if y + h > self.app.h and self.y - h >= 0:
            y = self.y - h
        self.app.open_popup(lv, self.x, y, False, self)

    def picked(self, i):
        self.app.close_popup(self.list)
        self.set_current(i)

    def paint(self, p):
        x = self.x
        y = self.y
        w = self.w
        h = self.h
        if self.hovered and self.enabled:
            p.gradient(x, y, w, h, BTN_HOVER_TOP, BTN_TOP)
        else:
            p.gradient(x, y, w, h, BTN_TOP, BTN_BOTTOM)
        p.frame(x, y, w, h, 1, FOCUS if self.focused else PANEL_BORDER)
        p.text_in(x + 8, y, w - 30, h, TEXT if self.enabled else TEXT_DIM, self.text(), 0)
        ax = x + w - 18
        ay = y + h // 2 - 2
        p.rect(ax, ay, 9, 2, TEXT_DIM)
        p.rect(ax + 2, ay + 2, 5, 2, TEXT_DIM)
        p.rect(ax + 4, ay + 4, 1, 1, TEXT_DIM)

    def mouse_press(self, ev):
        if ev.button != 1:
            ev.ignore()
            return
        if self.is_open():
            self.app.close_popup(self.list)
        else:
            self.show_list()

    def wheel(self, ev):
        self.set_current(self.current - ev.delta)

    def key_press(self, ev):
        k = ev.key
        if k == KEY_UP:
            self.set_current(self.current - 1)
        elif k == KEY_DOWN:
            self.set_current(self.current + 1)
        elif k == KEY_HOME:
            self.set_current(0)
        elif k == KEY_END:
            self.set_current(len(self.items) - 1)
        elif k == KEY_SPACE or k == KEY_ENTER:
            self.show_list()
        else:
            ev.ignore()
