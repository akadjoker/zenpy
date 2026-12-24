"""Animation script: keyframes, easing, scene tree and timelines."""
import math
from bisect import bisect_right



def linear(t):
    return t


def ease_in(t):
    return t * t


def ease_out(t):
    return 1 - (1 - t) ** 2


def ease_in_out(t):
    return 4 * t ** 3 if t < 0.5 else 1 - (-2 * t + 2) ** 3 / 2


def bounce(t):
    n1, d1 = 7.5625, 2.75
    if t < 1 / d1:
        return n1 * t * t
    elif t < 2 / d1:
        t -= 1.5 / d1
        return n1 * t * t + 0.75
    elif t < 2.5 / d1:
        t -= 2.25 / d1
        return n1 * t * t + 0.9375
    t -= 2.625 / d1
    return n1 * t * t + 0.984375


EASINGS = {f.__name__: f for f in (linear, ease_in, ease_out, ease_in_out, bounce)}
EASINGS["elastic"] = lambda t: t if t in (0, 1) else -(2 ** (10 * t - 10)) * math.sin((t * 10 - 10.75) * (2 * math.pi / 3))
EASINGS["step"] = lambda t: math.floor(t * 4) / 4


class Keyframe:
    def __init__(self, time, value, easing="linear"):
        self.time = time
        self.value = value
        self.easing = easing


def lerp(a, b, t):
    if isinstance(a, (tuple, list)):
        return tuple(lerp(x, y, t) for x, y in zip(a, b))
    if isinstance(a, str):
        if a.startswith("#"):
            ca = [int(a[i:i + 2], 16) for i in (1, 3, 5)]
            cb = [int(b[i:i + 2], 16) for i in (1, 3, 5)]
            mixed = [round(lerp(x, y, t)) for x, y in zip(ca, cb)]
            return "#" + "".join(f"{max(0, min(255, c)):02x}" for c in mixed)
        return a if t < 1 else b
    return a + (b - a) * t


class Track:
    def __init__(self, prop, *keys):
        self.prop = prop
        self.keys = sorted(keys, key=lambda k: k.time)

    def key(self, time, value, easing="linear"):
        self.keys.append(Keyframe(time, value, easing))
        self.keys.sort(key=lambda k: k.time)
        return self

    def duration(self):
        return self.keys[-1].time if self.keys else 0

    def sample(self, t):
        keys = self.keys
        if t <= keys[0].time:
            return keys[0].value
        if t >= keys[-1].time:
            return keys[-1].value
        i = bisect_right([k.time for k in keys], t)
        a, b = keys[i - 1], keys[i]
        u = (t - a.time) / (b.time - a.time)
        return lerp(a.value, b.value, EASINGS[b.easing](u))


class Transform:
    """2D affine transform stored as (a, b, c, d, tx, ty)."""

    def __init__(self, a=1, b=0, c=0, d=1, tx=0, ty=0):
        self.m = (a, b, c, d, tx, ty)

    @classmethod
    def make(cls, x=0, y=0, rotation=0, scale=1):
        r = math.radians(rotation)
        sx, sy = scale if isinstance(scale, tuple) else (scale, scale)
        cos, sin = math.cos(r), math.sin(r)
        return cls(cos * sx, sin * sx, -sin * sy, cos * sy, x, y)

    def __mul__(self, o):
        a, b, c, d, tx, ty = self.m
        A, B, C, D, TX, TY = o.m
        return Transform(a * A + c * B, b * A + d * B,
                         a * C + c * D, b * C + d * D,
                         a * TX + c * TY + tx, b * TX + d * TY + ty)

    def apply(self, x, y):
        a, b, c, d, tx, ty = self.m
        return a * x + c * y + tx, b * x + d * y + ty


class Node:
    DEFAULTS = {"x": 0, "y": 0, "rotation": 0, "scale": 1, "opacity": 1.0, "color": "#ffffff"}

    def __init__(self, name, children=(), **props):
        self.name = name
        self.parent = None
        self.children = []
        self.tracks = {}
        self.props = dict(self.DEFAULTS)
        self.props.update(props)
        for child in children:
            self.add(child)

    def add(self, *nodes):
        for node in nodes:
            if node.parent:
                node.parent.children.remove(node)
            node.parent = self
            self.children.append(node)
        return self

    def animate(self, prop, *frames):
        if prop not in self.props:
            raise KeyError(f"{self.name} has no property {prop!r}")
        track = self.tracks.setdefault(prop, Track(prop))
        for frame in frames:
            track.key(*frame)
        return track

    def walk(self, depth=0):
        yield (depth, self)
        for child in self.children:
            for item in child.walk(depth + 1):
                yield item

    def find(self, name):
        found = [e[1] for e in self.walk() if e[1].name == name]
        return found[0] if found else None

    def path(self):
        return (self.parent.path() + "/" if self.parent else "") + self.name

    def value(self, prop, t):
        track = self.tracks.get(prop)
        return track.sample(t) if track else self.props[prop]

    def world(self, t):
        local = Transform.make(self.value("x", t), self.value("y", t),
                               self.value("rotation", t), self.value("scale", t))
        opacity = self.value("opacity", t)
        if self.parent is None:
            return local, opacity
        parent, parent_opacity = self.parent.world(t)
        return parent * local, parent_opacity * opacity

    def __str__(self):
        return f"{type(self).__name__}({self.name!r}, {len(self.children)} children)"


