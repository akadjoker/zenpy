# Date picker and line chart: calendar arithmetic, a month grid with keyboard navigation, and a chart
# with "nice" axis ticks, several series, nearest-point hover and range zoom.

import math
from draw import text_width, line_h
from core import Widget, Signal, KEY_LEFT, KEY_RIGHT, KEY_UP, KEY_DOWN, KEY_PAGE_UP, KEY_PAGE_DOWN
from core import KEY_HOME, KEY_END, KEY_ENTER, MOD_SHIFT
from widgets import TEXT, TEXT_DIM, FIELD, FOCUS, PANEL_BORDER, ACCENT, ACCENT_HI, SEL, ROW_ALT

MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September",
          "October", "November", "December"]
DAYS = ["Mo", "Tu", "We", "Th", "Fr", "Sa", "Su"]
SERIES_COLORS = [0xFF5865F2, 0xFF57F287, 0xFFFEE75C, 0xFFEB459E]


def is_leap(y):
    return y % 4 == 0 and (y % 100 != 0 or y % 400 == 0)


def month_days(y, m):
    if m == 2:
        return 29 if is_leap(y) else 28
    return 30 if m in (4, 6, 9, 11) else 31


def weekday(y, m, d):
    # 0 = Monday (Zeller's congruence, Gregorian)
    if m < 3:
        m += 12
        y -= 1
    k = y % 100
    j = y // 100
    h = (d + (13 * (m + 1)) // 5 + k + k // 4 + j // 4 + 5 * j) % 7
    return (h + 5) % 7


def day_number(y, m, d):
    # days since 0001-01-01 (that day is 0)
    y1 = y - 1
    n = y1 * 365 + y1 // 4 - y1 // 100 + y1 // 400
    for mm in range(1, m):
        n += month_days(y, mm)
    return n + d - 1


def from_day_number(n):
    y = n * 400 // 146097 + 1
    while day_number(y, 1, 1) > n:
        y -= 1
    while day_number(y + 1, 1, 1) <= n:
        y += 1
    m = 1
    while m < 12 and day_number(y, m + 1, 1) <= n:
        m += 1
    return [y, m, n - day_number(y, m, 1) + 1]


def add_days(date, k):
    return from_day_number(day_number(*date) + k)


def add_months(date, k):
    y, m, d = date
    total = y * 12 + (m - 1) + k
    y = total // 12
    m = total % 12 + 1
    return [y, m, min(d, month_days(y, m))]


def iso(date):
    return "%04d-%02d-%02d" % (date[0], date[1], date[2])


class DatePicker(Widget):
    def __init__(self, date, parent=None):
        Widget.__init__(self, parent)
        self.date = list(date)
        self.view = [date[0], date[1]]       # month shown
        self.focusable = True
        self.cell = line_h() + 8
        self.range_start = None              # Shift extends a range from here
        self.date_changed = Signal()
        self.activated = Signal()

    def size_hint(self):
        return [self.cell * 7 + 2, self.cell * 8 + 2]

    def grid_start(self):
        # the Monday on or before the 1st of the shown month
        y, m = self.view
        return add_days([y, m, 1], -weekday(y, m, 1))

    def cells(self):
        start = day_number(*self.grid_start())
        return [from_day_number(start + i) for i in range(42)]

    def set_date(self, date, extend=False):
        if extend and self.range_start is None:
            self.range_start = list(self.date)
        elif not extend:
            self.range_start = None
        if date != self.date:
            self.date = list(date)
            self.view = [date[0], date[1]]
            self.update()
            self.date_changed.emit(iso(date))

    def selected_range(self):
        if self.range_start is None:
            return [self.date, self.date]
        a = self.range_start
        b = self.date
        return [a, b] if day_number(*a) <= day_number(*b) else [b, a]

    def paint(self, p):
        p.rect(self.x, self.y, self.w, self.h, FIELD)
        p.frame(self.x, self.y, self.w, self.h, 1, FOCUS if self.focused else PANEL_BORDER)
        c = self.cell
        title = "%s %d" % (MONTHS[self.view[1] - 1], self.view[0])
        p.text_in(self.x, self.y, self.w, c, TEXT, title, 1)
        for i, name in enumerate(DAYS):
            p.text_in(self.x + 1 + i * c, self.y + c, c, c, TEXT_DIM, name, 1)
        r = self.selected_range()
        lo = day_number(*r[0])
        hi = day_number(*r[1])
        for i, d in enumerate(self.cells()):
            x = self.x + 1 + (i % 7) * c
            y = self.y + 2 * c + (i // 7) * c
            n = day_number(*d)
            if d == self.date:
                p.rect(x, y, c, c, ACCENT)
            elif lo <= n <= hi:
                p.rect(x, y, c, c, SEL)
            elif i % 7 >= 5:
                p.rect(x, y, c, c, ROW_ALT)
            color = TEXT if d[1] == self.view[1] else TEXT_DIM
            p.text_in(x, y, c, c, color, str(d[2]), 1)

    def mouse_press(self, ev):
        if ev.button != 1:
            ev.ignore()
            return
        col = (ev.x - self.x - 1) // self.cell
        row = (ev.y - self.y - 2 * self.cell) // self.cell
        if ev.y < self.y + self.cell:
            # the title: left half goes back a month, right half forward
            k = -1 if ev.x < self.x + self.w // 2 else 1
            self.view = add_months([self.view[0], self.view[1], 1], k)[:2]
            self.update()
            return
        if 0 <= col < 7 and 0 <= row < 6:
            d = self.cells()[row * 7 + col]
            self.set_date(d, (ev.mods & MOD_SHIFT) != 0)
            if ev.clicks == 2:
                self.activated.emit(iso(d))

    def key_press(self, ev):
        k = ev.key
        shift = (ev.mods & MOD_SHIFT) != 0
        moves = {KEY_LEFT: -1, KEY_RIGHT: 1, KEY_UP: -7, KEY_DOWN: 7}
        if k in moves:
            self.set_date(add_days(self.date, moves[k]), shift)
        elif k == KEY_PAGE_UP:
            self.set_date(add_months(self.date, -12 if shift else -1))
        elif k == KEY_PAGE_DOWN:
            self.set_date(add_months(self.date, 12 if shift else 1))
        elif k == KEY_HOME:
            self.set_date([self.date[0], self.date[1], 1], shift)
        elif k == KEY_END:
            self.set_date([self.date[0], self.date[1], month_days(self.date[0], self.date[1])], shift)
        elif k == KEY_ENTER:
            self.activated.emit(iso(self.date))
        else:
            ev.ignore()


def nice_step(span, ticks):
    # 1, 2 or 5 times a power of ten, so about `ticks` steps cover the span
    if span <= 0:
        return 1.0
    raw = span / ticks
    mag = 10 ** math.floor(math.log10(raw))
    for f in [1, 2, 5, 10]:
        if raw <= f * mag:
            return f * mag
    return 10 * mag


def nice_ticks(lo, hi, ticks=5):
    step = nice_step(hi - lo, ticks)
    start = math.floor(lo / step) * step
    out = []
    v = start
    while v <= hi + step * 1e-9:
        if v >= lo - step * 1e-9:
            out.append(round(v, 10))
        v += step
    return out


def tick_label(v, step):
    if step >= 1 and v == int(v):
        return str(int(v))
    digits = max(0, -int(math.floor(math.log10(step))))
    return ("%." + str(digits) + "f") % v


class LineChart(Widget):
    def __init__(self, parent=None):
        Widget.__init__(self, parent)
        self.series = []         # [name, [[x, y], ...]]
        self.x_range = None      # [lo, hi] when zoomed
        self.hover = None        # [series, index]
        self.drag_from = -1
        self.margin = [40, 10, 10, 24]   # left, top, right, bottom
        self.zoomed = Signal()
        self.hovered_point = Signal()

    def size_hint(self):
        return [320, 200]

    def add_series(self, name, points):
        self.series.append([name, sorted(points)])
        self.update()

    def bounds(self):
        xs = [p[0] for s in self.series for p in s[1]]
        if not xs:
            return [0.0, 1.0, 0.0, 1.0]
        x0 = min(xs) if self.x_range is None else self.x_range[0]
        x1 = max(xs) if self.x_range is None else self.x_range[1]
        ys = [p[1] for s in self.series for p in s[1] if x0 <= p[0] <= x1]
        y0 = min(ys, default=0.0)
        y1 = max(ys, default=1.0)
        if y0 == y1:
            y0 -= 1
            y1 += 1
        return [x0, x1, y0, y1]

    def plot_rect(self):
        m = self.margin
        return [self.x + m[0], self.y + m[1], self.w - m[0] - m[2], self.h - m[1] - m[3]]

    def to_px(self, px, py, b, r):
        sx = r[0] + (px - b[0]) * r[2] / (b[1] - b[0])
        sy = r[1] + r[3] - (py - b[2]) * r[3] / (b[3] - b[2])
        return [int(round(sx)), int(round(sy))]

    def paint(self, p):
        p.rect(self.x, self.y, self.w, self.h, FIELD)
        b = self.bounds()
        r = self.plot_rect()
        yt = nice_ticks(b[2], b[3], 4)
        ystep = yt[1] - yt[0] if len(yt) > 1 else 1
        for v in yt:
            q = self.to_px(b[0], v, b, r)
            p.rect(r[0], q[1], r[2], 1, ROW_ALT)
            p.text_in(self.x, q[1] - 8, self.margin[0] - 4, 16, TEXT_DIM, tick_label(v, ystep), 2)
        xt = nice_ticks(b[0], b[1], 5)
        xstep = xt[1] - xt[0] if len(xt) > 1 else 1
        for v in xt:
            q = self.to_px(v, b[2], b, r)
            p.rect(q[0], r[1] + r[3], 1, 4, TEXT_DIM)
            p.text_in(q[0] - 20, r[1] + r[3] + 4, 40, 16, TEXT_DIM, tick_label(v, xstep), 1)
        for si, (name, pts) in enumerate(self.series):
            color = SERIES_COLORS[si % len(SERIES_COLORS)]
            prev = None
            for pt in pts:
                if not (b[0] <= pt[0] <= b[1]):
                    prev = None
                    continue
                q = self.to_px(pt[0], pt[1], b, r)
                if prev is not None:
                    p.line(prev[0], prev[1], q[0], q[1], 2, color)
                prev = q
        if self.hover is not None:
            si, i = self.hover
            pt = self.series[si][1][i]
            q = self.to_px(pt[0], pt[1], b, r)
            p.rect(q[0] - 3, q[1] - 3, 7, 7, ACCENT_HI)
            label = "%s: %g, %g" % (self.series[si][0], pt[0], pt[1])
            p.text(min(q[0] + 6, self.x + self.w - text_width(label) - 2), q[1] - 16, TEXT, label)
        if self.drag_from >= 0:
            p.frame(min(self.drag_from, self.drag_to), r[1], abs(self.drag_to - self.drag_from) + 1, r[3], 1, SEL)

    def nearest(self, sx, sy):
        b = self.bounds()
        r = self.plot_rect()
        best = None
        best_d = 12.0
        for si, (name, pts) in enumerate(self.series):
            for i, pt in enumerate(pts):
                if not (b[0] <= pt[0] <= b[1]):
                    continue
                q = self.to_px(pt[0], pt[1], b, r)
                d = math.sqrt((q[0] - sx) ** 2 + (q[1] - sy) ** 2)
                if d < best_d:
                    best_d = d
                    best = [si, i]
        return best

    def x_at(self, sx):
        b = self.bounds()
        r = self.plot_rect()
        return b[0] + (sx - r[0]) * (b[1] - b[0]) / r[2]

    def mouse_move(self, ev):
        if self.drag_from >= 0:
            self.drag_to = ev.x
            self.update()
            return
        h = self.nearest(ev.x, ev.y)
        if h != self.hover:
            self.hover = h
            self.update()
            if h is not None:
                pt = self.series[h[0]][1][h[1]]
                self.hovered_point.emit(self.series[h[0]][0], pt[0], pt[1])

    def mouse_press(self, ev):
        if ev.button == 3 or ev.clicks == 2:
            self.x_range = None
            self.update()
            self.zoomed.emit(None)
            return
        if ev.button != 1:
            ev.ignore()
            return
        self.drag_from = ev.x
        self.drag_to = ev.x

    def mouse_release(self, ev):
        if self.drag_from < 0:
            return
        a = min(self.drag_from, ev.x)
        b = max(self.drag_from, ev.x)
        self.drag_from = -1
        if b - a >= 5:
            self.x_range = [self.x_at(a), self.x_at(b)]
            self.zoomed.emit([round(v, 3) for v in self.x_range])
        self.update()
