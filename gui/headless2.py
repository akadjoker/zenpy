# Drives app_demo (menus, submenus, shortcuts, tabs, scroll area, combo boxes, dialogs) with
# scripted input and prints the state and the digest of every frame. Must print the same in
# CPython and zen:   python3 gui/headless2.py   and   zen gui/headless2.py

from draw import digest, count_commands
from app_demo import Demo, FORM_ROWS
from settings_demo import log
from core import Application, KEY_TAB, KEY_ENTER, KEY_DOWN, KEY_UP, KEY_RIGHT, KEY_LEFT, KEY_ESCAPE
from core import KEY_END, MOD_CTRL, MOD_SHIFT


def center(w):
    return [w.x + w.w // 2, w.y + w.h // 2]


def click_at(app, x, y):
    app.mouse_move(x, y)
    app.mouse_press(x, y, 1)
    app.mouse_release(x, y, 1)


def click(app, w):
    c = center(w)
    click_at(app, c[0], c[1])


def key(app, k, mods=0):
    return app.key_press(k, "", mods)


def geo(w):
    return "%d,%d %dx%d" % (w.x, w.y, w.w, w.h)


def name_of(w):
    if w is None:
        return "-"
    n = type(w).__name__
    if n == "Menu":
        return "Menu(" + w.title + ")"
    return n


step_no = [0]


def show(app, what):
    built = app.build_frame()
    step_no[0] += 1
    c = count_commands(app.frame)
    popups = ",".join([name_of(e[0]) for e in app.popups])
    print("%2d %-24s built=%s cmds=%d rects=%d text=%d repaints=%d focus=%s popups=[%s] digest=%s" % (
        step_no[0], what, str(built), len(app.frame), c[2], c[5], app.repaints, name_of(app.focus), popups,
        digest(app.frame)))
    for s in log:
        print("     " + s)
    log.clear()


def row_center(menu, i):
    return [menu.x + menu.w // 2, menu.row_y(i) + menu.row_h() // 2]


def title_center(bar, i):
    return [bar.item_x(i) + bar.item_w(i) // 2, bar.y + bar.h // 2]


def main():
    app = Application(640, 480)
    d = Demo(app)
    bar = d.bar
    show(app, "first frame")
    for w in [bar, d.tabs, d.settings.modes, d.status]:
        print("     %-12s %s" % (type(w).__name__, geo(w)))

    # File menu by mouse, Recent submenu by hover, pick an entry
    c = title_center(bar, 0)
    click_at(app, c[0], c[1])
    show(app, "open File")
    f = bar.menus[0]
    print("     File " + geo(f))
    c = row_center(f, 4)
    app.mouse_move(c[0], c[1])
    show(app, "hover Recent")
    sub = f.sub
    print("     Recent " + geo(sub))
    c = row_center(sub, 1)
    app.mouse_move(c[0], c[1])
    app.mouse_press(c[0], c[1], 1)
    app.mouse_release(c[0], c[1], 1)
    show(app, "pick todo.md")

    # moving along the bar while a menu is open switches menus; the click outside eats itself
    c = title_center(bar, 1)
    click_at(app, c[0], c[1])
    c = title_center(bar, 2)
    app.mouse_move(c[0], c[1])
    show(app, "Edit then hover View")
    cb = center(d.settings.full)
    click_at(app, cb[0], cb[1])
    show(app, "click outside")
    print("     fullscreen=%s" % str(d.settings.full.checked))

    # keyboard: open Edit, walk down (Redo is disabled), Right goes to View, Enter toggles
    c = title_center(bar, 1)
    click_at(app, c[0], c[1])
    key(app, KEY_DOWN)
    key(app, KEY_DOWN)
    show(app, "Edit keys")
    print("     current=%d" % bar.menus[1].current)
    key(app, KEY_RIGHT)
    key(app, KEY_ENTER)
    show(app, "View: toggle grid")
    print("     grid=%s" % str(d.grid_act.checked))

    # submenu by keyboard, then Left and Escape back out
    c = title_center(bar, 0)
    click_at(app, c[0], c[1])
    for i in range(4):
        key(app, KEY_DOWN)
    key(app, KEY_RIGHT)
    show(app, "Recent by keys")
    key(app, KEY_LEFT)
    show(app, "Left")
    key(app, KEY_ESCAPE)
    show(app, "Escape")

    # shortcuts
    key(app, ord("s"), MOD_CTRL)
    key(app, ord("G"), MOD_CTRL)
    print("     unused key used=%s" % str(key(app, ord("k"), MOD_CTRL)))
    show(app, "Ctrl+S Ctrl+G")

    # About: modal, clicks under it do nothing, drag by the title, Enter closes
    c = title_center(bar, 3)
    click_at(app, c[0], c[1])
    key(app, KEY_DOWN)
    key(app, KEY_ENTER)
    show(app, "About")
    dlg = app.popups[0][0]
    print("     dialog " + geo(dlg))
    before = d.settings.full.checked
    click(app, d.settings.full)
    print("     blocked=%s" % str(d.settings.full.checked == before))
    app.mouse_move(dlg.x + 20, dlg.y + 5)
    app.mouse_press(dlg.x + 20, dlg.y + 5, 1)
    for k in range(1, 6):
        app.mouse_move(dlg.x + 20 - 7, dlg.y + 5 + 11)
    app.mouse_release(dlg.x + 20, dlg.y + 5, 1)
    show(app, "drag dialog")
    print("     dialog " + geo(dlg))
    key(app, KEY_ENTER)
    show(app, "Enter closes")

    # Form tab: scroll by wheel and by the bar, focus brings a field into view
    tb = d.tabs
    click_at(app, tb.x + tb.tab_w(0) + tb.tab_w(1) // 2, tb.y + 5)
    show(app, "Form tab")
    sa = d.scroll
    print("     scroll %s view %dx%d content %s vbar=%s" % (geo(sa), sa.vw, sa.vh, geo(sa.content),
                                                         str(sa.vbar.visible)))
    c = center(sa)
    for i in range(4):
        app.wheel(c[0], c[1], -1)
    show(app, "wheel down")
    print("     sy=%d field0 %s" % (sa.sy, geo(d.fields[0])))
    vb = sa.vbar
    t = vb.thumb()
    app.mouse_move(vb.x + 5, vb.y + t[0] + 3)
    app.mouse_press(vb.x + 5, vb.y + t[0] + 3, 1)
    app.mouse_move(vb.x + 5, vb.y + t[0] + 3 + vb.h // 2)
    app.mouse_release(vb.x + 5, vb.y + t[0] + 3 + vb.h // 2, 1)
    show(app, "drag scroll bar")
    print("     sy=%d" % sa.sy)
    app.set_focus(d.fields[0])
    show(app, "focus first field")
    print("     sy=%d field0 %s" % (sa.sy, geo(d.fields[0])))
    for i in range(12):
        key(app, KEY_TAB)
    show(app, "tab x12")
    print("     sy=%d focus row in view=%s" % (sa.sy, str(app.focus.y >= sa.y and app.focus.y + app.focus.h <= sa.y + sa.vh)))

    # combo box: click opens the list, hover follows, click picks; keys and wheel change it
    cbx = None
    for cmb in d.combos:
        if cmb.y >= sa.y and cmb.y + cmb.h <= sa.y + sa.vh:
            cbx = cmb
            break
    click(app, cbx)
    show(app, "open combo")
    lv = cbx.list
    print("     list " + geo(lv) + " current=%d" % lv.current)
    app.mouse_move(lv.x + 10, lv.y + 1 + lv.row_h * 3 + 2)
    show(app, "hover row 3")
    app.mouse_press(lv.x + 10, lv.y + 1 + lv.row_h * 3 + 2, 1)
    app.mouse_release(lv.x + 10, lv.y + 1 + lv.row_h * 3 + 2, 1)
    show(app, "pick row 3")
    print("     combo=%s" % cbx.text())
    key(app, KEY_DOWN)
    c = center(cbx)
    app.wheel(c[0], c[1], 1)
    show(app, "combo key+wheel")
    print("     combo=%s" % cbx.text())
    key(app, KEY_ENTER)
    key(app, KEY_ESCAPE)
    show(app, "combo Enter Escape")

    # Ctrl+Q: Tab to Cancel, Enter; then again and Escape; then again and Quit
    key(app, ord("q"), MOD_CTRL)
    show(app, "Ctrl+Q")
    key(app, ord("s"), MOD_CTRL)
    print("     shortcut under modal used=%s" % str(log.count("status saved") > 0))
    key(app, KEY_TAB)
    key(app, KEY_ENTER)
    show(app, "Cancel")
    key(app, ord("q"), MOD_CTRL)
    key(app, KEY_ESCAPE)
    show(app, "Escape")

    app.resize(500, 360)
    key(app, ord("q"), MOD_CTRL)
    show(app, "resize + Ctrl+Q")
    print("     dialog " + geo(app.popups[0][0]) + " scroll " + geo(sa) + " sy=%d" % sa.sy)
    app.resize(800, 600)
    show(app, "resize with dialog")
    print("     dialog " + geo(app.popups[0][0]))
    click(app, app.popups[0][0].default_button)
    show(app, "Quit")
    print("     quitting=%s" % str(d.quitting))

    click_at(app, tb.x + tb.tab_w(0) + tb.tab_w(1) + tb.tab_w(2) // 2, tb.y + 5)
    show(app, "Log tab")
    print("     log: " + " | ".join(d.log_view.items))
    print("     frames=%d rebuilds=%d repaints=%d" % (app.frames, app.rebuilds, app.repaints))


main()
