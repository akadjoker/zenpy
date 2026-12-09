# Forms bound to data: a schema of fields builds the widgets, a Binder keeps widgets and a record in
# step both ways, validators are callable objects, errors show under each field.

from draw import text_width, line_h
from core import Widget, Signal
from layout import GridLayout, VBox, HBox
from widgets import Panel, Label, LineEdit, CheckBox, Slider, Button, TEXT_DIM
from menus import ComboBox
from views import SpinBox

ERR = 0xFFF23F43


class ValidationError(Exception):
    def __init__(self, field, message):
        super().__init__("%s: %s" % (field, message))
        self.field = field
        self.message = message


class Validator:
    def __init__(self, message=""):
        self.message = message

    def validate(self, value):
        if not self.ok(value):
            return self.message or self.default_message()
        return ""

    def ok(self, value):
        return True

    def default_message(self):
        return "invalid"


class Required(Validator):
    def ok(self, value):
        return value is not None and value != "" and value != []

    def default_message(self):
        return "required"


class Length(Validator):
    def __init__(self, lo=0, hi=1000, message=""):
        super().__init__(message)
        self.lo = lo
        self.hi = hi

    def ok(self, value):
        return self.lo <= len(value) <= self.hi

    def default_message(self):
        return f"{self.lo} to {self.hi} characters"


class Range(Validator):
    def __init__(self, lo, hi, **kw):
        super().__init__(kw.get("message", ""))
        self.lo = lo
        self.hi = hi

    def ok(self, value):
        return self.lo <= value <= self.hi

    def default_message(self):
        return f"between {self.lo} and {self.hi}"


class Pattern(Validator):
    # a tiny pattern: a = letter, 9 = digit, anything else must match itself
    def __init__(self, pattern, message=""):
        super().__init__(message)
        self.pattern = pattern

    def ok(self, value):
        if len(value) != len(self.pattern):
            return False
        for p, ch in zip(self.pattern, value):
            if p == "a" and not ch.isalpha():
                return False
            if p == "9" and not ch.isdigit():
                return False
            if p not in "a9" and p != ch:
                return False
        return True

    def default_message(self):
        return "format " + self.pattern


class Email(Validator):
    def ok(self, value):
        if value.count("@") != 1:
            return False
        user, _, host = value.partition("@")
        parts = host.split(".")
        return len(user) > 0 and len(parts) >= 2 and all(len(p) > 0 for p in parts)

    def default_message(self):
        return "not an e-mail"


class Field:
    # kind: "text", "int", "bool", "choice", "slider"
    def __init__(self, name, kind, label=None, *validators, **opts):
        self.name = name
        self.kind = kind
        self.label = label if label is not None else name.replace("_", " ").capitalize()
        self.validators = list(validators)
        self.opts = opts
        self.order = opts.get("order", 0)

    def __lt__(self, other):
        if self.order != other.order:
            return self.order < other.order
        return self.name < other.name

    def __eq__(self, other):
        return isinstance(other, Field) and self.name == other.name

    def __hash__(self):
        return hash(self.name)

    def __repr__(self):
        return f"Field({self.name!r}, {self.kind!r})"

    def check(self, value):
        msgs = [m for m in [v.validate(value) for v in self.validators] if m]
        return msgs[0] if msgs else ""


class Record:
    # a plain object whose attributes are the fields; changes are counted
    def __init__(self, **values):
        self.values = dict(values)
        self.writes = 0

    def get(self, name):
        return self.values.get(name)

    def set(self, name, value):
        if self.values.get(name) != value:
            self.values[name] = value
            self.writes += 1

    def __getitem__(self, name):
        return self.values[name]

    def __contains__(self, name):
        return name in self.values

    def __iter__(self):
        return iter(sorted(self.values))

    def __len__(self):
        return len(self.values)

    def __str__(self):
        return ", ".join(f"{k}={self.values[k]!r}" for k in self)


class Batch:
    # with form.batch(): ... - signals from the widgets are ignored inside, the form syncs once at the end
    def __init__(self, form):
        self.form = form

    def __enter__(self):
        self.form.quiet += 1
        return self.form

    def __exit__(self, kind, value, tb):
        self.form.quiet -= 1
        if self.form.quiet == 0:
            self.form.pull_all()
        return False


