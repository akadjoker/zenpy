# Widget tree, signals, events and the application that routes input and builds frames.
#
# Retained mode: every widget keeps the commands it painted last time (cache) and
# repaints only after update(). A frame is the caches of the visible tree joined in
# order, with a clip pushed around the children of widgets that clip.
#
# Each widget remembers where its block sits in the frame (fpos, flen). When only looks
# changed (hover, text, value) and a repainted block keeps its length, it is copied over
# the old one in place; the frame is rebuilt only when the structure changed (geometry,
# tree, visibility) or a block changed length.

from draw import Painter, CMD_CLIP, CMD_RECT, translate_cmds, text_width, line_h

# Keys (the host maps its key codes to these).
KEY_BACKSPACE = 8
KEY_TAB = 9
KEY_ENTER = 13
KEY_ESCAPE = 27
KEY_SPACE = 32
KEY_DELETE = 127
KEY_LEFT = 1001
KEY_RIGHT = 1002
KEY_UP = 1003
KEY_DOWN = 1004
KEY_HOME = 1005
KEY_END = 1006
KEY_PAGE_UP = 1007
KEY_PAGE_DOWN = 1008
KEY_F1 = 1101       # F1..F12 = 1101..1112

MOD_SHIFT = 1
MOD_CTRL = 2

BIG = 1 << 30
INDEX_MIN = 32      # children before a container builds a spatial index for hit tests
INDEX_CELL = 64     # its cell size in pixels
TIP_DELAY = 500     # ms the mouse rests on a widget before its tooltip shows
DOUBLE_MS = 400     # ms between presses that count as a double (triple) click
DOUBLE_PX = 4       # and how far the mouse may move between them


class Signal:
    def __init__(self):
        self.slots = []

    def connect(self, fn):
        self.slots.append(fn)

    def disconnect(self, fn):
        if fn in self.slots:
            self.slots.remove(fn)

    def emit(self, *args):
        for fn in list(self.slots):
            fn(*args)


class Event:
    def __init__(self, x, y):
        self.x = x
        self.y = y
        self.button = 0
        self.key = 0
        self.text = ""
        self.mods = 0
        self.delta = 0
        self.clicks = 1          # 2 for a double click, 3 for a triple one
        self.accepted = True

    def ignore(self):
        self.accepted = False


