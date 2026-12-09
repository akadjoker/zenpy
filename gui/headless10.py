# Date picker and line chart (charts.py). Must print the same in CPython and zen:
#   python3 gui/headless10.py   and   zen gui/headless10.py

import math
from draw import digest, count_commands
from core import Application, KEY_LEFT, KEY_RIGHT, KEY_UP, KEY_DOWN, KEY_PAGE_UP, KEY_PAGE_DOWN
from core import KEY_HOME, KEY_END, KEY_ENTER, MOD_SHIFT
from layout import HBox
from widgets import Panel, BG
from charts import is_leap, month_days, weekday, day_number, from_day_number, add_days, add_months, iso
from charts import nice_step, nice_ticks, tick_label, DatePicker, LineChart

t_now = [0]
events = []


def show(app, what):
    built = app.build_frame()
    c = count_commands(app.frame)
    print("   %-22s built=%s cmds=%d rects=%d lines=%d text=%d digest=%s" % (
        what, str(built), len(app.frame), c[2], c[4], c[5], digest(app.frame)))


def click(app, x, y, mods=0, button=1, gap=1000):
    t_now[0] += gap
    app.mouse_move(x, y)
    app.mouse_press(x, y, button, mods)
    app.mouse_release(x, y, button)


def date_checks():
    print("   leap: %s" % ([y for y in [1900, 2000, 2023, 2024, 2100, 2400] if is_leap(y)],))
    print("   feb: %s" % ([month_days(y, 2) for y in [2023, 2024, 1900, 2000]],))
    known = [[2026, 12, 9], [2000, 1, 1], [1970, 1, 1], [2024, 2, 29], [1, 1, 1], [9999, 12, 31]]
    print("   weekday: %s" % (" ".join("%s=%s" % (iso(d), weekday(*d)) for d in known),))
    print("   daynum: %s" % ([day_number(*d) for d in known],))
    ok = all(from_day_number(day_number(*d)) == d for d in known)
    print("   round trip: %s" % ok)
    # every day of 4 years goes and comes back, weekdays advance by one
    start = day_number(2023, 1, 1)
    bad = 0
    for n in range(start, start + 4 * 366):
        d = from_day_number(n)
        if day_number(*d) != n or weekday(*d) != (n % 7):
            bad += 1
    print("   4 years checked, bad=%d" % bad)
    print("   add_days: %s %s %s" % (iso(add_days([2024, 2, 28], 1)), iso(add_days([2024, 12, 31], 1)),
          iso(add_days([2025, 3, 1], -1))))
    print("   add_months: %s %s %s %s" % (iso(add_months([2024, 1, 31], 1)), iso(add_months([2024, 3, 31], -1)),
          iso(add_months([2024, 1, 15], -13)), iso(add_months([2023, 11, 30], 3))))


def tick_checks():
    for lo, hi, n in [[0, 1, 5], [0, 7, 5], [-3.2, 18.7, 4], [0.001, 0.0047, 5], [1000, 98000, 4],
                      [-1, 1, 4], [0, 0, 5], [2.5, 2.5001, 3]]:
        step = nice_step(hi - lo, n)
        ticks = nice_ticks(lo, hi, n)
        print("   ticks %s..%s/%d step=%g -> %s" % (lo, hi, n, step, " ".join(tick_label(v, step) for v in ticks)))


