#!/usr/bin/env python3
# Writes p3d_nodes.py: every node class of prisma3d's API.md with its properties and methods, the behaviour of
# hand_nodes.py copied in and the other methods stubbed with seeded values of their declared type.
#   usage: gen_api.py [path/to/API.md]
import ast, keyword, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
API = sys.argv[1] if len(sys.argv) > 1 else "/media/projectos/projects/cpp/prisma3d/API.md"
EXTRA_PROPS = {"Node3D": [("position", "Vec3", ""), ("rotation", "Vec3", ""), ("rotation_degrees", "Vec3", ""),
                          ("global_position", "Vec3", ""), ("global_rotation", "Vec3", ""),
                          ("global_rotation_degrees", "Vec3", ""), ("scale", "Vec3", "Vec3(1, 1, 1)"),
                          ("visible", "bool", "true")]}
# what a node made up for a path inside an imported model has to answer to
ANY_OF = ["Node3D", "AnimationPlayer", "Skeleton3D", "MeshInstance3D", "VisualInstance3D", "ParticleSystem3D",
          "AudioStreamPlayer3D", "Camera3D", "OmniLight3D", "Light3D", "CollisionShape3D", "Label3D", "SpriteBase3D",
          "Sprite3D", "AnimationMixer", "BoneAttachment3D"]
CONTROL_DEFAULT = {"throttle", "brake", "steering", "front_brake", "rear_brake", "lean", "engine_force", "handbrake"}


def parse_api():
    text = open(API).read()
    body = text[text.index("## 4. Node classes"):text.index("## 5. Enums")]
    parents, stack = {}, []
    for line in body[body.index("### 4.0"):body.index("### 4.1")].splitlines():
        m = re.match(r"( *)- `(\w+)`", line)
        if not m:
            continue
        depth = len(m.group(1)) // 2
        del stack[depth:]
        parents[m.group(2)] = stack[-1] if stack else ""
        stack.append(m.group(2))
    props = {c: list(EXTRA_PROPS.get(c, [])) for c in parents}
    methods = {c: {} for c in parents}
    for sec in re.split(r"\n#### ", body)[1:]:
        cls = sec.split("\n", 1)[0].strip().strip("`")
        if cls not in parents:
            continue
        for line in sec.splitlines():
            row = re.match(r"\| `([A-Za-z_][\w/]*)` \| ([^|]*) \|[^|]*\| ([^|]*)\|", line)
            if row:
                props[cls].append((row.group(1).replace("/", "_"), row.group(2).strip(), row.group(3).strip()))
            elif line.startswith("- `"):
                head = line.split(" - ")[0]
                for m in re.finditer(r"`([a-z_]\w*)\(([^`]*)\)`(?:\s*->\s*`([^`]+)`)?", head):
                    methods[cls].setdefault(m.group(1), (m.group(2), m.group(3) or ""))
    # bound in ZenBindings.cpp but not in API.md
    methods["CollisionShape3D"].setdefault("set_height_map_from_paged_terrain", ("terrain", "bool"))
    return parents, props, methods


def split_args(s):
    out, depth, cur = [], 0, ""
    for ch in s:
        depth += ch in "([" 
        depth -= ch in ")]"
        if ch == "," and depth == 0:
            out.append(cur)
            cur = ""
        else:
            cur += ch
    out.append(cur)
    return [a.strip() for a in out if a.strip()]


def params(sig):
    names, optional = [], False
    for a in split_args(sig):
        if a.startswith("*") or a.startswith("..."):
            return names + ["*rest"]
        name = re.match(r"[A-Za-z_]\w*", a)
        if not name:
            continue
        name = name.group(0)
        if keyword.iskeyword(name) or name in ("self", "func"):
            name += "_"
        optional = optional or "=" in a
        names.append(name + ("=None" if optional else ""))
    return names


