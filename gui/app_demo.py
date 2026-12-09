# A main window with everything: menu bar with submenus and shortcuts, tabs, the settings
# page, a scroll area with a long form, combo boxes, message boxes, a text editor and tooltips. Used by headless2.py
# (tests) and window.py (on screen).

from layout import VBox, HBox, GridLayout
from widgets import Panel, Label, Button, CheckBox, LineEdit, ListView, Slider, BG, PANEL, TEXT_DIM
from menus import MenuBar, ComboBox
from containers import ScrollArea, TabWidget, message_box
from textedit import TextEdit
from settings_demo import Settings, log

FORM_ROWS = 60


def note(s):
    log.append(s)


class Demo:
    def __init__(self, app):
        self.app = app
        self.quitting = False
        root = Panel(None, BG, 0)
        box = VBox(0, 0)

        bar = MenuBar()
        self.bar = bar
        f = bar.add_menu("File")
        f.add_action("New", "Ctrl+N", lambda: self.status_text("new file"))
        f.add_action("Open...", "Ctrl+O", lambda: self.status_text("open"))
        self.save = f.add_action("Save", "Ctrl+S", lambda: self.status_text("saved"))
        f.add_separator()
        recent = f.add_menu("Recent")
        for name in ["notes.txt", "todo.md", "level1.map"]:
            recent.add_action(name, "", make_open(self, name))
        f.add_separator()
        f.add_action("Quit", "Ctrl+Q", self.ask_quit)
        e = bar.add_menu("Edit")
        e.add_action("Undo", "Ctrl+Z", lambda: self.status_text("undo"))
        redo = e.add_action("Redo", "Ctrl+Y", lambda: self.status_text("redo"))
        redo.enabled = False
        e.add_separator()
        e.add_action("Preferences...", "", lambda: self.tabs.set_current(0))
        v = bar.add_menu("View")
        self.grid_act = v.add_action("Show grid", "Ctrl+G")
        self.grid_act.checkable = True
        self.grid_act.triggered.connect(lambda: self.status_text("grid " + str(self.grid_act.checked)))
        self.wrap_act = v.add_action("Word wrap")
        self.wrap_act.checkable = True
        self.wrap_act.checked = True
        h = bar.add_menu("Help")
        h.add_action("About", "F1", self.about)
        bar.install_shortcuts(app)
        for m in bar.menus:
            m.triggered.connect(lambda a: note("menu " + a.text))
        box.add(bar)

        self.tabs = TabWidget()
        self.settings = Settings(app, False)
        self.tabs.add_tab(self.settings.root, "Settings")
        self.tabs.add_tab(self.make_form(), "Form")
        self.log_view = ListView([])
        self.tabs.add_tab(self.log_view, "Log")
        self.notes = TextEdit("Notes\n\nSelect with Shift+arrows or the mouse; double click a word,\n"
                              "triple click a line. Ctrl+A, Ctrl+C, Ctrl+X, Ctrl+V.\n")
        self.notes.tooltip = "Plain text, no wrapping"
        self.tabs.add_tab(self.notes, "Notes")
        self.settings.ok.tooltip = "Apply the settings"
        self.settings.full.tooltip = "Use the whole screen"
        self.tabs.current_changed.connect(lambda i: note("tab " + str(i)))
        pad = Panel(None, BG, 0)
        pl = VBox(0, 6)
        pl.add(self.tabs, 1)
        pad.set_layout(pl)
        box.add(pad, 1)

        self.status = Label("ready", None, 0, TEXT_DIM)
        sp = Panel(None, PANEL, 0)
        sl = HBox(0, 2)
        sl.add_spacing(6)
        sl.add(self.status, 1)
        sp.set_layout(sl)
        box.add(sp)

        root.set_layout(box)
        self.root = root
        app.set_root(root)

    def make_form(self):
        self.scroll = ScrollArea()
        form = Panel(None, PANEL, 0)
        g = GridLayout(6, 8)
        g.set_col_stretch(1, 1)
        self.fields = []
        self.combos = []
        kinds = ["sword", "shield", "potion", "scroll", "key"]
        for r in range(FORM_ROWS):
            g.add(Label("item %d" % r), r, 0)
            ed = LineEdit("thing %d" % r)
            g.add(ed, r, 1)
            cb = ComboBox(kinds)
            cb.current = r % len(kinds)
            cb.current_changed.connect(make_kind(r, kinds))
            g.add(cb, r, 2)
            g.add(CheckBox("ok", None, r % 3 == 0), r, 3)
            self.fields.append(ed)
            self.combos.append(cb)
        form.set_layout(g)
        self.form = form
        self.scroll.set_widget(form)
        return self.scroll

    def status_text(self, s):
        self.status.set_text(s)
        note("status " + s)
        self.log_view.items.append(s)
        self.log_view.update()

    def about(self):
        message_box(self.app, "About", "zenpy gui: widgets in pure zenpy", ["Close"],
                    lambda r: note("about closed " + str(r)))

    def ask_quit(self):
        message_box(self.app, "Quit", "Leave without saving?", ["Quit", "Cancel"], self.quit_answer)

    def quit_answer(self, r):
        note("quit answer " + str(r))
        if r == 0:
            self.quitting = True


def make_open(demo, name):
    return lambda: demo.status_text("open " + name)


def make_kind(r, kinds):
    return lambda i: note("row %d kind %s" % (r, kinds[i]))
