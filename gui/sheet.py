# A small spreadsheet: the model (cells, formulas, dependencies) and the SheetView widget.
#
# Formulas: =A1+B2*2, =SUM(A1:A5), MIN, MAX, AVG, COUNT, IF(c, a, b), ABS, ROUND(x, n), LEN,
# comparisons (= <> < <= > >=), & joins text, unary minus, parentheses, $A$1 absolute refs.
# Errors are values: #DIV/0!, #REF!, #NAME?, #VALUE!, #CYCLE!, #PARSE!.

from draw import text_width, line_h, char_w
from core import Widget, Signal, KEY_ENTER, KEY_LEFT, KEY_RIGHT, KEY_UP, KEY_DOWN, KEY_TAB
from core import KEY_HOME, KEY_END, KEY_ESCAPE, KEY_DELETE, KEY_BACKSPACE, KEY_F1, MOD_SHIFT, MOD_CTRL
from widgets import LineEdit, UndoStack, TEXT, TEXT_DIM, PANEL, PANEL_BORDER, FIELD, FOCUS, SEL, ACCENT
from widgets import BTN_TOP, BTN_BOTTOM, ROW_ALT

ERR_COLOR = 0xFFF23F43


class SheetError(Exception):
    def __init__(self, code, detail=""):
        Exception.__init__(self, code)
        self.code = code
        self.detail = detail


class ParseError(SheetError):
    def __init__(self, detail):
        SheetError.__init__(self, "#PARSE!", detail)


def col_name(c):
    # 0 -> A, 25 -> Z, 26 -> AA
    s = ""
    c += 1
    while c > 0:
        c, r = divmod(c - 1, 26)
        s = chr(65 + r) + s
    return s


def col_index(s):
    n = 0
    for ch in s:
        n = n * 26 + (ord(ch) - 64)
    return n - 1


def cell_name(r, c):
    return "%s%d" % (col_name(c), r + 1)


def parse_ref(s):
    # "B12" or "$B$12" -> [row, col, abs_row, abs_col]; None when it is not a reference
    i = 0
    abs_c = False
    abs_r = False
    if i < len(s) and s[i] == "$":
        abs_c = True
        i += 1
    j = i
    while j < len(s) and "A" <= s[j] <= "Z":
        j += 1
    if j == i or j - i > 3:
        return None
    letters = s[i:j]
    if j < len(s) and s[j] == "$":
        abs_r = True
        j += 1
    digits = s[j:]
    if not digits.isdigit() or digits[0] == "0":
        return None
    return [int(digits) - 1, col_index(letters), abs_r, abs_c]


def ref_text(ref):
    return "%s%s%s%d" % ("$" if ref[3] else "", col_name(ref[1]), "$" if ref[2] else "", ref[0] + 1)


# --- lexer ------------------------------------------------------------------

OPS2 = ["<=", ">=", "<>"]
OPS1 = "+-*/^&=<>(),:"


def tokenize(src):
    toks = []
    i = 0
    n = len(src)
    while i < n:
        ch = src[i]
        if ch == " ":
            i += 1
        elif ch.isdigit() or (ch == "." and i + 1 < n and src[i + 1].isdigit()):
            j = i
            while j < n and (src[j].isdigit() or src[j] == "."):
                j += 1
            text = src[i:j]
            if text.count(".") > 1:
                raise ParseError("number " + text)
            toks.append(["num", float(text) if "." in text else int(text)])
            i = j
        elif ch == '"':
            j = src.find('"', i + 1)
            if j < 0:
                raise ParseError("unterminated text")
            toks.append(["str", src[i + 1:j]])
            i = j + 1
        elif ch.isalpha() or ch == "$":
            j = i
            while j < n and (src[j].isalnum() or src[j] == "$" or src[j] == "_"):
                j += 1
            word = src[i:j].upper()
            ref = parse_ref(word)
            if ref is not None:
                toks.append(["ref", ref])
            else:
                toks.append(["name", word])
            i = j
        elif src[i:i + 2] in OPS2:
            toks.append(["op", src[i:i + 2]])
            i += 2
        elif ch in OPS1:
            toks.append(["op", ch])
            i += 1
        else:
            raise ParseError("character %r" % ch)
    toks.append(["end", None])
    return toks


