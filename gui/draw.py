# Display list and painter.
#
# A frame is one flat list the host walks: an opcode followed by its fields.
# Coordinates are absolute window pixels (ints); colors are 0xAARRGGBB.
#
#   CMD_CLIP      x y w h            scissor for the commands that follow
#   CMD_RECT      x y w h color      filled rectangle
#   CMD_FRAME     x y w h t color    rectangle outline, t pixels thick
#   CMD_LINE      x0 y0 x1 y1 t color
#   CMD_TEXT      x y color text     text's top-left corner at x, y
#   CMD_GRADIENT  x y w h top bottom vertical two-color gradient
#
# Text metrics are a fixed-width font (the host's bitmap font). The host sets the
# real cell size with set_metrics() before building widgets.

CMD_CLIP = 1
CMD_RECT = 2
CMD_FRAME = 3
CMD_LINE = 4
CMD_TEXT = 5
CMD_GRADIENT = 6

CMD_SIZE = [0, 5, 6, 7, 7, 5, 7]   # opcode + fields, per opcode
CMD_NAMES = ["?", "clip", "rect", "frame", "line", "text", "gradient"]

metrics = [8, 16]   # char width, line height
measure = [None]    # host function text -> pixel width; None = fixed-width cells


def set_metrics(char_w, line_h):
    metrics[0] = char_w
    metrics[1] = line_h


def set_measure(fn):
    measure[0] = fn


def char_w():
    return metrics[0]


def line_h():
    return metrics[1]


def text_width(s):
    m = measure[0]
    if m is None:
        return len(s) * metrics[0]
    return m(s)


def fit_chars(s, start, width):
    # How many chars of s from start fit in width pixels.
    m = measure[0]
    if m is None:
        return max(0, min(len(s) - start, width // metrics[0]))
    lo = 0
    hi = len(s) - start
    while lo < hi:
        mid = (lo + hi + 1) // 2
        if m(s[start:start + mid]) <= width:
            lo = mid
        else:
            hi = mid - 1
    return lo


def elide(s, width):
    # Longest prefix of s that fits in width, with ".." when cut.
    if text_width(s) <= width:
        return s
    n = fit_chars(s, 0, width - text_width(".."))
    if n <= 0:
        return ""
    return s[:n] + ".."


class Painter:
    def __init__(self, out):
        self.out = out

    def rect(self, x, y, w, h, color):
        if w > 0 and h > 0:
            self.out += [CMD_RECT, x, y, w, h, color]

    def frame(self, x, y, w, h, t, color):
        if w > 0 and h > 0:
            self.out += [CMD_FRAME, x, y, w, h, t, color]

    def line(self, x0, y0, x1, y1, t, color):
        self.out += [CMD_LINE, x0, y0, x1, y1, t, color]

    def text(self, x, y, color, s):
        if len(s) > 0:
            self.out += [CMD_TEXT, x, y, color, s]

    def gradient(self, x, y, w, h, top, bottom):
        if w > 0 and h > 0:
            self.out += [CMD_GRADIENT, x, y, w, h, top, bottom]

    def text_in(self, x, y, w, h, color, s, align):
        # align: 0 left, 1 center, 2 right; vertically centered.
        s = elide(s, w)
        tw = text_width(s)
        if align == 1:
            tx = x + (w - tw) // 2
        elif align == 2:
            tx = x + w - tw
        else:
            tx = x
        self.text(tx, y + (h - metrics[1]) // 2, color, s)


def translate_cmds(dl, dx, dy):
    # Shift every coordinate of a command list in place.
    i = 0
    n = len(dl)
    while i < n:
        op = dl[i]
        dl[i + 1] += dx
        dl[i + 2] += dy
        if op == CMD_LINE:
            dl[i + 3] += dx
            dl[i + 4] += dy
        i += CMD_SIZE[op]


def digest(dl):
    # FNV-1a over the commands, so a frame can be compared between runs and interpreters.
    h = 2166136261
    i = 0
    n = len(dl)
    while i < n:
        v = dl[i]
        if isinstance(v, str):
            for ch in v:
                h = ((h ^ ord(ch)) * 16777619) & 0xFFFFFFFF
            h = ((h ^ 0xFF) * 16777619) & 0xFFFFFFFF
        else:
            h = ((h ^ (v & 0xFFFFFFFF)) * 16777619) & 0xFFFFFFFF
        i += 1
    return "%08x" % h


def count_commands(dl):
    counts = [0, 0, 0, 0, 0, 0, 0]
    i = 0
    n = len(dl)
    while i < n:
        op = dl[i]
        counts[op] += 1
        i += CMD_SIZE[op]
    return counts


def dump(dl):
    # One line per command, for debugging.
    lines = []
    i = 0
    n = len(dl)
    while i < n:
        op = dl[i]
        size = CMD_SIZE[op]
        parts = [CMD_NAMES[op]]
        for j in range(1, size):
            v = dl[i + j]
            if isinstance(v, str):
                parts.append('"' + v + '"')
            elif v > 0xFFFFFF:
                parts.append("%08x" % v)
            else:
                parts.append(str(v))
        lines.append(" ".join(parts))
        i += size
    return lines