def main():
    date_checks()
    tick_checks()
    app = Application(560, 280)
    app.clock = lambda: t_now[0]
    root = Panel(None, BG, 0)
    box = HBox(6, 6)
    cal = DatePicker([2026, 12, 9])
    box.add(cal)
    chart = LineChart()
    box.add(chart, 1)
    root.set_layout(box)
    app.set_root(root)
    cal.date_changed.connect(lambda s: events.append("date " + s))
    cal.activated.connect(lambda s: events.append("open " + s))
    chart.zoomed.connect(lambda r: events.append("zoom %s" % (r,)))
    chart.hovered_point.connect(lambda n, x, y: events.append("pt %s %g %g" % (n, x, y)))

    pts_sin = [[i * 0.25, round(math.sin(i * 0.25) * 10, 3)] for i in range(41)]
    pts_sq = [[i, (i - 5) ** 2 / 4.0] for i in range(11)]
    pts_step = [[x, float(x // 3)] for x in range(0, 11)]
    chart.add_series("sin", pts_sin)
    chart.add_series("sq", pts_sq)
    chart.add_series("step", pts_step)
    show(app, "first")
    print("   grid start %s, first row %s" % (iso(cal.grid_start()), [d[2] for d in cal.cells()[:7]]))
    print("   bounds %s" % ([round(v, 3) for v in chart.bounds()],))

    # calendar: keys, months, range with shift, clicks
    app.set_focus(cal)
    for k in [KEY_RIGHT, KEY_DOWN, KEY_DOWN, KEY_DOWN]:
        app.key_press(k, "", 0)
    print("   after keys %s view=%s" % (iso(cal.date), cal.view))
    app.key_press(KEY_PAGE_DOWN, "", 0)
    app.key_press(KEY_PAGE_UP, "", MOD_SHIFT)
    print("   pages %s" % iso(cal.date))
    app.key_press(KEY_END, "", 0)
    app.key_press(KEY_LEFT, "", MOD_SHIFT)
    app.key_press(KEY_LEFT, "", MOD_SHIFT)
    app.key_press(KEY_UP, "", MOD_SHIFT)
    r = cal.selected_range()
    print("   range %s..%s" % (iso(r[0]), iso(r[1])))
    show(app, "range")
    app.key_press(KEY_HOME, "", 0)
    print("   home %s range=%s" % (iso(cal.date), cal.range_start))
    c = cal.cell
    click(app, cal.x + 3 * c + 5, cal.y + 2 * c + 2 * c + 5)
    click(app, cal.x + 3 * c + 5, cal.y + 2 * c + 2 * c + 5, 0, 1, 100)
    print("   clicked %s" % iso(cal.date))
    click(app, cal.x + 10, cal.y + 5)
    click(app, cal.x + 10, cal.y + 5)
    print("   title back twice: view=%s date=%s" % (cal.view, iso(cal.date)))
    show(app, "calendar")
    # walk a whole year by weeks: the date stays a real day
    for i in range(53):
        app.key_press(KEY_DOWN, "", 0)
    print("   +53 weeks %s weekday=%d" % (iso(cal.date), weekday(*cal.date)))

    # chart: hover near points, zoom by dragging, reset with double click
    b = chart.bounds()
    r = chart.plot_rect()
    for x, y in [[3.0, pts_sin[12][1]], [5, 0.0], [9, 3.0]]:
        q = chart.to_px(x, y, b, r)
        app.mouse_move(q[0] + 1, q[1] - 1)
        print("   hover %s,%s -> %s" % (x, y, chart.hover))
    show(app, "hover")
    a = chart.to_px(2.0, 0, b, r)[0]
    e = chart.to_px(6.0, 0, b, r)[0]
    t_now[0] += 1000
    app.mouse_move(a, r[1] + 20)
    app.mouse_press(a, r[1] + 20, 1)
    for k in range(1, 5):
        app.mouse_move(a + (e - a) * k // 4, r[1] + 30)
    app.mouse_release(e, r[1] + 30, 1)
    print("   zoomed range=%s bounds=%s" % ([round(v, 3) for v in chart.x_range], [round(v, 3) for v in chart.bounds()]))
    show(app, "zoomed")
    click(app, a + 10, r[1] + 10)
    click(app, a + 10, r[1] + 10, 0, 1, 100)
    print("   reset range=%s" % (chart.x_range,))
    click(app, a + 10, r[1] + 10, 0, 1)
    print("   tiny drag ignored range=%s" % (chart.x_range,))
    app.resize(800, 400)
    show(app, "resized")
    print("   events: %d, first %s, last %s" % (len(events), events[:3], events[-3:]))
    print("   repaints=%d" % app.repaints)


main()
