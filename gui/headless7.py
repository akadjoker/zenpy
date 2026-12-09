# Forms bound to a record (forms.py): typing, validation messages, batch updates, submit.
# Must print the same in CPython and zen:   python3 gui/headless7.py   and   zen gui/headless7.py

from draw import digest, count_commands
from core import Application, KEY_LEFT, KEY_RIGHT, KEY_UP, KEY_DOWN, KEY_HOME, KEY_END, KEY_ENTER
from core import KEY_BACKSPACE, KEY_SPACE, KEY_TAB, MOD_CTRL
from widgets import BG
from forms import Form, Record, Field, schema, ValidationError, Required, Length, Range, Pattern, Email

step_no = [0]
t_now = [0]
events = []


def clock():
    return t_now[0]


def show(app, what):
    built = app.build_frame()
    step_no[0] += 1
    c = count_commands(app.frame)
    print("%2d %-26s built=%s cmds=%d rects=%d text=%d digest=%s" % (
        step_no[0], what, str(built), len(app.frame), c[2], c[5], digest(app.frame)))


def key(app, k, mods=0):
    return app.key_press(k, "", mods)


def typ(app, s):
    for ch in s:
        app.key_press(ord(ch), ch, 0)


def click(app, w, dx=4, dy=4):
    t_now[0] += 1000
    x = w.x + dx
    y = w.y + dy
    app.mouse_move(x, y)
    app.mouse_press(x, y, 1)
    app.mouse_release(x, y, 1)


def replace_text(app, form, name, text):
    ed = form.editors[name]
    click(app, ed)
    app.key_press(ord("a"), "", MOD_CTRL)
    key(app, KEY_BACKSPACE)
    typ(app, text)


def state(form):
    errs = ", ".join(f"{k}: {v}" for k, v in sorted(form.errors.items()))
    return f"valid={form.was_valid} errors=[{errs}] writes={form.data.writes} pulls={form.pulls}"


def validator_checks():
    cases = [
        (Required(), ["", None, [], "x", 0]),
        (Length(2, 4), ["a", "ab", "abcd", "abcde"]),
        (Range(1, 10, message="out"), [0, 1, 10, 11, 5.5]),
        (Pattern("aa-99"), ["ab-12", "a1-12", "ab_12", "ab-1", "XY-00"]),
        (Email(), ["a@b.c", "a@b", "@b.c", "a@@b.c", "a@b..c", "joe.doe@mail.example.org"]),
    ]
    for v, values in cases:
        res = [v.validate(x) or "ok" for x in values]
        print(f"     {type(v).__name__:<9}{res}")
    fs = schema()
    print("     order: %s" % (", ".join(f.name for f in sorted(fs)),))
    print("     repr: %r" % (sorted(fs)[:2],))
    print("     set: %d unique of %d, name in: %s" % (len(set(fs + fs)), len(fs) * 2, Field("name", "int") in fs))
    labels = {f.name: f.label for f in fs}
    print("     labels: %s" % (", ".join("%s=%s" % (k, v) for k, v in sorted(labels.items())),))
    r = Record(name="Ana", age=30)
    print("     record: %s len=%d has age=%s has x=%s age=%d" % (r, len(r), "age" in r, "x" in r, r["age"]))
    print("     missing: %s" % ("missing" in r,))
    try:
        Field("x", "date")
        Form([Field("x", "date")], Record())
    except ValueError as e:
        print("     ValueError: %s" % e)
    e = ValidationError("age", "too young")
    print("     %s | %s | %s" % (e, e.field, isinstance(e, Exception)))


def main():
    validator_checks()
    app = Application(420, 520)
    app.clock = clock
    rec = Record(name="", email="ana@", postcode="", age=17, plan="pro", volume=50, news=True)
    form = Form(schema(), rec, None)
    form.color = BG
    app.set_root(form)
    form.validity_changed.connect(lambda v: events.append("valid=%s" % v))
    form.submitted.connect(lambda d: events.append("submitted " + ", ".join(f"{k}={d[k]!r}" for k in sorted(d))))
    show(app, "first frame")
    print("     " + state(form))
    print("     record: %s" % rec)

    # type the name: required -> too short -> ok
    replace_text(app, form, "name", "A")
    print("     " + state(form))
    typ(app, "na Lima")
    print("     " + state(form))
    replace_text(app, form, "email", "ana@mail.pt")
    replace_text(app, form, "postcode", "1000-00")
    print("     " + state(form))
    typ(app, "1")
    typ(app, "2")           # max_len 8: refused
    print("     " + state(form) + " postcode=%r" % form.editors["postcode"].text)
    show(app, "typed")

    # age: spin up to 18 by key, then the combo and the slider
    app.set_focus(form.editors["age"])
    key(app, KEY_UP)
    print("     " + state(form))
    combo = form.editors["plan"]
    click(app, combo)
    key(app, KEY_UP)
    key(app, KEY_ENTER)
    slider = form.editors["volume"]
    app.set_focus(slider)
    key(app, KEY_END)
    print("     " + state(form) + " plan=%s volume=%d" % (rec.get("plan"), rec.get("volume")))
    show(app, "combo slider")
    for i in range(20):
        key(app, KEY_LEFT)
    click(app, form.editors["news"])
    print("     " + state(form) + " volume=%d news=%s" % (rec.get("volume"), rec.get("news")))

    # submit by button and by key
    click(app, form.submit_button, 10, 8)
    app.set_focus(form.submit_button)
    key(app, KEY_SPACE)
    print("     events: " + " | ".join(events))
    events.clear()
    show(app, "submitted")

    # batch: change the record behind the widgets' back, push, then edit many widgets quietly
    rec.set("name", "")
    rec.set("age", 150)
    form.push_all()
    print("     " + state(form) + " age widget=%d" % form.editors["age"].value)
    before = form.pulls
    with form.batch() as f:
        f.editors["name"].set_text("Bruno")
        f.editors["age"].set_value(40)
        f.editors["plan"].set_current(0)
        f.editors["volume"].set_value(10)
        inner = f.pulls - before
    print("     " + state(form) + " pulls inside=%d after=%d" % (inner, form.pulls - before))
    print("     record: %s" % rec)
    try:
        with form.batch():
            form.editors["email"].set_text("broken")
            raise RuntimeError("stop")
    except RuntimeError as e:
        print("     batch left by %s: quiet=%d email=%r" % (e, form.quiet, rec.get("email")))
    try:
        form.submit()
    except ValidationError as e:
        print("     refused: %s (field %s)" % (e, e.field))
    show(app, "batch")

    # tab through the whole form and count where focus lands
    app.set_focus(form.editors["name"])
    seen = []
    for i in range(10):
        key(app, KEY_TAB)
        fw = app.focus
        names = [n for n, w in form.editors.items() if w is fw or (fw is not None and fw.parent is w)]
        seen.append(names[0] if names else type(fw).__name__)
    print("     tab: " + " ".join(seen))
    app.resize(300, 700)
    show(app, "resized")
    print("     events: " + " | ".join(events) + " repaints=%d" % app.repaints)


main()