class Form(Panel):
    def __init__(self, fields, data, parent=None):
        Panel.__init__(self, parent)
        self.fields = sorted(fields)
        self.data = data
        self.editors = {}
        self.errors = {}
        self.error_labels = {}
        self.quiet = 0
        self.pulls = 0
        self.submitted = Signal()
        self.validity_changed = Signal()
        self.was_valid = None
        grid = GridLayout(4, 8)
        for row, f in enumerate(self.fields):
            grid.add(Label(f.label + ":"), row * 2, 0)
            ed = self.make_editor(f)
            self.editors[f.name] = ed
            grid.add(ed, row * 2, 1)
            el = Label("", None, 0, ERR)
            el.set_visible(False)
            self.error_labels[f.name] = el
            grid.add(el, row * 2 + 1, 1)
        grid.set_col_stretch(1, 1)
        self.submit_button = Button("Submit")
        self.submit_button.clicked.connect(self.submit)
        grid.add(self.submit_button, len(self.fields) * 2, 1)
        self.set_layout(grid)
        self.push_all()

    def make_editor(self, f):
        o = f.opts
        if f.kind == "text":
            ed = LineEdit("")
            ed.max_len = o.get("max_len", 256)
            ed.text_changed.connect(self.slot(f.name))
        elif f.kind == "int":
            ed = SpinBox(o.get("lo", 0), o.get("hi", 100), o.get("lo", 0))
            ed.value_changed.connect(self.slot(f.name))
        elif f.kind == "bool":
            ed = CheckBox(o.get("text", ""))
            ed.toggled.connect(self.slot(f.name))
        elif f.kind == "choice":
            ed = ComboBox(o["choices"])
            ed.current_changed.connect(self.slot(f.name))
        elif f.kind == "slider":
            ed = Slider(o.get("lo", 0), o.get("hi", 100), o.get("lo", 0))
            ed.value_changed.connect(self.slot(f.name))
        else:
            raise ValueError(f"unknown kind {f.kind}")
        return ed

    def slot(self, name):
        return lambda *args: self.pull(name)

    def batch(self):
        return Batch(self)

    def widget_value(self, f):
        ed = self.editors[f.name]
        k = f.kind
        if k == "text":
            return ed.text
        if k == "int":
            return ed.value
        if k == "bool":
            return ed.checked
        if k == "choice":
            return ed.items[ed.current] if ed.current >= 0 else None
        return ed.value

    def set_widget(self, f, v):
        ed = self.editors[f.name]
        k = f.kind
        if k == "text":
            if ed.text != (v or ""):
                ed.set_text(v or "")
        elif k == "int" or k == "slider":
            ed.set_value(v if v is not None else ed.lo)
        elif k == "bool":
            ed.set_checked(bool(v))
        elif k == "choice":
            ed.set_current(ed.items.index(v) if v in ed.items else 0)

    def field(self, name):
        for f in self.fields:
            if f.name == name:
                return f
        raise KeyError(name)

    def push_all(self):
        # record -> widgets
        self.quiet += 1
        try:
            for f in self.fields:
                self.set_widget(f, self.data.get(f.name))
        finally:
            self.quiet -= 1
        self.validate()

    def pull(self, name):
        # widget -> data, for one field
        if self.quiet > 0:
            return
        f = self.field(name)
        self.pulls += 1
        self.data.set(name, self.widget_value(f))
        self.validate_field(f)
        self.check_validity()

    def pull_all(self):
        for f in self.fields:
            self.pulls += 1
            self.data.set(f.name, self.widget_value(f))
        self.validate()

    def validate_field(self, f):
        msg = f.check(self.data.get(f.name))
        el = self.error_labels[f.name]
        if msg:
            self.errors[f.name] = msg
        elif f.name in self.errors:
            del self.errors[f.name]
        el.set_text(msg)
        el.set_visible(bool(msg))

    def validate(self):
        for f in self.fields:
            self.validate_field(f)
        self.check_validity()
        return not self.errors

    def check_validity(self):
        valid = len(self.errors) == 0
        self.submit_button.set_enabled(valid)
        if valid != self.was_valid:
            self.was_valid = valid
            self.validity_changed.emit(valid)

    def submit(self):
        if not self.validate():
            first = min(self.errors, key=lambda n: self.fields.index(self.field(n)))
            raise ValidationError(first, self.errors[first])
        self.submitted.emit({f.name: self.data.get(f.name) for f in self.fields})


def schema():
    return [
        Field("email", "text", "E-mail", Required(), Email(), order=1),
        Field("name", "text", None, Required(), Length(2, 20), order=0),
        Field("postcode", "text", "Post code", Pattern("9999-999"), order=2, max_len=8),
        Field("age", "int", None, Range(18, 99, message="adults only"), lo=0, hi=120, order=3),
        Field("plan", "choice", None, choices=["free", "basic", "pro"], order=4),
        Field("volume", "slider", None, Range(0, 80), order=5, hi=100),
        Field("news", "bool", "Newsletter", text="send me news", order=5),
    ]