# --- parser: tokens -> tree ---------------------------------------------------
# nodes: ["num", v] ["str", s] ["ref", ref] ["range", a, b] ["neg", x] ["bin", op, a, b] ["call", name, args]

PREC = {"=": 1, "<>": 1, "<": 1, "<=": 1, ">": 1, ">=": 1, "&": 2, "+": 3, "-": 3, "*": 4, "/": 4, "^": 5}


class Parser:
    def __init__(self, toks):
        self.toks = toks
        self.pos = 0

    def peek(self):
        return self.toks[self.pos]

    def take(self):
        t = self.toks[self.pos]
        self.pos += 1
        return t

    def expect(self, op):
        t = self.take()
        if t[0] != "op" or t[1] != op:
            raise ParseError("expected %s, got %s" % (op, t[1]))

    def parse(self):
        node = self.expr(0)
        if self.peek()[0] != "end":
            raise ParseError("extra %s" % (self.peek()[1],))
        return node

    def expr(self, min_prec):
        left = self.unary()
        while True:
            t = self.peek()
            if t[0] != "op" or t[1] not in PREC:
                return left
            p = PREC[t[1]]
            if p < min_prec:
                return left
            self.take()
            # ^ is right associative, the rest left
            right = self.expr(p if t[1] == "^" else p + 1)
            left = ["bin", t[1], left, right]

    def unary(self):
        t = self.peek()
        if t[0] == "op" and t[1] == "-":
            self.take()
            return ["neg", self.unary()]
        if t[0] == "op" and t[1] == "+":
            self.take()
            return self.unary()
        return self.primary()

    def primary(self):
        t = self.take()
        kind = t[0]
        if kind == "num" or kind == "str":
            return [kind, t[1]]
        if kind == "ref":
            if self.peek()[0] == "op" and self.peek()[1] == ":":
                self.take()
                b = self.take()
                if b[0] != "ref":
                    raise ParseError("range end")
                return ["range", t[1], b[1]]
            return ["ref", t[1]]
        if kind == "name":
            if self.peek()[0] == "op" and self.peek()[1] == "(":
                self.take()
                args = []
                if not (self.peek()[0] == "op" and self.peek()[1] == ")"):
                    args.append(self.expr(0))
                    while self.peek()[0] == "op" and self.peek()[1] == ",":
                        self.take()
                        args.append(self.expr(0))
                self.expect(")")
                return ["call", t[1], args]
            if t[1] == "TRUE" or t[1] == "FALSE":
                return ["num", 1 if t[1] == "TRUE" else 0]
            raise SheetError("#NAME?", t[1])
        if kind == "op" and t[1] == "(":
            node = self.expr(0)
            self.expect(")")
            return node
        raise ParseError("unexpected %s" % (t[1],))


def refs_of(node, out):
    # every cell a tree reads, as [row, col]
    kind = node[0]
    if kind == "ref":
        out.append([node[1][0], node[1][1]])
    elif kind == "range":
        a = node[1]
        b = node[2]
        for r in range(min(a[0], b[0]), max(a[0], b[0]) + 1):
            for c in range(min(a[1], b[1]), max(a[1], b[1]) + 1):
                out.append([r, c])
    elif kind == "neg":
        refs_of(node[1], out)
    elif kind == "bin":
        refs_of(node[2], out)
        refs_of(node[3], out)
    elif kind == "call":
        for a in node[2]:
            refs_of(a, out)
    return out


def shift_formula(src, dr, dc):
    # the formula copied dr rows and dc columns away: relative refs move, $ parts stay.
    # Text in quotes is kept as it is; a ref pushed off the sheet becomes #REF!.
    out = []
    i = 0
    n = len(src)
    while i < n:
        ch = src[i]
        if ch == '"':
            j = src.find('"', i + 1)
            j = n - 1 if j < 0 else j
            out.append(src[i:j + 1])
            i = j + 1
        elif ch.isalpha() or ch == "$":
            j = i
            while j < n and (src[j].isalnum() or src[j] == "$" or src[j] == "_"):
                j += 1
            word = src[i:j]
            ref = parse_ref(word.upper())
            if ref is None:
                out.append(word)
            else:
                r = ref[0] if ref[2] else ref[0] + dr
                c = ref[1] if ref[3] else ref[1] + dc
                if r < 0 or c < 0:
                    out.append("#REF!")
                else:
                    out.append(ref_text([r, c, ref[2], ref[3]]))
            i = j
        else:
            out.append(ch)
            i += 1
    return "".join(out)


