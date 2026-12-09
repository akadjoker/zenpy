# Builds a settings window, drives it with scripted input and prints the state and the
# digest of every frame. The same file runs in CPython and in zen; the output must match.
#
#   python3 gui/headless.py   and   zen gui/headless.py

from draw import digest, count_commands
from settings_demo import Settings, log
from core import Application, KEY_TAB, KEY_ENTER, KEY_DOWN, KEY_END, KEY_LEFT, KEY_BACKSPACE, KEY_SPACE, MOD_SHIFT

def center(w):
    return [w.x + w.w // 2, w.y + w.h // 2]


def click(app, w):
    c = center(w)
    app.mouse_move(c[0], c[1])
    app.mouse_press(c[0], c[1], 1)
    app.mouse_release(c[0], c[1], 1)


def type_text(app, s):
    for ch in s:
        app.key_press(ord(ch), ch, 0)


def geo(w):
    return "%d,%d %dx%d" % (w.x, w.y, w.w, w.h)


step_no = [0]


def show(app, what):
    built = app.build_frame()
    step_no[0] += 1
    c = count_commands(app.frame)
    focus = "-" if app.focus is None else type(app.focus).__name__
    print("%2d %-22s built=%s cmds=%d rects=%d text=%d repaints=%d focus=%s digest=%s" % (
        step_no[0], what, str(built), len(app.frame), c[2], c[5], app.repaints, focus, digest(app.frame)))
    for s in log:
        print("     " + s)
    log.clear()


def main():
    app = Application(480, 400)
    s = Settings(app)
    show(app, "first frame")
    for w in [s.title, s.name, s.volume, s.vol_label, s.bar, s.full, s.modes, s.ok, s.cancel]:
        print("     %-12s %s" % (type(w).__name__, geo(w)))
    show(app, "nothing changed")

    click(app, s.full)
    show(app, "click checkbox")

    c = center(s.volume)
    app.mouse_move(c[0], c[1])
    app.mouse_press(s.volume.x + 5, c[1], 1)
    for dx in range(0, s.volume.w, 17):
        app.mouse_move(s.volume.x + dx, c[1])
    app.mouse_release(s.volume.x + s.volume.w, c[1], 1)
    show(app, "drag slider")
    app.key_press(KEY_LEFT, "", 0)
    app.key_press(KEY_LEFT, "", 0)
    app.wheel(c[0], c[1], -5)
    show(app, "slider keys+wheel")

    click(app, s.name)
    app.key_press(KEY_END, "", 0)
    for i in range(3):
        app.key_press(KEY_BACKSPACE, "", 0)
    type_text(app, "two and a very long name that scrolls")
    app.key_press(KEY_ENTER, "", 0)
    show(app, "edit name")
    print("     name=%s cursor=%d scroll=%d" % (s.name.text, s.name.cursor, s.name.scroll))

    app.key_press(KEY_TAB, "", 0)
    show(app, "tab")
    app.key_press(KEY_TAB, "", 0)
    app.key_press(KEY_TAB, "", 0)
    show(app, "tab tab")
    app.key_press(KEY_TAB, "", MOD_SHIFT)
    show(app, "shift-tab")

    click(app, s.modes)
    for i in range(5):
        app.key_press(KEY_DOWN, "", 0)
    app.key_press(KEY_ENTER, "", 0)
    show(app, "list keys")
    app.key_press(KEY_END, "", 0)
    show(app, "list end")
    print("     current=%d top=%d" % (s.modes.current, s.modes.top))
    c = center(s.modes)
    for i in range(10):
        app.wheel(c[0], c[1], 1)
    show(app, "list wheel")
    print("     current=%d top=%d" % (s.modes.current, s.modes.top))

    # hover sweep: only widgets whose hover state changes may repaint
    before = app.repaints
    for k in range(200):
        y = (k * 7) % app.h
        x = (k * 13) % app.w
        app.mouse_move(x, y)
        app.build_frame()
    print("     sweep: %d frames, %d repaints" % (app.frames, app.repaints - before))
    show(app, "after sweep")

    s.cancel.set_enabled(False)
    click(app, s.cancel)
    show(app, "disabled cancel")
    click(app, s.ok)
    show(app, "ok")

    s.full.set_visible(False)
    show(app, "hide checkbox")
    print("     modes " + geo(s.modes))

    app.resize(640, 300)
    show(app, "resize")
    for w in [s.name, s.volume, s.modes, s.ok]:
        print("     %-12s %s" % (type(w).__name__, geo(w)))

    app.key_press(KEY_SPACE, " ", 0)
    show(app, "space")


main()
