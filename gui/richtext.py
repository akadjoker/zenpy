# Rich text: a small markdown subset parsed into blocks of styled runs, laid out with word wrap,
# with clickable links, drag selection (plain text out) and find with highlights.
#
#   # / ## / ### headings, paragraphs, "- " bullets, "1. " numbered items, "> " quotes,
#   ``` code blocks (no wrap), **bold**, *italic*, `code`, [text](url), \* escapes

from draw import text_width, line_h, char_w
from core import Widget, Signal, KEY_UP, KEY_DOWN, KEY_HOME, KEY_END, KEY_PAGE_UP, KEY_PAGE_DOWN, MOD_CTRL
from widgets import TEXT, TEXT_DIM, FIELD, FOCUS, PANEL_BORDER, ACCENT, ACCENT_HI, SEL

LINK = 0xFF00A8FC
CODE_BG = 0xFF1A1B1E
FIND_BG = 0xFF8A6D00

# style bits
BOLD = 1
ITALIC = 2
CODE = 4
LINKED = 8


def style_width(text, style):
    # bold text is a bit wider, code is monospaced at the font's char width
    if style & CODE:
        return len(text) * char_w()
    w = text_width(text)
    if style & BOLD:
        w += len(text) // 4
    return w


def parse_inline(src):
    # -> [[text, style, url], ...] with neighbouring runs of the same style joined
    runs = []
    buf = []
    style = 0
    i = 0
    n = len(src)

    def flush():
        nonlocal buf
        if buf:
            text = "".join(buf)
            if runs and runs[-1][1] == style and runs[-1][2] == "":
                runs[-1][0] += text
            else:
                runs.append([text, style, ""])
            buf = []

    while i < n:
        ch = src[i]
        if ch == "\\" and i + 1 < n:
            buf.append(src[i + 1])
            i += 2
        elif src[i:i + 2] == "**" and not style & CODE:
            flush()
            style ^= BOLD
            i += 2
        elif ch == "*" and not style & CODE:
            flush()
            style ^= ITALIC
            i += 1
        elif ch == "`":
            flush()
            style ^= CODE
            i += 1
        elif ch == "[" and not style & CODE:
            close = src.find("](", i)
            end = src.find(")", close + 2) if close >= 0 else -1
            if close < 0 or end < 0:
                buf.append(ch)
                i += 1
                continue
            flush()
            runs.append([src[i + 1:close], style | LINKED, src[close + 2:end]])
            i = end + 1
        else:
            buf.append(ch)
            i += 1
    flush()
    return runs


class Block:
    def __init__(self, kind, runs, level=0, marker=""):
        self.kind = kind          # "h", "p", "item", "quote", "code"
        self.runs = runs
        self.level = level        # heading level, list depth
        self.marker = marker      # "-" or "3."
        self.lines = []           # laid out: [[y, [[x, text, style, url, start_char], ...]], ...]

    def plain(self):
        return "".join(r[0] for r in self.runs)


def parse(text):
    blocks = []
    para = []
    in_code = False
    code = []

    def end_para():
        if para:
            blocks.append(Block("p", parse_inline(" ".join(para))))
            para.clear()

    for raw in text.split("\n"):
        line = raw.rstrip()
        if line.startswith("```"):
            if in_code:
                blocks.append(Block("code", [["\n".join(code), CODE, ""]]))
                code = []
            else:
                end_para()
            in_code = not in_code
            continue
        if in_code:
            code.append(raw)
            continue
        stripped = line.lstrip()
        indent = (len(line) - len(stripped)) // 2
        if stripped == "":
            end_para()
        elif stripped.startswith("#"):
            end_para()
            level = len(stripped) - len(stripped.lstrip("#"))
            blocks.append(Block("h", parse_inline(stripped[level:].strip()), min(level, 3)))
        elif stripped.startswith("- ") or stripped.startswith("* "):
            end_para()
            blocks.append(Block("item", parse_inline(stripped[2:]), indent, "-"))
        elif stripped[0].isdigit() and ". " in stripped[:5] and stripped.split(".", 1)[0].isdigit():
            end_para()
            num, _, rest = stripped.partition(". ")
            blocks.append(Block("item", parse_inline(rest), indent, num + "."))
        elif stripped.startswith(">"):
            end_para()
            blocks.append(Block("quote", parse_inline(stripped[1:].strip())))
        else:
            para.append(stripped)
    end_para()
    if in_code and code:
        blocks.append(Block("code", [["\n".join(code), CODE, ""]]))
    return blocks


