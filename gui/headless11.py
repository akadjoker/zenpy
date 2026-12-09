# Animations (anim.py) driving real widgets: easing curves, tweens, sequences, parallel groups, repeats,
# cancel and restart, a failing animation, and 2000 live generators. Must print the same in CPython and
# zen:   python3 gui/headless11.py   and   zen gui/headless11.py

from draw import digest, count_commands
from core import Application
from widgets import Panel, Button, ProgressBar, Label, BG
from anim import EASINGS, Animator, tween, delay, sequence, parallel, repeat, call_soon


def show(app, what):
    built = app.build_frame()
    c = count_commands(app.frame)
    print("   %-20s built=%s cmds=%d rects=%d text=%d digest=%s" % (
        what, str(built), len(app.frame), c[2], c[5], digest(app.frame)))


def run(app, anim, frames, dt=16):
    n = 0
    for i in range(frames):
        n = anim.tick(dt)
    app.build_frame()
    return n


class Mover:
    # a plain object animated by attribute
    def __init__(self):
        self.x = 0
        self.alpha = 1.0


def bad_anim(clock):
    yield None
    yield None
    raise ValueError("broken frame")


def main():
    for name in sorted(EASINGS):
        fn = EASINGS[name]
        print("   %-13s %s" % (name, " ".join("%.4f" % fn(t / 8) for t in range(9))))

    app = Application(400, 300)
    root = Panel(None, BG, 0)
    btn = Button("Go", root)
    btn.set_geometry(10, 10, 80, 30)
    bar = ProgressBar(0, 100, 0, root)
    bar.set_geometry(10, 60, 200, 20)
    label = Label("idle", root)
    label.set_geometry(10, 100, 200, 20)
    app.set_root(root)
    show(app, "first")
    an = Animator()
    ck = an.clock
    events = []

    # slide the button with a setter (geometry), fill the bar, then change the label
    an.start("slide", tween(ck, btn, "x", 250, 400, "out_back",
                            lambda v: btn.set_geometry(v, btn.y, btn.w, btn.h)))
    an.start("fill", sequence(delay(ck, 100), tween(ck, bar, "value", 100, 300, "in_out_cubic", bar.set_value),
                              call_soon(label.set_text, "done"), call_soon(events.append, "fill done")))
    trace = []
    for i in range(40):
        an.tick(16)
        if i % 5 == 0:
            trace.append("%d:%d/%d" % (i, btn.x, bar.value))
    print("   trace " + " ".join(trace))
    print("   running=%s finished=%s label=%r events=%s" % ([r[0] for r in an.running], an.finished, label.text, events))
    show(app, "after slide")

    # parallel group on plain objects, a repeat, then cancel the repeat halfway
    movers = [Mover() for _ in range(3)]
    an.start("group", parallel(*[tween(ck, m, "x", 100 * (k + 1), 200 * (k + 1), "linear") for k, m in enumerate(movers)]))
    pulse = Mover()
    an.start("pulse", repeat(lambda: sequence(tween(ck, pulse, "alpha", 0.0, 100, "out_quad"),
                                              tween(ck, pulse, "alpha", 1.0, 100, "in_quad")), 5))
    run(app, an, 20, 16)
    print("   movers=%s pulse=%.4f running=%s" % ([m.x for m in movers], pulse.alpha, [r[0] for r in an.running]))
    print("   stop pulse=%s again=%s" % (an.stop("pulse"), an.stop("pulse")))
    run(app, an, 30, 16)
    print("   movers=%s pulse=%.4f finished=%s" % ([m.x for m in movers], pulse.alpha, an.finished))

    # restarting by name replaces the running one; a broken animation is reported, others go on
    an.start("slide", tween(ck, btn, "x", 10, 160, "out_bounce", lambda v: btn.set_geometry(v, btn.y, btn.w, btn.h)))
    run(app, an, 3, 16)
    an.start("slide", tween(ck, btn, "x", 300, 160, "elastic", lambda v: btn.set_geometry(v, btn.y, btn.w, btn.h)))
    an.start("bad", bad_anim(ck))
    n = run(app, an, 12, 16)
    print("   btn.x=%d running=%d failed=%s" % (btn.x, n, an.failed))
    show(app, "restarted")

    # an animation that starts another one when it ends
    chain = []

    def chained(k):
        chain.append(k)
        if k < 4:
            an.start("chain%d" % (k + 1), sequence(delay(ck, 32), call_soon(chained, k + 1)))

    an.start("chain0", call_soon(chained, 0))
    run(app, an, 20, 16)
    print("   chain=%s running=%s" % (chain, [r[0] for r in an.running]))

    # 2000 live generators with different lengths; each tick frees the finished ones
    objs = [Mover() for _ in range(2000)]
    for i, o in enumerate(objs):
        an.start("m%d" % i, tween(ck, o, "x", i % 97, 16 * (1 + i % 13), "in_out_cubic"))
    counts = []
    for i in range(16):
        counts.append(an.tick(16))
    print("   live per tick %s" % (counts,))
    print("   sum x=%d steps=%d finished=%d" % (sum(o.x for o in objs), an.steps, len(an.finished)))
    show(app, "end")
    print("   repaints=%d" % app.repaints)


main()