# --- values -----------------------------------------------------------------

def is_error(v):
    return isinstance(v, str) and len(v) > 1 and v[0] == "#" and v[-1] in "!?"


def to_number(v):
    if isinstance(v, bool):
        return 1 if v else 0
    if isinstance(v, int) or isinstance(v, float):
        return v
    if v is None or v == "":
        return 0
    if is_error(v):
        raise SheetError(v)
    try:
        return float(v) if "." in v else int(v)
    except ValueError:
        raise SheetError("#VALUE!", v)


def to_text(v):
    if v is None:
        return ""
    if isinstance(v, float):
        if v == int(v) and abs(v) < 1e15:
            return str(int(v))
        return "%.10g" % v
    return str(v)


def compare(op, a, b):
    if isinstance(a, str) and isinstance(b, str):
        a = a.lower()
        b = b.lower()
    elif isinstance(a, str) or isinstance(b, str):
        a = to_text(a)
        b = to_text(b)
    if op == "=":
        return a == b
    if op == "<>":
        return a != b
    if op == "<":
        return a < b
    if op == "<=":
        return a <= b
    if op == ">":
        return a > b
    return a >= b


class Cell:
    def __init__(self, src):
        self.src = src
        self.tree = None
        self.value = None
        self.reads = []          # cells the formula reads
        self.error = ""


