# Entry point for gui/host (gui_host): wires the host's input to the Application and
# hands each new frame to the host's drawing calls. host_* are natives of gui/host/host.cpp.

import draw
from draw import CMD_CLIP, CMD_RECT, CMD_FRAME, CMD_LINE, CMD_TEXT, CMD_GRADIENT
from core import Application, KEY_ESCAPE
from app_demo import Demo
from settings_demo import log

app = None
demo = None


def present(dl):
    host_begin()
    i = 0
    n = len(dl)
    while i < n:
        op = dl[i]
        if op == CMD_RECT:
            host_rect(dl[i + 1], dl[i + 2], dl[i + 3], dl[i + 4], dl[i + 5])
            i += 6
        elif op == CMD_TEXT:
            host_text(dl[i + 1], dl[i + 2], dl[i + 3], dl[i + 4])
            i += 5
        elif op == CMD_FRAME:
            host_frame(dl[i + 1], dl[i + 2], dl[i + 3], dl[i + 4], dl[i + 5], dl[i + 6])
            i += 7
        elif op == CMD_GRADIENT:
            host_gradient(dl[i + 1], dl[i + 2], dl[i + 3], dl[i + 4], dl[i + 5], dl[i + 6])
            i += 7
        elif op == CMD_CLIP:
            host_clip(dl[i + 1], dl[i + 2], dl[i + 3], dl[i + 4])
            i += 5
        elif op == CMD_LINE:
            host_line(dl[i + 1], dl[i + 2], dl[i + 3], dl[i + 4], dl[i + 5], dl[i + 6])
            i += 7
        else:
            print("bad command %d at %d" % (op, i))
            host_quit()
            return


def gui_start(w, h):
    global app, demo
    draw.set_metrics(host_text_w("M"), host_text_h())
    draw.set_measure(host_text_w)
    app = Application(w, h)
    app.clock = host_time_ms
    app.clip_get = host_clip_get
    app.clip_set = host_clip_set
    demo = Demo(app)
    host_title("zenpy gui")


def gui_resize(w, h):
    app.resize(w, h)


def gui_mouse_move(x, y):
    app.mouse_move(x, y)


def gui_mouse_button(x, y, button, down, mods=0):
    if down:
        app.mouse_press(x, y, button, mods)
    else:
        app.mouse_release(x, y, button)


def gui_wheel(x, y, delta):
    app.wheel(x, y, delta)


def gui_key(key, text, mods):
    if not app.key_press(key, text, mods) and key == KEY_ESCAPE:
        host_quit()


def gui_frame():
    for s in log:
        print(s)
    log.clear()
    if demo.quitting:
        host_quit()
        return
    wait = app.tick()
    if app.build_frame():
        present(app.frame)
    host_wake_in(wait)
