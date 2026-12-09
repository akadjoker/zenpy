# Box and grid layouts. A layout places widgets inside a rectangle from their size
# hints: every item gets its hint along the main axis, the extra space goes to the
# items with stretch > 0 in proportion, and a shortage shrinks items down to their
# minimum. Across the main axis items fill the space (up to their maximum).


def distribute(hints, mins, stretches, avail):
    # Sizes along one axis. hints, mins and stretches are per item.
    n = len(hints)
    sizes = list(hints)
    total = 0
    for v in hints:
        total += v
    extra = avail - total
    if extra > 0:
        st = 0
        last = -1
        for i in range(n):
            if stretches[i] > 0:
                st += stretches[i]
                last = i
        if st > 0:
            given = 0
            for i in range(n):
                if stretches[i] > 0:
                    add = extra * stretches[i] // st
                    sizes[i] += add
                    given += add
            sizes[last] += extra - given
    elif extra < 0:
        room = 0
        for i in range(n):
            room += hints[i] - mins[i]
        need = -extra
        if room > 0:
            cut_total = min(need, room)
            taken = 0
            for i in range(n):
                cut = (hints[i] - mins[i]) * cut_total // room
                sizes[i] -= cut
                taken += cut
            i = n - 1
            while taken < cut_total and i >= 0:
                if sizes[i] > mins[i]:
                    sizes[i] -= 1
                    taken += 1
                else:
                    i -= 1
    return sizes


class Spacer:
    # An empty item: fixed size, or stretch to eat space.
    def __init__(self, size, stretch):
        self.size = size
        self.stretch = stretch
        self.visible = True
        self.min_w = 0
        self.min_h = 0

    def hint(self):
        return [self.size, self.size]

    def set_geometry(self, x, y, w, h):
        pass


class BoxLayout:
    def __init__(self, horizontal, spacing=6, margin=6):
        self.horizontal = horizontal
        self.spacing = spacing
        self.margin = margin
        self.items = []

    def add(self, w, stretch=-1):
        if stretch >= 0:
            w.stretch = stretch
        self.items.append(w)
        return w

    def add_stretch(self, stretch=1):
        self.items.append(Spacer(0, stretch))

    def add_spacing(self, size):
        self.items.append(Spacer(size, 0))

    def widgets(self):
        out = []
        for it in self.items:
            if not isinstance(it, Spacer):
                out.append(it)
        return out

    def visible_items(self):
        out = []
        for it in self.items:
            if it.visible:
                out.append(it)
        return out

    def size_hint(self):
        main = 0
        cross = 0
        items = self.visible_items()
        for it in items:
            h = it.hint()
            if self.horizontal:
                main += h[0]
                cross = max(cross, h[1])
            else:
                main += h[1]
                cross = max(cross, h[0])
        if len(items) > 1:
            main += self.spacing * (len(items) - 1)
        main += 2 * self.margin
        cross += 2 * self.margin
        if self.horizontal:
            return [main, cross]
        return [cross, main]

    def apply(self, x, y, w, h):
        items = self.visible_items()
        n = len(items)
        if n == 0:
            return
        m = self.margin
        hints = []
        mins = []
        stretches = []
        crosses = []
        for it in items:
            hh = it.hint()
            if self.horizontal:
                hints.append(hh[0])
                mins.append(it.min_w)
                crosses.append(hh[1])
            else:
                hints.append(hh[1])
                mins.append(it.min_h)
                crosses.append(hh[0])
            stretches.append(it.stretch)
        if self.horizontal:
            avail = w - 2 * m - self.spacing * (n - 1)
            cross_avail = h - 2 * m
        else:
            avail = h - 2 * m - self.spacing * (n - 1)
            cross_avail = w - 2 * m
        sizes = distribute(hints, mins, stretches, avail)
        pos = (x if self.horizontal else y) + m
        for i in range(n):
            it = items[i]
            if isinstance(it, Spacer):
                pos += sizes[i] + self.spacing
                continue
            if self.horizontal:
                ch = min(cross_avail, it.max_h)
                cy = y + m + (cross_avail - ch) // 2
                it.set_geometry(pos, cy, sizes[i], ch)
            else:
                cw = min(cross_avail, it.max_w)
                it.set_geometry(x + m, pos, cw, sizes[i])
            pos += sizes[i] + self.spacing


