# Animations as generators: each animation is a generator that does one frame of work per next() and
# yields; the Animator steps all of them every tick. Tweens with easing, sequences, parallel groups,
# delays and repeats are generator functions that drive other generators by hand (no yield from).

import math

EASINGS = {}


def easing(name):
    def register(fn):
        EASINGS[name] = fn
        return fn
    return register


@easing("linear")
def linear(t):
    return t


@easing("in_quad")
def in_quad(t):
    return t * t


@easing("out_quad")
def out_quad(t):
    return 1 - (1 - t) * (1 - t)


@easing("in_out_cubic")
def in_out_cubic(t):
    return 4 * t * t * t if t < 0.5 else 1 - (-2 * t + 2) ** 3 / 2


@easing("out_back")
def out_back(t):
    c1 = 1.70158
    c3 = c1 + 1
    return 1 + c3 * (t - 1) ** 3 + c1 * (t - 1) ** 2


@easing("out_bounce")
def out_bounce(t):
    n1 = 7.5625
    d1 = 2.75
    if t < 1 / d1:
        return n1 * t * t
    if t < 2 / d1:
        t -= 1.5 / d1
        return n1 * t * t + 0.75
    if t < 2.5 / d1:
        t -= 2.25 / d1
        return n1 * t * t + 0.9375
    t -= 2.625 / d1
    return n1 * t * t + 0.984375


@easing("elastic")
def elastic(t):
    if t == 0 or t == 1:
        return t
    return 2 ** (-10 * t) * math.sin((t * 10 - 0.75) * (2 * math.pi) / 3) + 1


class Clock:
    def __init__(self):
        self.ms = 0
        self.dt = 0


def tween(clock, target, attr, to, ms, ease="linear", setter=None):
    # move target.attr from its value at the first frame to `to` over ms milliseconds
    fn = EASINGS[ease]
    start = getattr(target, attr)
    elapsed = 0
    while True:
        elapsed += clock.dt
        t = min(1.0, elapsed / ms) if ms > 0 else 1.0
        v = start + (to - start) * fn(t)
        if isinstance(start, int) and isinstance(to, int):
            v = int(round(v))
        if setter is not None:
            setter(v)
        else:
            setattr(target, attr, v)
        if t >= 1.0:
            return
        yield None


def delay(clock, ms):
    elapsed = 0
    while elapsed < ms:
        yield None
        elapsed += clock.dt


def call_soon(fn, *args):
    fn(*args)
    return
    yield None


def sequence(*gens):
    for g in gens:
        for _ in g:
            yield None


def parallel(*gens):
    live = list(gens)
    while live:
        still = []
        for g in live:
            try:
                next(g)
                still.append(g)
            except StopIteration:
                pass
        live = still
        if live:
            yield None


def repeat(make, times):
    # make() builds a fresh generator each round
    for i in range(times):
        for _ in make():
            yield None


class Animator:
    def __init__(self):
        self.clock = Clock()
        self.running = []          # [name, generator]
        self.finished = []
        self.failed = []
        self.steps = 0

    def start(self, name, gen):
        self.stop(name)
        self.running.append([name, gen])
        return name

    def stop(self, name):
        before = len(self.running)
        self.running = [r for r in self.running if r[0] != name]
        return before != len(self.running)

    def is_running(self, name):
        return any(r[0] == name for r in self.running)

    def tick(self, dt):
        self.clock.dt = dt
        self.clock.ms += dt
        current = self.running
        self.running = []          # animations started during this tick land here
        live = []
        for name, gen in current:
            self.steps += 1
            try:
                next(gen)
                live.append([name, gen])
            except StopIteration:
                self.finished.append(name)
            except Exception as e:
                self.failed.append("%s: %s %s" % (name, type(e).__name__, e))
        names = set(r[0] for r in self.running)
        self.running = [r for r in live if r[0] not in names] + self.running
        return len(self.running)