def split_words(text):
    # words with the spaces after them, so joining them gives the text back
    out = []
    i = 0
    n = len(text)
    while i < n:
        j = i
        while j < n and text[j] != " ":
            j += 1
        while j < n and text[j] == " ":
            j += 1
        out.append(text[i:j])
        i = j
    return out


def wrap_runs(runs, width, first_x):
    # -> lines, each a list of [x, text, style, url, start]; start counts chars into the block's plain text
    lines = []
    cur = []
    x = first_x
    pos = 0
    for text, style, url in runs:
        for word in split_words(text):
            w = style_width(word.rstrip(" "), style)
            if x + w > width and cur:
                lines.append(cur)
                cur = []
                x = first_x
            # a word longer than the line is cut by characters
            while style_width(word.rstrip(" "), style) > width - first_x and len(word) > 1:
                k = len(word) - 1
                while k > 1 and style_width(word[:k], style) > width - first_x:
                    k -= 1
                cur.append([x, word[:k], style, url, pos])
                pos += k
                lines.append(cur)
                cur = []
                x = first_x
                word = word[k:]
            cur.append([x, word, style, url, pos])
            x += style_width(word, style)
            pos += len(word)
    if cur:
        lines.append(cur)
    return lines


class RichView(Widget):
    def __init__(self, text="", parent=None):
        Widget.__init__(self, parent)
        self.focusable = True
        self.blocks = []
        self.height = 0           # laid out height
        self.top = 0              # scroll in pixels
        self.laid_w = -1
        self.sel = None           # [block, char, block, char]
        self.drag = False
        self.found = []           # [[block, start, end], ...]
        self.hover_url = ""
        self.link_clicked = Signal()
        self.set_markdown(text)

    def set_markdown(self, text):
        self.blocks = parse(text)
        self.laid_w = -1
        self.sel = None
        self.found = []
        self.layout_text()
        self.update()

    def size_hint(self):
        return [300, 200]

    def resized(self):
        self.layout_text()

    def layout_text(self):
        width = self.w - 16
        if width <= 0 or width == self.laid_w:
            return
        self.laid_w = width
        y = 4
        lh = line_h() + 2
        for b in self.blocks:
            if b.kind == "h":
                y += 4
            if b.kind == "code":
                b.lines = []
                for k, ln in enumerate(b.runs[0][0].split("\n")):
                    start = sum(len(t) + 1 for t in b.runs[0][0].split("\n")[:k])
                    b.lines.append([y, [[12, ln, CODE, "", start]]])
                    y += lh
            else:
                first = 0
                if b.kind == "item":
                    first = 14 + b.level * 16 + style_width(b.marker + " ", 0)
                elif b.kind == "quote":
                    first = 12
                b.lines = []
                for ln in wrap_runs(b.runs, width, first):
                    b.lines.append([y, ln])
                    y += lh + (4 if b.kind == "h" and b.level == 1 else 0)
            y += 6
        self.height = y
        self.top = max(0, min(self.top, self.height - self.h))

    def max_top(self):
        return max(0, self.height - self.h)

    def scroll_to(self, top):
        top = max(0, min(self.max_top(), top))
        if top != self.top:
            self.top = top
            self.update()

    def in_sel(self, bi, start, end):
        # [a, b] of the chars of [start, end) inside the selection, or None
        if self.sel is None:
            return None
        s = self.sel
        a = [s[0], s[1]]
        b = [s[2], s[3]]
        if b < a:
            a, b = b, a
        lo = start if bi > a[0] else max(start, a[1]) if bi == a[0] else None
        hi = end if bi < b[0] else min(end, b[1]) if bi == b[0] else None
        if lo is None or hi is None or lo >= hi:
            return None
        return [lo, hi]

    def paint(self, p):
        p.rect(self.x, self.y, self.w, self.h, FIELD)
        p.frame(self.x, self.y, self.w, self.h, 1, FOCUS if self.focused else PANEL_BORDER)
        lh = line_h() + 2
        for bi, b in enumerate(self.blocks):
            for y, pieces in b.lines:
                sy = self.y + y - self.top
                if sy + lh < self.y or sy > self.y + self.h:
                    continue
                if b.kind == "quote":
                    p.rect(self.x + 6, sy, 3, lh, ACCENT)
                if b.kind == "code":
                    p.rect(self.x + 8, sy, self.w - 16, lh, CODE_BG)
                if b.kind == "item" and pieces is b.lines[0][1]:
                    p.text(self.x + 8 + 14 + b.level * 16, sy, TEXT_DIM, b.marker)
                for x, text, style, url, start in pieces:
                    sx = self.x + 8 + x
                    for f in self.found:
                        if f[0] == bi and f[1] < start + len(text) and f[2] > start:
                            a = max(f[1], start) - start
                            e = min(f[2], start + len(text)) - start
                            p.rect(sx + style_width(text[:a], style), sy, style_width(text[a:e], style), lh, FIND_BG)
                    r = self.in_sel(bi, start, start + len(text))
                    if r is not None:
                        a = r[0] - start
                        e = r[1] - start
                        p.rect(sx + style_width(text[:a], style), sy, style_width(text[a:e], style), lh, SEL)
                    color = LINK if style & LINKED else (ACCENT_HI if b.kind == "h" else TEXT)
                    p.text(sx, sy, color, text)
                    if style & LINKED and url == self.hover_url:
                        p.rect(sx, sy + lh - 2, style_width(text.rstrip(" "), style), 1, LINK)
        if self.height > self.h:
            th = max(12, self.h * self.h // self.height)
            ty = self.y + (self.h - th) * self.top // max(1, self.max_top())
            p.rect(self.x + self.w - 6, ty, 4, th, TEXT_DIM)

    def hit(self, px, py):
        # [block, char, url] at a point; the nearest line when between them
        lh = line_h() + 2
        wy = py - self.y + self.top
        best = None
        best_d = 1 << 30
        for bi, b in enumerate(self.blocks):
            for y, pieces in b.lines:
                d = 0 if y <= wy < y + lh else min(abs(wy - y), abs(wy - (y + lh - 1)))
                if d < best_d:
                    best_d = d
                    best = [bi, y, pieces]
        if best is None:
            return [0, 0, ""]
        bi, y, pieces = best
        wx = px - self.x - 8
        for x, text, style, url, start in pieces:
            w = style_width(text, style)
            if wx < x + w:
                k = 0
                while k < len(text) and x + style_width(text[:k + 1], style) - style_width(text[k], style) // 2 <= wx:
                    k += 1
                return [bi, start + k, url]
        last = pieces[-1] if pieces else [0, "", 0, "", 0]
        return [bi, last[4] + len(last[1]), ""]

    def selected_text(self):
        if self.sel is None:
            return ""
        out = []
        for bi, b in enumerate(self.blocks):
            plain = b.plain()
            r = self.in_sel(bi, 0, len(plain))
            if r is not None:
                out.append(plain[r[0]:r[1]])
        return "\n".join(out)

    def find(self, word):
        # every match, case-insensitive; scrolls to the first
        self.found = []
        if word == "":
            self.update()
            return 0
        low = word.lower()
        for bi, b in enumerate(self.blocks):
            text = b.plain().lower()
            i = text.find(low)
            while i >= 0:
                self.found.append([bi, i, i + len(low)])
                i = text.find(low, i + 1)
        if self.found:
            f = self.found[0]
            for y, pieces in self.blocks[f[0]].lines:
                if any(pc[4] <= f[1] < pc[4] + len(pc[1]) for pc in pieces):
                    self.scroll_to(y - self.h // 3)
                    break
        self.update()
        return len(self.found)

    def mouse_press(self, ev):
        if ev.button != 1:
            ev.ignore()
            return
        h = self.hit(ev.x, ev.y)
        if h[2] != "":
            self.link_clicked.emit(h[2])
            return
        self.sel = [h[0], h[1], h[0], h[1]]
        self.drag = True
        self.update()

    def mouse_move(self, ev):
        if self.drag:
            h = self.hit(ev.x, ev.y)
            self.sel[2] = h[0]
            self.sel[3] = h[1]
            self.update()
            return
        url = self.hit(ev.x, ev.y)[2]
        if url != self.hover_url:
            self.hover_url = url
            self.update()

    def mouse_release(self, ev):
        self.drag = False
        if self.sel is not None and self.sel[0] == self.sel[2] and self.sel[1] == self.sel[3]:
            self.sel = None
        self.update()

    def wheel(self, ev):
        self.scroll_to(self.top - ev.delta * 3 * (line_h() + 2))

    def key_press(self, ev):
        k = ev.key
        lh = line_h() + 2
        if k == KEY_DOWN:
            self.scroll_to(self.top + lh)
        elif k == KEY_UP:
            self.scroll_to(self.top - lh)
        elif k == KEY_PAGE_DOWN:
            self.scroll_to(self.top + self.h - lh)
        elif k == KEY_PAGE_UP:
            self.scroll_to(self.top - self.h + lh)
        elif k == KEY_HOME:
            self.scroll_to(0)
        elif k == KEY_END:
            self.scroll_to(self.max_top())
        elif (ev.mods & MOD_CTRL) != 0 and k == ord("c"):
            self.app.set_clipboard_text(self.selected_text())
        else:
            ev.ignore()