class Widget:
    def __init__(self, parent=None):
        self.parent = None
        self.app = None
        self.children = []
        self.x = 0
        self.y = 0
        self.w = 0
        self.h = 0
        self.visible = True
        self.enabled = True
        self.focusable = False
        self.hovered = False
        self.focused = False
        self.clips = False
        self.layout = None
        self.cache = []
        self.dirty = True
        self.min_w = 0
        self.min_h = 0
        self.max_w = BIG
        self.max_h = BIG
        self.stretch = 0
        self.name = ""
        self.tooltip = ""
        self.queued = False     # in app.dirty_widgets
        self.fpos = 0           # where the cache sits in app.frame
        self.flen = 0
        self.fgen = -1          # frame generation it was emitted in
        self.index = None       # spatial index of the children (see child_at)
        self.lgen = -1          # layout pass it was last laid out in
        if parent is not None:
            parent.add(self)

    # --- tree -------------------------------------------------------------

    def add(self, child):
        if child.parent is not None:
            child.parent.remove(child)
        child.parent = self
        self.children.append(child)
        child.attach(self.app)
        self.index = None
        self.update()
        self.structure_changed()
        return child

    def remove(self, child):
        if child in self.children:
            self.children.remove(child)
            if self.app is not None:
                self.app.forget(child)
            child.parent = None
            child.attach(None)
            self.index = None
            self.update()
            self.structure_changed()

    def attach(self, app):
        self.app = app
        for c in self.children:
            c.attach(app)

    def set_layout(self, layout):
        self.layout = layout
        for w in layout.widgets():
            if w.parent is not self:
                self.add(w)
        self.relayout()

    # --- geometry ---------------------------------------------------------

    def size_hint(self):
        if self.layout is not None:
            return self.layout.size_hint()
        return [self.min_w, self.min_h]

    def hint(self):
        # size_hint clamped by the widget's own min/max
        sh = self.size_hint()
        w = min(max(sh[0], self.min_w), self.max_w)
        h = min(max(sh[1], self.min_h), self.max_h)
        return [w, h]

    def set_fixed_size(self, w, h):
        self.min_w = w
        self.max_w = w
        self.min_h = h
        self.max_h = h

    def set_geometry(self, x, y, w, h):
        if x == self.x and y == self.y and w == self.w and h == self.h:
            return
        self.x = x
        self.y = y
        self.w = w
        self.h = h
        if self.parent is not None:
            self.parent.index = None
        self.update()
        self.structure_changed()
        if self.app is not None:
            self.lgen = self.app.lgen
        self.relayout()
        self.resized()

    def resized(self):
        pass

    def translate(self, dx, dy):
        # Move the subtree without laying it out again: positions and cached commands shift,
        # spatial indexes stay valid (they are relative to their owner).
        self.x += dx
        self.y += dy
        if not self.dirty:
            translate_cmds(self.cache, dx, dy)
        for c in self.children:
            c.translate(dx, dy)

    def child_focused(self, w):
        # a descendant w got the focus (scroll areas bring it into view)
        pass

    def relayout(self):
        if self.layout is not None and self.w > 0:
            self.layout.apply(self.x, self.y, self.w, self.h)

    def invalidate_layout(self):
        # a size hint changed: lay out again from the top
        if self.app is not None:
            self.app.layout_dirty = True

    def contains(self, px, py):
        return px >= self.x and py >= self.y and px < self.x + self.w and py < self.y + self.h

    def set_visible(self, v):
        if v != self.visible:
            self.visible = v
            if self.parent is not None:
                self.parent.index = None
            self.structure_changed()
            self.invalidate_layout()

    def set_enabled(self, v):
        if v != self.enabled:
            self.enabled = v
            self.update()

    # --- painting ---------------------------------------------------------

    def update(self):
        self.dirty = True
        app = self.app
        if app is not None:
            app.needs_frame = True
            if not self.queued:
                self.queued = True
                app.dirty_widgets.append(self)

    def structure_changed(self):
        if self.app is not None:
            self.app.needs_frame = True
            self.app.structure_dirty = True

    def child_at(self, x, y):
        # Topmost visible child under x, y (later children are on top).
        kids = self.children
        n = len(kids)
        if n < INDEX_MIN:
            i = n - 1
            while i >= 0:
                c = kids[i]
                if c.visible and c.contains(x, y):
                    return c
                i -= 1
            return None
        if self.index is None:
            self.build_index()
        cell = self.index.get(((y - self.y) // INDEX_CELL) * 65536 + (x - self.x) // INDEX_CELL)
        if cell is None:
            return None
        i = len(cell) - 1
        while i >= 0:
            c = cell[i]
            if c.contains(x, y):
                return c
            i -= 1
        return None

    def build_index(self):
        # cell key -> visible children overlapping that cell, in child order
        idx = {}
        for c in self.children:
            if not c.visible or c.w <= 0 or c.h <= 0:
                continue
            x0 = (c.x - self.x) // INDEX_CELL
            x1 = (c.x + c.w - 1 - self.x) // INDEX_CELL
            y0 = (c.y - self.y) // INDEX_CELL
            y1 = (c.y + c.h - 1 - self.y) // INDEX_CELL
            for cy in range(y0, y1 + 1):
                for cx in range(x0, x1 + 1):
                    k = cy * 65536 + cx
                    lst = idx.get(k)
                    if lst is None:
                        lst = []
                        idx[k] = lst
                    lst.append(c)
        self.index = idx

    def paint(self, p):
        pass

    # --- events (override) -------------------------------------------------

    def mouse_press(self, ev):
        ev.ignore()

    def mouse_release(self, ev):
        ev.ignore()

    def mouse_move(self, ev):
        ev.ignore()

    def wheel(self, ev):
        ev.ignore()

    def key_press(self, ev):
        ev.ignore()

    def enter(self):
        pass

    def leave(self):
        pass

    def focus_in(self):
        pass

    def focus_out(self):
        pass

    def popup_closed(self):
        pass


class ToolTip(Widget):
    # The text box Application shows over everything when the mouse rests on a widget.
    def __init__(self):
        Widget.__init__(self)
        self.text = ""

    def size_hint(self):
        return [text_width(self.text) + 12, line_h() + 6]

    def paint(self, p):
        p.rect(self.x, self.y, self.w, self.h, 0xFF111214)
        p.frame(self.x, self.y, self.w, self.h, 1, 0xFF5C5F66)
        p.text(self.x + 6, self.y + 3, 0xFFDBDEE1, self.text)


class Application:
    def __init__(self, w, h):
        self.w = w
        self.h = h
        self.root = None
        self.grab = None
        self.hover = None
        self.focus = None
        self.frame = []
        self.needs_frame = True
        self.structure_dirty = True
        self.dirty_widgets = []
        self.gen = 0           # bumped by every full build
        self.layout_dirty = True
        self.lgen = 0          # bumped by every layout pass
        self.popups = []       # [widget, modal, owner, focus before] bottom to top
        self.hit_layer = -1    # popup index of the last widget_at hit, -1 = root
        self.shortcuts = []    # [mods, key, fn]: keys nobody used, while no modal popup is open
        self.repaints = 0      # widgets repainted since start
        self.frames = 0        # frames built since start
        self.rebuilds = 0      # full builds among them
        self.clock = None      # host function -> ms; None = time_ms, moved by hand (tests)
        self.time_ms = 0
        self.clip_get = None   # host clipboard; None = clip_text, in memory
        self.clip_set = None
        self.clip_text = ""
        self.mouse_x = 0
        self.mouse_y = 0
        self.buttons = 0       # bit per button held
        self.last_press = [0, 0, 0, None, 0, 0]   # time, x, y, widget, button, clicks
        self.tip = ToolTip()
        self.tip_for = None    # widget whose tooltip is showing
        self.tip_done = False  # shown or cancelled for the current hover: wait for the next one
        self.hover_since = 0

    # --- clock and clipboard ---------------------------------------------------

    def now(self):
        if self.clock is not None:
            return self.clock()
        return self.time_ms

    def clipboard_text(self):
        if self.clip_get is not None:
            return self.clip_get()
        return self.clip_text

    def set_clipboard_text(self, s):
        self.clip_text = s
        if self.clip_set is not None:
            self.clip_set(s)

    # --- tooltips -------------------------------------------------------------

    def tick(self):
        # Timers. Shows the tooltip once the mouse has rested on a widget that has one.
        # Returns the ms until tick has something to do again, -1 for nothing.
        w = self.hover
        if w is None or self.tip_done or self.grab is not None or self.buttons != 0:
            return -1
        t = ""
        while w is not None and t == "":
            t = w.tooltip
            w = w.parent
        if t == "":
            return -1
        left = self.hover_since + TIP_DELAY - self.now()
        if left > 0:
            return left
        self.show_tip(self.hover, t)
        return -1

    def show_tip(self, w, text):
        tip = self.tip
        tip.text = text
        tip.attach(self)
        sh = tip.hint()
        x = max(0, min(self.mouse_x, self.w - sh[0]))
        y = self.mouse_y + 20
        if y + sh[1] > self.h:
            y = self.mouse_y - 4 - sh[1]
        tip.x = -1
        tip.set_geometry(x, max(0, y), sh[0], sh[1])
        tip.update()
        self.tip_for = w
        self.tip_done = True
        self.structure_dirty = True
        self.needs_frame = True

    def hide_tip(self):
        self.tip_done = True
        if self.tip_for is not None:
            self.tip_for = None
            self.tip.attach(None)
            self.structure_dirty = True
            self.needs_frame = True

    def set_root(self, widget):
        self.root = widget
        widget.attach(self)
        self.layout_dirty = True
        self.needs_frame = True
        self.structure_dirty = True

    def resize(self, w, h):
        self.w = w
        self.h = h
        self.layout_dirty = True
        self.needs_frame = True
        self.structure_dirty = True

    # --- popups -------------------------------------------------------------
    #
    # Popups are top-level widgets drawn over the root in the order they were opened. A modal
    # one (dialog) blocks input to everything under it; a transient one (menu, combo list)
    # closes when the user clicks outside it. owner is a widget under the popup that keeps
    # getting the mouse while it is open (the menu bar, the combo box).

    def open_popup(self, w, x, y, modal=False, owner=None):
        if self.popup_index(w) >= 0:
            self.close_popup(w)
        sh = w.hint()
        pw = min(sh[0], self.w)
        ph = min(sh[1], self.h)
        x = max(0, min(x, self.w - pw))
        y = max(0, min(y, self.h - ph))
        self.popups.append([w, modal, owner, self.focus])
        w.attach(self)
        w.x = -1   # force set_geometry to lay it out
        w.set_geometry(x, y, pw, ph)
        w.update()
        self.structure_dirty = True
        self.needs_frame = True
        f = self.first_focusable(w)
        if f is not None:
            self.set_focus(f)
        return w

    def popup_index(self, w):
        for i in range(len(self.popups)):
            if self.popups[i][0] is w:
                return i
        return -1

    def close_popup(self, w):
        # Closes w and every popup opened after it.
        i = self.popup_index(w)
        if i < 0:
            return
        self.close_from(i)

    def close_from(self, i):
        focus = self.popups[i][3]
        while len(self.popups) > i:
            e = self.popups.pop()
            p = e[0]
            self.forget(p)
            p.attach(None)
            p.popup_closed()
        self.structure_dirty = True
        self.needs_frame = True
        if focus is not None and focus.app is self:
            self.set_focus(focus)

    def transient_start(self):
        # index of the first popup in the run of transient popups at the top
        i = len(self.popups)
        while i > 0 and not self.popups[i - 1][1]:
            i -= 1
        return i

    def close_transient(self):
        k = self.transient_start()
        if k < len(self.popups):
            self.close_from(k)
            return True
        return False

    def first_focusable(self, w):
        if not w.visible or not w.enabled:
            return None
        if w.focusable:
            return w
        for c in w.children:
            f = self.first_focusable(c)
            if f is not None:
                return f
        return None

    def forget(self, widget):
        # a widget left the tree: drop every reference the router holds into it
        if self.is_inside(self.grab, widget):
            self.grab = None
        if self.is_inside(self.hover, widget):
            self.hover = None
        if self.is_inside(self.focus, widget):
            self.focus = None
        if self.is_inside(self.tip_for, widget):
            self.hide_tip()
        if self.is_inside(self.last_press[3], widget):
            self.last_press[3] = None
        self.needs_frame = True

    def is_inside(self, w, ancestor):
        while w is not None:
            if w is ancestor:
                return True
            w = w.parent
        return False

    # --- layout and frames ---------------------------------------------------

    def do_layout(self):
        if self.layout_dirty and self.root is not None:
            self.layout_dirty = False
            self.lgen += 1
            self.root.set_geometry(0, 0, self.w, self.h)
            self.relayout_tree(self.root)
            for e in self.popups:
                p = e[0]
                sh = p.hint()
                pw = min(max(p.w, sh[0]), self.w)
                ph = min(max(p.h, sh[1]), self.h)
                p.set_geometry(max(0, min(p.x, self.w - pw)), max(0, min(p.y, self.h - ph)), pw, ph)
                p.relayout()

    def relayout_tree(self, w):
        # A size hint somewhere changed: every container applies its layout again (a nested
        # one whose own geometry did not change would otherwise keep the old placement).
        if not w.visible:
            return
        if w.lgen != self.lgen:
            w.lgen = self.lgen
            w.relayout()
        for c in w.children:
            self.relayout_tree(c)

    def build_frame(self):
        # Returns True when self.frame changed.
        self.do_layout()
        if not self.needs_frame or self.root is None:
            return False
        self.needs_frame = False
        if not self.structure_dirty and self.patch():
            self.frames += 1
            return True
        self.structure_dirty = False
        for w in self.dirty_widgets:
            w.queued = False
        self.dirty_widgets = []
        self.gen += 1
        out = [CMD_CLIP, 0, 0, self.w, self.h]
        self.emit_tree(self.root, out, 0, 0, self.w, self.h)
        for e in self.popups:
            if e[1]:
                out += [CMD_RECT, 0, 0, self.w, self.h, 0x80000000]
            self.emit_tree(e[0], out, 0, 0, self.w, self.h)
        if self.tip_for is not None:
            self.emit_tree(self.tip, out, 0, 0, self.w, self.h)
        self.frame = out
        self.frames += 1
        self.rebuilds += 1
        return True

    def patch(self):
        # Repaint the queued widgets into the frame in place. False when a full build is needed.
        frame = self.frame
        gen = self.gen
        queue = self.dirty_widgets
        self.dirty_widgets = []
        ok = True
        for w in queue:
            w.queued = False
            if not ok or w.fgen != gen:
                continue    # not in the frame (hidden, culled): it repaints when it is emitted
            w.cache = []
            w.paint(Painter(w.cache))
            w.dirty = False
            self.repaints += 1
            cache = w.cache
            n = len(cache)
            if n != w.flen:
                ok = False
                continue
            pos = w.fpos
            for j in range(n):
                frame[pos + j] = cache[j]
        return ok

    def emit_tree(self, w, out, cx, cy, cw, ch):
        if not w.visible:
            return
        if w.x >= cx + cw or w.y >= cy + ch or w.x + w.w <= cx or w.y + w.h <= cy:
            return
        if w.dirty:
            w.cache = []
            w.paint(Painter(w.cache))
            w.dirty = False
            self.repaints += 1
        w.fpos = len(out)
        w.flen = len(w.cache)
        w.fgen = self.gen
        out += w.cache
        if len(w.children) == 0:
            return
        if w.clips:
            nx = max(cx, w.x)
            ny = max(cy, w.y)
            nw = min(cx + cw, w.x + w.w) - nx
            nh = min(cy + ch, w.y + w.h) - ny
            if nw <= 0 or nh <= 0:
                return
            out += [CMD_CLIP, nx, ny, nw, nh]
            for c in w.children:
                self.emit_tree(c, out, nx, ny, nw, nh)
            out += [CMD_CLIP, cx, cy, cw, ch]
        else:
            for c in w.children:
                self.emit_tree(c, out, cx, cy, cw, ch)

    # --- input ------------------------------------------------------------

    def widget_at(self, x, y):
        # Deepest widget under x, y. With popups open only they and their owners are reachable,
        # down to the first modal one. Sets hit_layer to the popup that was hit (-1 = root).
        i = len(self.popups) - 1
        while i >= 0:
            e = self.popups[i]
            self.hit_layer = i
            if e[0].visible and e[0].contains(x, y):
                return self.descend(e[0], x, y)
            o = e[2]
            if o is not None and o.app is self and o.visible and o.contains(x, y):
                return self.descend(o, x, y)
            if e[1]:
                return None
            i -= 1
        self.hit_layer = -1
        if len(self.popups) > 0:
            return None
        if self.root is None or not self.root.contains(x, y):
            return None
        return self.descend(self.root, x, y)

    def descend(self, w, x, y):
        while True:
            found = w.child_at(x, y)
            if found is None:
                return w
            w = found

    def enabled_target(self, w):
        while w is not None and not self.is_enabled(w):
            w = w.parent
        return w

    def is_enabled(self, w):
        while w is not None:
            if not w.enabled:
                return False
            w = w.parent
        return True

    def bubble(self, w, ev, kind):
        while w is not None:
            ev.accepted = True
            if kind == 0:
                w.mouse_press(ev)
            elif kind == 1:
                w.wheel(ev)
            else:
                w.key_press(ev)
            if ev.accepted:
                return w
            w = w.parent
        return None

    def set_focus(self, w):
        if w is self.focus:
            return
        old = self.focus
        self.focus = w
        if old is not None:
            old.focused = False
            old.focus_out()
            old.update()
        if w is not None:
            w.focused = True
            w.focus_in()
            w.update()
            p = w.parent
            while p is not None:
                p.child_focused(w)
                p = p.parent

    def set_hover(self, w):
        if w is self.hover:
            return
        old = self.hover
        self.hover = w
        self.hide_tip()
        self.tip_done = False
        self.hover_since = self.now()
        if old is not None:
            old.hovered = False
            old.leave()
            old.update()
        if w is not None:
            w.hovered = True
            w.enter()
            w.update()

    def mouse_move(self, x, y):
        self.do_layout()
        self.mouse_x = x
        self.mouse_y = y
        ev = Event(x, y)
        if self.grab is not None:
            self.grab.mouse_move(ev)
            return
        target = self.enabled_target(self.widget_at(x, y))
        self.set_hover(target)
        if target is not None:
            target.mouse_move(ev)

    def mouse_press(self, x, y, button, mods=0):
        self.do_layout()
        self.hide_tip()
        self.buttons |= 1 << button
        ev = Event(x, y)
        ev.button = button
        ev.mods = mods
        target = self.widget_at(x, y)
        if len(self.popups) > 0:
            k = self.transient_start()
            if (target is None or self.hit_layer < k) and k < len(self.popups):
                self.close_from(k)     # a click outside the menus closes them and is eaten
                self.grab = None
                self.mouse_move(x, y)
                return
            if target is None:
                return
        target = self.enabled_target(target)
        f = target
        while f is not None and not f.focusable:
            f = f.parent
        if f is not None:
            self.set_focus(f)
        t = self.now()
        lp = self.last_press
        near = abs(x - lp[1]) <= DOUBLE_PX and abs(y - lp[2]) <= DOUBLE_PX
        if lp[3] is target and lp[4] == button and t - lp[0] <= DOUBLE_MS and near:
            ev.clicks = lp[5] + 1
        self.last_press = [t, x, y, target, button, ev.clicks]
        g = self.bubble(target, ev, 0)
        self.grab = g if g is not None and g.app is self else None

    def mouse_release(self, x, y, button):
        ev = Event(x, y)
        ev.button = button
        self.buttons &= ~(1 << button)
        g = self.grab
        self.grab = None
        if g is not None:
            g.mouse_release(ev)
        self.mouse_move(x, y)

    def wheel(self, x, y, delta):
        self.do_layout()
        self.hide_tip()
        ev = Event(x, y)
        ev.delta = delta
        self.bubble(self.enabled_target(self.widget_at(x, y)), ev, 1)

    def key_press(self, key, text, mods):
        # True when something used the key.
        self.do_layout()
        self.hide_tip()
        ev = Event(0, 0)
        ev.key = key
        ev.text = text
        ev.mods = mods
        if self.bubble(self.focus, ev, 2) is not None:
            return True
        if key == KEY_TAB:
            self.focus_next((mods & MOD_SHIFT) != 0)
            return True
        if key == KEY_ESCAPE and len(self.popups) > 0:
            self.close_from(len(self.popups) - 1)
            return True
        if not self.modal_open():
            k = key
            if k >= 65 and k <= 90:
                k += 32
            for sc in self.shortcuts:
                if sc[0] == mods and sc[1] == k:
                    self.close_transient()
                    sc[2]()
                    return True
        return False

    def add_shortcut(self, mods, key, fn):
        self.shortcuts.append([mods, key, fn])

    def modal_open(self):
        for e in self.popups:
            if e[1]:
                return True
        return False

    def focus_chain(self, w, out):
        if not w.visible or not w.enabled:
            return
        if w.focusable:
            out.append(w)
        for c in w.children:
            self.focus_chain(c, out)

    def focus_next(self, backwards):
        chain = []
        if len(self.popups) > 0:
            self.focus_chain(self.popups[-1][0], chain)
        elif self.root is not None:
            self.focus_chain(self.root, chain)
        if len(chain) == 0:
            return
        i = -1
        for j in range(len(chain)):
            if chain[j] is self.focus:
                i = j
        if backwards:
            i = len(chain) - 1 if i <= 0 else i - 1
        else:
            i = (i + 1) % len(chain)
        self.set_focus(chain[i])
