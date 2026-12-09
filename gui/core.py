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

from draw import Painter, CMD_CLIP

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

MOD_SHIFT = 1
MOD_CTRL = 2

BIG = 1 << 30
INDEX_MIN = 32      # children before a container builds a spatial index for hit tests
INDEX_CELL = 64     # its cell size in pixels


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
        self.queued = False     # in app.dirty_widgets
        self.fpos = 0           # where the cache sits in app.frame
        self.flen = 0
        self.fgen = -1          # frame generation it was emitted in
        self.index = None       # spatial index of the children (see child_at)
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
        self.relayout()
        self.resized()

    def resized(self):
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
        self.repaints = 0      # widgets repainted since start
        self.frames = 0        # frames built since start
        self.rebuilds = 0      # full builds among them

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

    def forget(self, widget):
        # a widget left the tree: drop every reference the router holds into it
        if self.is_inside(self.grab, widget):
            self.grab = None
        if self.is_inside(self.hover, widget):
            self.hover = None
        if self.is_inside(self.focus, widget):
            self.focus = None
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
            self.root.x = -1   # force set_geometry to apply the layout again
            self.root.set_geometry(0, 0, self.w, self.h)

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
        if self.root is None or not self.root.contains(x, y):
            return None
        w = self.root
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

    def set_hover(self, w):
        if w is self.hover:
            return
        old = self.hover
        self.hover = w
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
        ev = Event(x, y)
        if self.grab is not None:
            self.grab.mouse_move(ev)
            return
        target = self.enabled_target(self.widget_at(x, y))
        self.set_hover(target)
        if target is not None:
            target.mouse_move(ev)

    def mouse_press(self, x, y, button):
        self.do_layout()
        ev = Event(x, y)
        ev.button = button
        target = self.enabled_target(self.widget_at(x, y))
        f = target
        while f is not None and not f.focusable:
            f = f.parent
        if f is not None:
            self.set_focus(f)
        self.grab = self.bubble(target, ev, 0)

    def mouse_release(self, x, y, button):
        ev = Event(x, y)
        ev.button = button
        g = self.grab
        self.grab = None
        if g is not None:
            g.mouse_release(ev)
        self.mouse_move(x, y)

    def wheel(self, x, y, delta):
        self.do_layout()
        ev = Event(x, y)
        ev.delta = delta
        self.bubble(self.enabled_target(self.widget_at(x, y)), ev, 1)

    def key_press(self, key, text, mods):
        self.do_layout()
        ev = Event(0, 0)
        ev.key = key
        ev.text = text
        ev.mods = mods
        if self.bubble(self.focus, ev, 2) is not None:
            return
        if key == KEY_TAB:
            self.focus_next((mods & MOD_SHIFT) != 0)

    def focus_chain(self, w, out):
        if not w.visible or not w.enabled:
            return
        if w.focusable:
            out.append(w)
        for c in w.children:
            self.focus_chain(c, out)

    def focus_next(self, backwards):
        chain = []
        if self.root is not None:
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