def HBox(spacing=6, margin=6):
    return BoxLayout(True, spacing, margin)


def VBox(spacing=6, margin=6):
    return BoxLayout(False, spacing, margin)


class GridLayout:
    def __init__(self, spacing=6, margin=6):
        self.spacing = spacing
        self.margin = margin
        self.cells = []        # [widget, row, col, rowspan, colspan]
        self.rows = 0
        self.cols = 0
        self.col_stretch = []
        self.row_stretch = []

    def add(self, w, row, col, rowspan=1, colspan=1):
        self.cells.append([w, row, col, rowspan, colspan])
        self.rows = max(self.rows, row + rowspan)
        self.cols = max(self.cols, col + colspan)
        while len(self.col_stretch) < self.cols:
            self.col_stretch.append(0)
        while len(self.row_stretch) < self.rows:
            self.row_stretch.append(0)
        return w

    def set_col_stretch(self, col, s):
        while len(self.col_stretch) <= col:
            self.col_stretch.append(0)
        self.col_stretch[col] = s

    def set_row_stretch(self, row, s):
        while len(self.row_stretch) <= row:
            self.row_stretch.append(0)
        self.row_stretch[row] = s

    def widgets(self):
        out = []
        for c in self.cells:
            out.append(c[0])
        return out

    def tracks(self):
        # Column widths and row heights from single-span cells, then spans widen the last track they cover.
        cw = [0] * self.cols
        rh = [0] * self.rows
        cmin = [0] * self.cols
        rmin = [0] * self.rows
        for c in self.cells:
            w = c[0]
            if not w.visible:
                continue
            h = w.hint()
            if c[4] == 1:
                cw[c[2]] = max(cw[c[2]], h[0])
                cmin[c[2]] = max(cmin[c[2]], w.min_w)
            if c[3] == 1:
                rh[c[1]] = max(rh[c[1]], h[1])
                rmin[c[1]] = max(rmin[c[1]], w.min_h)
        for c in self.cells:
            w = c[0]
            if not w.visible:
                continue
            h = w.hint()
            if c[4] > 1:
                have = self.spacing * (c[4] - 1)
                for k in range(c[2], c[2] + c[4]):
                    have += cw[k]
                if h[0] > have:
                    cw[c[2] + c[4] - 1] += h[0] - have
            if c[3] > 1:
                have = self.spacing * (c[3] - 1)
                for k in range(c[1], c[1] + c[3]):
                    have += rh[k]
                if h[1] > have:
                    rh[c[1] + c[3] - 1] += h[1] - have
        return [cw, rh, cmin, rmin]

    def size_hint(self):
        t = self.tracks()
        w = 2 * self.margin + self.spacing * max(0, self.cols - 1)
        h = 2 * self.margin + self.spacing * max(0, self.rows - 1)
        for v in t[0]:
            w += v
        for v in t[1]:
            h += v
        return [w, h]

    def apply(self, x, y, w, h):
        if self.cols == 0:
            return
        t = self.tracks()
        m = self.margin
        cws = distribute(t[0], t[2], self.col_stretch, w - 2 * m - self.spacing * (self.cols - 1))
        rhs = distribute(t[1], t[3], self.row_stretch, h - 2 * m - self.spacing * (self.rows - 1))
        xs = [x + m]
        for i in range(1, self.cols):
            xs.append(xs[i - 1] + cws[i - 1] + self.spacing)
        ys = [y + m]
        for i in range(1, self.rows):
            ys.append(ys[i - 1] + rhs[i - 1] + self.spacing)
        for c in self.cells:
            wd = c[0]
            if not wd.visible:
                continue
            r = c[1]
            col = c[2]
            cell_w = xs[col + c[4] - 1] + cws[col + c[4] - 1] - xs[col]
            cell_h = ys[r + c[3] - 1] + rhs[r + c[3] - 1] - ys[r]
            ww = min(cell_w, wd.max_w)
            hh = min(cell_h, wd.max_h)
            wd.set_geometry(xs[col], ys[r] + (cell_h - hh) // 2, ww, hh)
