# window.py with menus and a dialog already open, for screenshots (gui_host --script window_shot.py).

import window
from window import gui_resize, gui_mouse_move, gui_mouse_button, gui_wheel, gui_key, gui_frame
from containers import message_box

SHOT = "menu"     # menu | dialog | form


def gui_start(w, h):
    window.gui_start(w, h)
    app = window.app
    d = window.demo
    app.do_layout()
    if SHOT == "form":
        tb = d.tabs
        app.mouse_press(tb.x + tb.tab_w(0) + 5, tb.y + 5, 1)
        app.mouse_release(tb.x + tb.tab_w(0) + 5, tb.y + 5, 1)
        app.build_frame()
        d.combos[2].show_list()
        return
    if SHOT == "dialog":
        d.ask_quit()
        return
    bar = d.bar
    bar.open(0, False)
    f = bar.menus[0]
    f.open_sub(4, False)
    f.set_current(4)
    f.sub.set_current(1)