class Sheet:
    def __init__(self, rows, cols):
        self.rows = rows
        self.cols = cols
        self.cells = {}          # (r, c) key r * 1000 + c -> Cell
        self.readers = {}        # key -> set of keys whose formulas read it
        self.evals = 0
        self.changed = Signal()

    def key(self, r, c):
        return r * 1000 + c

    def src(self, r, c):
        cell = self.cells.get(self.key(r, c))
        return cell.src if cell is not None else ""

    def value(self, r, c):
        cell = self.cells.get(self.key(r, c))
        return cell.value if cell is not None else None

    def set(self, r, c, src):
        k = self.key(r, c)
        old = self.cells.get(k)
        if old is not None:
            for rk in old.reads:
                s = self.readers.get(rk)
                if s is not None:
                    s.discard(k)
        if src == "":
            if k in self.cells:
                del self.cells[k]
        else:
            cell = Cell(src)
            self.cells[k] = cell
            if src.startswith("="):
                try:
                    cell.tree = Parser(tokenize(src[1:])).parse()
                except SheetError as e:
                    cell.error = e.code
                    cell.tree = None
                if cell.tree is not None:
                    cell.reads = [self.key(p[0], p[1]) for p in refs_of(cell.tree, [])]
                    for rk in cell.reads:
                        if rk not in self.readers:
                            self.readers[rk] = set()
                        self.readers[rk].add(k)
        self.recalc_from(k)
        self.changed.emit(cell_name(r, c))

    def recalc_from(self, k):
        # the cell and everything that reads it, each after the cells it reads (topological order);
        # cells on a cycle get #CYCLE!
        order = []
        state = {}
        cyclic = set()

        def visit(key, path):
            st = state.get(key, 0)
            if st == 2:
                return
            if st == 1:
                start = path.index(key)
                for p in path[start:]:
                    cyclic.add(p)
                return
            state[key] = 1
            path.append(key)
            for rk in sorted(self.readers.get(key, set())):
                visit(rk, path)
            path.pop()
            state[key] = 2
            order.append(key)

        visit(k, [])
        order.reverse()
        for key in order:
            cell = self.cells.get(key)
            if cell is None:
                continue
            if key in cyclic:
                cell.value = "#CYCLE!"
            else:
                self.evaluate(cell)

    def evaluate(self, cell):
        self.evals += 1
        if not cell.src.startswith("="):
            s = cell.src
            try:
                cell.value = float(s) if "." in s else int(s)
            except ValueError:
                cell.value = s
            return
        if cell.tree is None:
            cell.value = cell.error
            return
        try:
            cell.value = self.eval_node(cell.tree)
        except SheetError as e:
            cell.value = e.code
        except ZeroDivisionError:
            cell.value = "#DIV/0!"
        except OverflowError:
            cell.value = "#NUM!"

    def cell_value(self, ref):
        if ref[0] >= self.rows or ref[1] >= self.cols:
            raise SheetError("#REF!")
        v = self.value(ref[0], ref[1])
        if is_error(v):
            raise SheetError(v)
        return v

    def range_values(self, a, b):
        out = []
        for r in range(min(a[0], b[0]), max(a[0], b[0]) + 1):
            for c in range(min(a[1], b[1]), max(a[1], b[1]) + 1):
                out.append(self.cell_value([r, c]))
        return out

    def eval_node(self, node):
        kind = node[0]
        if kind == "num" or kind == "str":
            return node[1]
        if kind == "ref":
            v = self.cell_value(node[1])
            return 0 if v is None else v
        if kind == "range":
            raise SheetError("#VALUE!", "range outside a function")
        if kind == "neg":
            return -to_number(self.eval_node(node[1]))
        if kind == "bin":
            op = node[1]
            a = self.eval_node(node[2])
            b = self.eval_node(node[3])
            if op == "&":
                return to_text(a) + to_text(b)
            if op in ("=", "<>", "<", "<=", ">", ">="):
                return 1 if compare(op, a, b) else 0
            x = to_number(a)
            y = to_number(b)
            if op == "+":
                return x + y
            if op == "-":
                return x - y
            if op == "*":
                return x * y
            if op == "/":
                if y == 0:
                    raise ZeroDivisionError("cell")
                q = x / y
                return int(q) if q == int(q) else q
            return x ** y
        return self.call(node[1], node[2])

    def args_values(self, args):
        vals = []
        for a in args:
            if a[0] == "range":
                vals.extend(self.range_values(a[1], a[2]))
            else:
                vals.append(self.eval_node(a))
        return vals

    def call(self, name, args):
        if name == "IF":
            if len(args) < 2 or len(args) > 3:
                raise SheetError("#VALUE!", "IF takes 2 or 3")
            if to_number(self.eval_node(args[0])) != 0:
                return self.eval_node(args[1])
            return self.eval_node(args[2]) if len(args) == 3 else 0
        vals = self.args_values(args)
        if name == "LEN":
            return len(to_text(vals[0]))
        if name == "UPPER":
            return to_text(vals[0]).upper()
        if name == "CONCAT":
            return "".join(to_text(v) for v in vals)
        nums = [to_number(v) for v in vals if v is not None and not (isinstance(v, str) and v == "")]
        if name == "SUM":
            return sum(nums)
        if name == "COUNT":
            return len([v for v in vals if isinstance(v, (int, float))])
        if name == "MIN":
            return min(nums) if nums else 0
        if name == "MAX":
            return max(nums) if nums else 0
        if name == "AVG" or name == "AVERAGE":
            if not nums:
                raise ZeroDivisionError("avg")
            return sum(nums) / len(nums)
        if name == "ABS":
            return abs(nums[0])
        if name == "ROUND":
            digits = int(nums[1]) if len(nums) > 1 else 0
            return round(nums[0], digits)
        raise SheetError("#NAME?", name)

    def dump(self):
        out = []
        for k in sorted(self.cells):
            r, c = divmod(k, 1000)
            out.append("%s=%s" % (cell_name(r, c), to_text(self.cells[k].value)))
        return " ".join(out)


# --- view -------------------------------------------------------------------