class Sprite(Node):
    def __init__(self, name, width=10, height=10, **props):
        super().__init__(name, **props)
        self.width = width
        self.height = height

    def corners(self, t):
        transform, _ = self.world(t)
        w, h = self.width / 2, self.height / 2
        return [transform.apply(x, y) for x, y in [(-w, -h), (w, -h), (w, h), (-w, h)]]

    def bounds(self, t):
        xs, ys = zip(*self.corners(t))
        return min(xs), min(ys), max(xs), max(ys)


class Timeline:
    def __init__(self, fps=12):
        self.fps = fps
        self.clips = []
        self.markers = {}
        self.callbacks = []

    def add(self, node, start=0.0):
        self.clips.append((start, node))
        return len(self.clips) - 1

    def mark(self, name, time):
        self.markers[name] = time

    def on_frame(self, fn):
        self.callbacks.append(fn)
        return fn

    def duration(self):
        ends = [start + max([t.duration() for _, n in node.walk() for t in n.tracks.values()], default=0)
                for start, node in self.clips]
        return max(ends, default=0)

    def frames(self):
        total = int(round(self.duration() * self.fps))
        for i in range(total + 1):
            yield (i, i / self.fps)

    def play(self):
        for index, time in self.frames():
            for start, node in self.clips:
                local = time - start
                if local < 0:
                    continue
                for fn in self.callbacks:
                    fn(index, local, node)


def fmt(v):
    if isinstance(v, float):
        return f"{v:.2f}".replace("-0.00", "0.00")
    if isinstance(v, (tuple, list)):
        return "(" + ", ".join(map(fmt, v)) + ")"
    return str(v)


def build_scene():
    root = Node("root", x=100, y=100)
    body = Sprite("body", 40, 60, color="#3366cc")
    arm = Sprite("arm", 30, 8, x=20, y=-10)
    hand = Sprite("hand", 8, 8, x=15, color="#ffcc99")
    sun = Sprite("sun", 30, 30, x=-80, y=-70, color="#ffee00")
    arm.add(hand)
    body.add(arm)
    root.add(body, sun)

    root.animate("x", (0, 100), (2, 200, "ease_in_out"), (4, 100, "bounce"))
    body.animate("rotation", (0, 0), (1, 10, "ease_out"), (2, -10, "ease_in"), (3, 0))
    arm.animate("rotation", (0, -45), (0.5, 45, "ease_in_out"), (1.0, -45, "ease_in_out"), (1.5, 45, "elastic"))
    hand.animate("color", (0, "#ffcc99"), (4, "#ff0000"))
    sun.animate("scale", (0, (1, 1)), (2, (1.5, 0.5), "step"), (4, (1, 1)))
    sun.animate("opacity", (1, 1.0), (3, 0.2, "ease_in"))
    try:
        sun.animate("weight", (0, 1))
    except KeyError as e:
        print("error:", e)
    return root


def main():
    root = build_scene()
    for depth, node in root.walk():
        print("  " * depth + str(node), node.path())

    timeline = Timeline(fps=8)
    timeline.add(root)
    timeline.mark("wave", 0.5)
    timeline.mark("middle", 2)
    print("duration", timeline.duration())

    stats = {"calls": 0, "max_x": float("-inf"), "colors": []}

    @timeline.on_frame
    def collect(index, time, node):
        stats["calls"] += 1
        hand = node.find("hand")
        tx, ty = hand.world(time)[0].apply(0, 0)
        stats["max_x"] = max(stats["max_x"], tx)
        color = hand.value("color", time)
        if color not in stats["colors"]:
            stats["colors"].append(color)
        if index % 4 == 0:
            sun = node.find("sun")
            print(f"frame {index:3d} t={time:5.3f} hand={fmt((tx, ty))} {color} "
                  f"sun={fmt(sun.bounds(time))} a={sun.world(time)[1]:.3f}")

    timeline.play()
    print("calls", stats["calls"], "max_x", fmt(stats["max_x"]))
    print(len(stats["colors"]), stats["colors"][:4], stats["colors"][-1])

    for name, when in sorted(timeline.markers.items(), key=lambda kv: kv[1]):
        print(f"marker {name:>8} @ {when:>4}s frame {int(when * timeline.fps)}")

    for name in sorted(EASINGS):
        samples = [EASINGS[name](i / 8) for i in range(9)]
        print(f"{name:<12}", " ".join("%5.2f" % s for s in samples))

    path = Track("pos", Keyframe(0, (0, 0)), Keyframe(2, (10, 20), "ease_in"))
    path.key(1, (10, 0)).key(3, (0, 0), "bounce")
    print([fmt(path.sample(t / 2)) for t in range(-1, 8)])
    body = root.find("body")
    root.find("sun").add(body.find("hand"))
    print([str(n) for _, n in root.walk()])
    print(root.find("nothing"), root.find("hand").path())
    canvas = [[" "] * 32 for _ in range(12)]
    for i in range(0, 33):
        t = i / 8
        x, y = root.find("body").world(t)[0].apply(0, -30)
        col, row = int((x - 60) // 6), int((y - 50) // 4)
        if 0 <= row < len(canvas) and 0 <= col < len(canvas[0]):
            canvas[row][col] = "*"
    print("\n".join("".join(r).rstrip() for r in canvas))


main()