def stub(name, sig, ret, prop_names):
    args = params(sig)
    first = args[0].split("=")[0].lstrip("*") if args else None
    ret = ret.strip()
    head = "    def %s(%s):\n" % (name, ", ".join(["self"] + args))
    field = name[4:] if name.startswith("get_") else name[3:] if name.startswith("is_") else None
    if name.startswith("set_") and name[4:] in prop_names and len(args) == 1:
        return head + '        setattr(self, "%s", %s)\n' % (name[4:], first)
    if field in prop_names and not args:
        return head + '        return getattr(self, "%s")\n' % field
    if name.startswith("is_") and name in prop_names:
        return head + "        return W.rng.chance(0.3)\n"
    u = "W.rng.uniform(-1.0, 1.0)"
    values = {"bool": "W.rng.chance(0.3)", "int": "W.rng.randint(0, 3)", "float": "W.rng.uniform(0.0, 5.0)",
              "string": '""', "str": '""', "Vec2": "Vec2(%s, %s)" % (u, u), "Vec3": "Vec3(%s, %s, %s)" % (u, u, u),
              "Quat": "Quat()", "Color": "Color(1.0, 1.0, 1.0, 1.0)", "Aabb": "Aabb()", "Vec4": "Vec4()"}
    if not ret:
        return head + '        W.count("%s")\n' % name
    if ret.startswith("list"):
        return head + "        return []\n"
    return head + "        return %s\n" % values.get(ret.split()[0], "None")


def literal(name, kind, default):
    kind = kind.split()[0] if kind else ""
    d = default.strip()
    num = re.match(r"-?\d+(\.\d+)?", d)
    if kind == "bool":
        return "True" if d.lower() == "true" else "False"
    if kind == "int":
        return "-1" if d.startswith("all") else (num.group(0).split(".")[0] if num else "0")
    if kind == "float":
        if num and "degrees" in d:
            return repr(float(num.group(0)) * 0.017453292519943295)
        if num:
            return repr(float(num.group(0)))
        return "1.0" if name in ("scale", "volume_linear", "pitch_scale", "mass", "wait_time", "speed_scale") else "0.0"
    if kind in ("string", "ResourcePath", "NodePath"):
        return '""'
    if kind in ("Vec2", "Vec3", "Vec4", "Quat", "Color"):
        m = re.match(r"%s\(([-\d., ]*)\)" % kind, d)
        return "%s(%s)" % (kind, m.group(1) if m else "")
    return "None"


def hand_parts():
    src = open(os.path.join(HERE, "hand_nodes.py")).read()
    lines = src.splitlines(True)
    funcs, classes = [], {}
    for node in ast.parse(src).body:
        if isinstance(node, ast.FunctionDef):
            funcs.append("".join(lines[node.lineno - 1:node.end_lineno]))
        elif isinstance(node, ast.ClassDef):
            classes[node.name] = {m.name: "".join(lines[m.lineno - 1:m.end_lineno]) for m in node.body}
    return funcs, classes


def chain(cls, parents):
    out = []
    while cls:
        out.append(cls)
        cls = parents.get(cls, "")
    return out[::-1]


def constants():
    text = open(API).read()
    values, order = {}, []

    def put(name, value=None):
        if name not in values:
            order.append(name)
            values[name] = value
        elif values[name] is None:
            values[name] = value

    for letters in range(26):
        put("KEY_" + chr(65 + letters), 65 + letters)
    for digit in range(10):
        put("KEY_%d" % digit, 48 + digit)
    for f in range(1, 13):
        put("KEY_F%d" % f, 289 + f)
    for line in text.splitlines():
        row = re.match(r"\| `([A-Z][A-Z0-9]*(?:_[A-Z0-9]+)+)` \| (-?\d+)\b", line)
        if row:
            put(row.group(1), int(row.group(2)))
    for m in re.finditer(r"`([A-Z][A-Z0-9]*(?:_[A-Z0-9]+)+)`", text):
        put(m.group(1))
    out = ["# Generated by gen_api.py from prisma3d's API.md. Do not edit.\n"]
    spare = 1000
    mouse = {"MOUSE_LEFT": 0, "MOUSE_RIGHT": 1, "MOUSE_MIDDLE": 2}
    for name in order:
        value = mouse.get(name, values[name])
        if value is None:
            value = spare
            spare += 1
        out.append("%s = %d\n" % (name, value))
    open(os.path.join(HERE, "p3d_constants.py"), "w").write("".join(out))
    print("%d constants" % len(order))


