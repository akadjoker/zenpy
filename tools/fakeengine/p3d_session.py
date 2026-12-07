# Section 3 of J36: the time of every frame (zenpy only), and long sessions with chaos in them (both interpreters).
from time import perf_counter
from p3d_values import W
from p3d_nodes import node_new
from p3d_engine import run_game, checkpoint

SPARK = "scripts/chaos_spark.py"


def run_timed(scripts, script_vars, scenes, main_scene, extra, frames, with_gc):
    run_game(scripts, script_vars, scenes, main_scene, extra, 0, 1, 0)
    tree = W.tree
    # filled in place, so that recording a frame allocates nothing
    times = [0.0] * frames
    marks = [0] * frames
    for i in range(frames):
        if with_gc:
            before = gc_stats()["collections"]
        start = perf_counter()
        tree._frame()
        times[i] = perf_counter() - start
        if with_gc:
            marks[i] = gc_stats()["collections"] - before
    print("TIMES " + " ".join([str(int(t * 1000000.0 + 0.5)) for t in times]))
    if with_gc:
        print("MARKS " + " ".join([str(m) for m in marks]))
        stats = gc_stats()
        print("HEAP %d %d %d" % (stats["bytes"], stats["objects"], stats["collections"]))


class Chaos:
    def __init__(self, tree, load, frames):
        self.tree = tree
        self.load = load
        self.burst_every = max(2, frames // 20)
        # every reload keeps one more module alive, in both interpreters: all of them happen before the middle,
        # so that the memory of the second half is the steady state
        self.reload_every = max(2, frames // 20)
        self.version = -1
        self.ticker = None
        self.bursts = 0
        self.deepest = 0
        self.failures = 0
        self.reload()

    def attach(self, parent, node):
        parent._e_add(node)
        self.tree._enter(node)
        return node

    def reload(self):
        # a one-VM engine reloading a script mid-game: compile a fresh copy and move the live node over to it
        self.version += 1
        self.module = self.load(self.version)
        key = "scripts/chaos_v%d.py" % self.version
        W.scripts[key] = self.module.Ticker
        W.scripts[SPARK] = self.module.Spark
        old = self.ticker
        self.ticker = self.attach(W.current_scene, node_new("Node", "ticker", key))
        if old is not None:
            self.ticker.count = old.count
            self.ticker.total = old.total
            self.ticker.seen = list(old.seen)
            old.queue_free()

    def burst(self):
        top = self.attach(W.current_scene, node_new("Node", "burst"))
        for g in range(50):
            group = self.attach(top, node_new("Node", "g%d" % g))
            for k in range(100):
                self.attach(group, node_new("Node3D", "s%d" % k, SPARK))
        for group in list(top._e_children):
            for spark in list(group._e_children):
                spark.queue_free()
        top.queue_free()
        self.bursts += 1

    def before(self, i):
        if i % self.burst_every == self.burst_every // 2:
            self.burst()
        if i % self.reload_every == 0 and self.version < 9:
            self.reload()

    def after(self, i):
        # the engine switches a script off after an error; this one goes on raising
        self.ticker._e_disabled = False
        if i % 1000 == 0:
            self.deepest = self.module.descend(900, [])

    def line(self, i):
        for error in W.errors:
            if error.endswith("ValueError") and "ticker" in error:
                self.failures += 1
            else:
                print(error)
        W.errors.clear()
        t = self.ticker
        return "K %d bursts=%d version=%d depth=%d failures=%d count=%d total=%d seen=%d" % (
            i, self.bursts, self.version, self.deepest, self.failures, t.count, t.total, sum(t.seen))


def memory(i):
    try:
        collect()
    except NameError:
        return
    stats = gc_stats()
    rss = 0
    peak = 0
    with open("/proc/self/status") as f:
        for line in f.read(65536).split("\n"):
            if line.startswith("VmRSS:"):
                rss = int(line.split()[1])
            elif line.startswith("VmHWM:"):
                peak = int(line.split()[1])
    print("M %d bytes=%d objects=%d rss_kb=%d peak_kb=%d" % (i, stats["bytes"], stats["objects"], rss, peak))


def run_long(scripts, script_vars, scenes, main_scene, extra, frames, every, load):
    run_game(scripts, script_vars, scenes, main_scene, extra, 0, 1, 0)
    tree = W.tree
    chaos = Chaos(tree, load, frames)
    for i in range(1, frames + 1):
        chaos.before(i)
        tree._frame()
        chaos.after(i)
        if i % every == 0:
            out = []
            checkpoint(tree, out, False)
            for line in out:
                print(line)
            print(chaos.line(i))
            memory(i)