class SheetView(Widget):
    # Grid with row/column headers; the current cell edits in a LineEdit over it (Enter or typing
    # starts, Enter commits and moves down, Escape cancels). Ctrl+C/Ctrl+V copy a block with its
    # formulas shifted; Ctrl+Z undoes a commit, a paste or a delete.
    def __init__(self, sheet, parent=None):
        Widget.__init__(self, parent)
        self.sheet = sheet
        self.focusable = True
        self.col_w = 64
        self.row_h = line_h() + 6
        self.head_w = 32
        self.cur = [0, 0]
        self.anchor = [0, 0]     # other corner of the selected block
        self.top = 0
        self.left = 0
        self.editing = False
        self.editor = LineEdit("", self)
        self.editor.set_visible(False)
        self.editor.return_pressed.connect(self.commit)
        self.undo_stack = UndoStack()
        self.copied = None       # [rows, cols, [[src]], from_r, from_c]
        self.current_changed = Signal()
        sheet.changed.connect(self.sheet_changed)

    def sheet_changed(self, name):
        self.update()

    def size_hint(self):
        return [self.head_w + self.col_w * 6, self.row_h * 12]

    def vis_rows(self):
        return max(1, (self.h - self.row_h) // self.row_h)

    def vis_cols(self):
        return max(1, (self.w - self.head_w) // self.col_w)

    def block(self):
        r0 = min(self.cur[0], self.anchor[0])
        r1 = max(self.cur[0], self.anchor[0])
        c0 = min(self.cur[1], self.anchor[1])
        c1 = max(self.cur[1], self.anchor[1])
        return [r0, c0, r1, c1]

    def cell_rect(self, r, c):
        return [self.x + self.head_w + (c - self.left) * self.col_w,
                self.y + self.row_h + (r - self.top) * self.row_h, self.col_w, self.row_h]

    def paint(self, p):
        p.rect(self.x, self.y, self.w, self.h, FIELD)
        nr = self.vis_rows()
        nc = self.vis_cols()
        b = self.block()
        for j in range(nc):
            c = self.left + j
            x = self.x + self.head_w + j * self.col_w
            p.gradient(x, self.y, self.col_w, self.row_h, BTN_TOP, BTN_BOTTOM)
            p.text_in(x, self.y, self.col_w, self.row_h, TEXT, col_name(c), 1)
        for i in range(nr):
            r = self.top + i
            y = self.y + self.row_h + i * self.row_h
            p.gradient(self.x, y, self.head_w, self.row_h, BTN_TOP, BTN_BOTTOM)
            p.text_in(self.x, y, self.head_w - 4, self.row_h, TEXT, str(r + 1), 2)
            for j in range(nc):
                c = self.left + j
                x = self.x + self.head_w + j * self.col_w
                if b[0] <= r <= b[2] and b[1] <= c <= b[3]:
                    p.rect(x, y, self.col_w, self.row_h, SEL)
                p.frame(x, y, self.col_w + 1, self.row_h + 1, 1, PANEL_BORDER)
                v = self.sheet.value(r, c)
                if v is None:
                    continue
                t = to_text(v)
                color = ERR_COLOR if is_error(v) else TEXT
                align = 0 if isinstance(v, str) else 2
                p.text_in(x + 3, y, self.col_w - 6, self.row_h, color, t, align)
        rc = self.cell_rect(self.cur[0], self.cur[1])
        p.frame(rc[0], rc[1], rc[2] + 1, rc[3] + 1, 2, FOCUS if self.focused else ACCENT)

    def scroll_into_view(self):
        r = self.cur[0]
        c = self.cur[1]
        if r < self.top:
            self.top = r
        elif r >= self.top + self.vis_rows():
            self.top = r - self.vis_rows() + 1
        if c < self.left:
            self.left = c
        elif c >= self.left + self.vis_cols():
            self.left = c - self.vis_cols() + 1

    def move_to(self, r, c, extend=False):
        r = max(0, min(self.sheet.rows - 1, r))
        c = max(0, min(self.sheet.cols - 1, c))
        if self.editing:
            self.commit_edit(False)
        self.cur = [r, c]
        if not extend:
            self.anchor = [r, c]
        self.scroll_into_view()
        self.update()
        self.current_changed.emit(cell_name(r, c))

    def start_edit(self, text):
        rc = self.cell_rect(self.cur[0], self.cur[1])
        self.editing = True
        self.editor.set_visible(True)
        self.editor.set_geometry(rc[0], rc[1], rc[2] + 1, rc[3] + 1)
        self.editor.set_text(text)
        self.app.set_focus(self.editor)

    def put(self, cells):
        # cells: [[r, c, src], ...]; one undo step
        before = [[r, c, self.sheet.src(r, c)] for r, c, s in cells]
        self.undo_stack.push(before, "")
        for r, c, s in cells:
            self.sheet.set(r, c, s)

    def commit_edit(self, move_down):
        text = self.editor.text
        self.editing = False
        self.editor.set_visible(False)
        self.app.set_focus(self)
        if text != self.sheet.src(self.cur[0], self.cur[1]):
            self.put([[self.cur[0], self.cur[1], text]])
        if move_down:
            self.move_to(self.cur[0] + 1, self.cur[1])

    def commit(self):
        self.commit_edit(True)

    def cancel_edit(self):
        self.editing = False
        self.editor.set_visible(False)
        self.app.set_focus(self)

    def undo(self):
        if not self.undo_stack.done:
            return False
        state = self.undo_stack.done.pop()
        redo = [[r, c, self.sheet.src(r, c)] for r, c, s in state]
        self.undo_stack.undone.append(redo)
        for r, c, s in state:
            self.sheet.set(r, c, s)
        return True

    def redo(self):
        if not self.undo_stack.undone:
            return False
        state = self.undo_stack.undone.pop()
        self.undo_stack.done.append([[r, c, self.sheet.src(r, c)] for r, c, s in state])
        for r, c, s in state:
            self.sheet.set(r, c, s)
        return True

    def copy(self):
        b = self.block()
        grid = []
        for r in range(b[0], b[2] + 1):
            grid.append([self.sheet.src(r, c) for c in range(b[1], b[3] + 1)])
        self.copied = [b[2] - b[0] + 1, b[3] - b[1] + 1, grid, b[0], b[1]]
        lines = ["\t".join(row) for row in grid]
        self.app.set_clipboard_text("\n".join(lines))

    def paste(self):
        if self.copied is None:
            return
        nr, nc, grid, fr, fc = self.copied
        dr = self.cur[0] - fr
        dc = self.cur[1] - fc
        cells = []
        for i, row in enumerate(grid):
            for j, src in enumerate(row):
                r = self.cur[0] + i
                c = self.cur[1] + j
                if r >= self.sheet.rows or c >= self.sheet.cols:
                    continue
                if src.startswith("="):
                    src = "=" + shift_formula(src[1:], dr, dc)
                cells.append([r, c, src])
        self.put(cells)
        self.anchor = [self.cur[0] + nr - 1, self.cur[1] + nc - 1]
        self.update()

    def delete_block(self):
        b = self.block()
        cells = []
        for r in range(b[0], b[2] + 1):
            for c in range(b[1], b[3] + 1):
                if self.sheet.src(r, c) != "":
                    cells.append([r, c, ""])
        if cells:
            self.put(cells)

    def mouse_press(self, ev):
        if ev.button != 1:
            ev.ignore()
            return
        c = self.left + (ev.x - self.x - self.head_w) // self.col_w
        r = self.top + (ev.y - self.y - self.row_h) // self.row_h
        if ev.x < self.x + self.head_w or ev.y < self.y + self.row_h:
            return
        self.move_to(r, c, (ev.mods & MOD_SHIFT) != 0)
        if ev.clicks == 2:
            self.start_edit(self.sheet.src(r, c))

    def key_press(self, ev):
        k = ev.key
        shift = (ev.mods & MOD_SHIFT) != 0
        ctrl = (ev.mods & MOD_CTRL) != 0
        r = self.cur[0]
        c = self.cur[1]
        if self.editing:
            if k == KEY_ESCAPE:
                self.cancel_edit()
            elif k == KEY_TAB:
                self.commit_edit(False)
                self.move_to(r, c + 1)
            else:
                ev.ignore()
            return
        if ctrl and k == ord("c"):
            self.copy()
        elif ctrl and k == ord("v"):
            self.paste()
        elif ctrl and k == ord("z"):
            self.undo()
        elif ctrl and k == ord("y"):
            self.redo()
        elif k == KEY_UP:
            self.move_to(r - 1, c, shift)
        elif k == KEY_DOWN:
            self.move_to(r + 1, c, shift)
        elif k == KEY_LEFT:
            self.move_to(r, c - 1, shift)
        elif k == KEY_RIGHT or k == KEY_TAB:
            self.move_to(r, c + 1, shift)
        elif k == KEY_HOME:
            self.move_to(r, 0, shift)
        elif k == KEY_ENTER:
            self.start_edit(self.sheet.src(r, c))
        elif k == KEY_DELETE or k == KEY_BACKSPACE:
            self.delete_block()
        elif len(ev.text) > 0 and not ctrl:
            self.start_edit("")
            self.editor.key_press(ev)
        else:
            ev.ignore()