def main():
    constants()
    parents, props, methods = parse_api()
    funcs, hand = hand_parts()
    unknown = set(hand) - set(parents)
    assert not unknown, unknown
    out = ["# Generated by gen_api.py from prisma3d's API.md and hand_nodes.py. Do not edit.\n",
           "import p3d_math as math\n", "from p3d_values import W, Vec2, Vec3, Vec4, Quat, Color, Aabb, Ray, RayHit\n\n"]
    out += [f + "\n" for f in funcs]
    order = sorted(parents, key=lambda c: len(chain(c, parents)))

    def method_names(c):
        return set(methods[c]) | set(hand.get(c, {}))

    def emit(cls, base, prop_classes, own_methods, inits):
        seen_methods, prop_list, seen = set(), [], set()
        for c in prop_classes:
            seen_methods |= method_names(c)
        for c in prop_classes:
            for p in props[c]:
                if p[0] not in seen and p[0] not in seen_methods and p[0].isidentifier():
                    seen.add(p[0])
                    prop_list.append(p)
        text = "class %s(%s):\n" % (cls, base) if base else "class %s:\n" % cls
        for name, body in own_methods:
            text += body + "\n"
        text += "    def _e_defaults(self):\n"
        for name, kind, default in prop_list:
            value = literal(name, kind, default)
            if name in CONTROL_DEFAULT:
                value = "False" if kind.startswith("bool") else "0.0"
            text += '        setattr(self, "%s", %s)\n' % (name, value)
        for c in inits:
            text += "        self._e_init_%s()\n" % c
        if not prop_list and not inits:
            text += "        pass\n"
        return text + "\n", seen

    def own(c, prop_names, taken=()):
        res = []
        for name, body in hand.get(c, {}).items():
            if name not in taken:
                res.append((name, body))
        for name, (sig, ret) in methods[c].items():
            if name not in hand.get(c, {}) and name not in taken:
                # a method an ancestor wrote by hand is not replaced by a stub of the subclass
                if not any(name in hand.get(a, {}) for a in chain(c, parents)[:-1]):
                    res.append((name, stub(name, sig, ret, prop_names)))
        return res

    for c in order:
        classes = chain(c, parents)
        names = {p[0] for a in classes for p in props[a]}
        inits = [a for a in classes if "_e_init_%s" % a in hand.get(a, {})]
        text, _ = emit(c, parents[c], classes, own(c, names), inits)
        out.append(text)

    any_chain = chain("Node3D", parents)
    extra = [c for c in ANY_OF if c not in any_chain]
    taken = set()
    for a in any_chain:
        taken |= method_names(a)
    names = {p[0] for a in any_chain + extra for p in props[a]}
    union = []
    for c in extra:
        for name, body in own(c, names, taken):
            taken.add(name)
            union.append((name, body))
    inits = [a for a in any_chain + extra if "_e_init_%s" % a in hand.get(a, {})]
    text, _ = emit("AnyNode", "Node3D", any_chain + extra, union, inits)
    out.append(text)
    out.append("PARENTS = {%s}\n" % ", ".join('"%s": "%s"' % (c, parents[c]) for c in order) +
               'PARENTS["Any"] = "Node3D"\n')
    out.append("CLASSES = {%s, \"Any\": AnyNode}\n" % ", ".join('"%s": %s' % (c, c) for c in order))
    open(os.path.join(HERE, "p3d_nodes.py"), "w").write("".join(out))
    print("%d classes, %d methods, %d lines" % (len(order), sum(len(method_names(c)) for c in order),
                                                "".join(out).count("\n")))


main()
