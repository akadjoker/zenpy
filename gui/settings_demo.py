# The settings window used by headless.py (tests) and window.py (on screen).

from layout import VBox, HBox, GridLayout
from widgets import Panel, Label, Button, CheckBox, Slider, ProgressBar, LineEdit, ListView, BG

log = []


def note(s):
    log.append(s)


class Settings:
    def __init__(self, app, set_root=True):
        self.app = app
        root = Panel(None, BG, 0)
        box = VBox(8, 10)

        self.title = Label("Settings", None, 1)
        box.add(self.title)

        grid = GridLayout(6, 0)
        grid.set_col_stretch(1, 1)
        grid.add(Label("Name"), 0, 0)
        self.name = LineEdit("player one")
        self.name.placeholder = "your name"
        grid.add(self.name, 0, 1, 1, 2)
        grid.add(Label("Volume"), 1, 0)
        self.volume = Slider(0, 100, 40)
        grid.add(self.volume, 1, 1)
        self.vol_label = Label("40")
        self.vol_label.min_w = 32
        grid.add(self.vol_label, 1, 2)
        grid.add(Label("Level"), 2, 0)
        self.bar = ProgressBar(0, 100, 40)
        grid.add(self.bar, 2, 1, 1, 2)
        holder = Panel(None, BG, 0)
        holder.set_layout(grid)
        box.add(holder)

        self.full = CheckBox("Fullscreen")
        box.add(self.full)

        items = []
        for i in range(1000):
            items.append("mode %d: %dx%d" % (i, 320 + i * 8, 200 + i * 5))
        self.modes = ListView(items)
        box.add(self.modes, 1)

        buttons = HBox(8, 0)
        buttons.add_stretch()
        self.ok = Button("OK")
        self.cancel = Button("Cancel")
        buttons.add(self.ok)
        buttons.add(self.cancel)
        row = Panel(None, BG, 0)
        row.set_layout(buttons)
        box.add(row)

        root.set_layout(box)
        self.root = root
        if set_root:
            app.set_root(root)

        self.volume.value_changed.connect(self.on_volume)
        self.full.toggled.connect(lambda on: note("fullscreen " + str(on)))
        self.modes.current_changed.connect(lambda i: note("mode " + str(i)))
        self.modes.activated.connect(lambda i: note("activate " + items[i]))
        self.name.text_changed.connect(lambda t: note("name '" + t + "'"))
        self.name.return_pressed.connect(lambda: note("return"))
        self.ok.clicked.connect(self.on_ok)
        self.cancel.clicked.connect(lambda: note("cancel"))

    def on_volume(self, v):
        self.vol_label.set_text(str(v))
        self.bar.set_value(v)
        note("volume " + str(v))

    def on_ok(self):
        note("ok name=%s volume=%d full=%s mode=%d" % (self.name.text, self.volume.value, str(self.full.checked),
                                                       self.modes.current))
