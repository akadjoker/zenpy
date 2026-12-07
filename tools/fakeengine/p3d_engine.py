# The frame loop of the fake engine, its global functions and the state hashes. Runs the same under CPython and zenpy.
import p3d_math as math
from p3d_values import W, Rng, Vec2, Vec3, Vec4, Quat, Color, Aabb, Ray, RayHit, InputEvent
from p3d_nodes import Node, node_new, name_of, CLASSES
from p3d_constants import KEY_ANY, MOUSE_ANY, EVENT_KEY, EVENT_MOUSE_MOTION, EVENT_MOUSE_BUTTON, EVENT_ACTION, MOUSE_MODE_VISIBLE

# zenpy reads a first argument holding a `%` as a printf format (docs/zenpy_python_compat.md): give CPython the same
try:
    import builtins as _builtins
except ImportError:
    pass
else:
    _real_format = _builtins.format

    def _printf_format(value, *args):
        if isinstance(value, str) and "%" in value:
            return value % args
        return _real_format(value, *args)

    _builtins.format = _printf_format

    # CPython 3.12 adds floats with compensation, zenpy left to right (bugs.md 157)
    def _plain_sum(items, start=0):
        total = start
        for item in items:
            total = total + item
        return total

    _builtins.sum = _plain_sum

PLAY_KEYS = [87, 65, 83, 68, 32, 340, 341, 69, 82, 70, 81, 67, 71, 49, 50, 51, 52, 265, 264, 263, 262,
             257, 256, 80, 77, 72, 84, 90, 88, 86, 66, 75, 76, 258, 266, 267, 290, 291]

class Input:
    def __init__(self):
        self.rng = Rng(7)
        self.held = {}
        self.pressed = {}
        self.released = {}
        self.buttons = {}
        self.buttons_pressed = {}
        self.buttons_released = {}
        self.delta = Vec2()
        self.position = Vec2(640, 360)
        self.wheel = 0.0
        self.mode = MOUSE_MODE_VISIBLE
        self.events = []
        self.actions = {}
        self.pressed_actions = {}

    def key(self, key, down):
        if down == (key in self.held):
            return
        if down:
            self.held[key] = True
            self.pressed[key] = True
        else:
            del self.held[key]
            self.released[key] = True
        ev = InputEvent(EVENT_KEY)
        ev.key = key
        ev.pressed = down
        self.events.append(ev)

    def button(self, button, down):
        if down == (button in self.buttons):
            return
        if down:
            self.buttons[button] = True
            self.buttons_pressed[button] = True
        else:
            del self.buttons[button]
            self.buttons_released[button] = True
        ev = InputEvent(EVENT_MOUSE_BUTTON)
        ev.button = button
        ev.pressed = down
        ev.position = self.position
        self.events.append(ev)

    def step(self, frame):
        self.pressed = {}
        self.released = {}
        self.buttons_pressed = {}
        self.buttons_released = {}
        rng = self.rng
        phase = (frame // 300) % 8
        t = frame % 300
        # scripted stretches: run, jump while running, turn, shoot, brake and reverse, menus; then chaos
        if phase == 1:
            self.key(87, t < 260)
            self.key(340, t > 100 and t < 200)
        elif phase == 2:
            self.key(87, True)
            self.key(32, t % 45 < 6)
        elif phase == 3:
            self.key(87, True)
            self.key(65, (t // 50) % 2 == 0)
            self.key(68, (t // 50) % 2 == 1)
        elif phase == 4:
            self.button(0, t % 40 < 25)
            self.button(1, t > 150)
            self.key(82, t % 90 == 5)
        elif phase == 5:
            self.key(87, False)
            self.key(83, t < 200)
            self.key(32, t > 220 and t < 240)
        elif phase == 6:
            self.key(80, t == 20 or t == 40)
            self.key(256, t == 80 or t == 100)
            self.key(257, t % 60 == 3)
        if frame % 7 == 0 and rng.chance(0.6):
            key = rng.choice(PLAY_KEYS)
            self.key(key, key not in self.held)
        if frame % 23 == 0:
            self.button(rng.randint(0, 1), rng.chance(0.4))
        if len(self.held) > 5:
            for key in list(self.held):
                self.key(key, False)
        self.delta = Vec2(rng.uniform(-12.0, 12.0), rng.uniform(-6.0, 6.0)) if rng.chance(0.5) else Vec2()
        self.wheel = rng.choice([-1.0, 1.0]) if rng.chance(0.02) else 0.0
        self.position = Vec2(rng.uniform(0.0, 1280.0), rng.uniform(0.0, 720.0))
        if self.delta.x != 0.0:
            ev = InputEvent(EVENT_MOUSE_MOTION)
            ev.relative = self.delta
            ev.position = self.position
            self.events.append(ev)

INPUT = Input()

def keyboard_check(key):
    if key == KEY_ANY:
        return len(INPUT.held) > 0
    return key in INPUT.held

def keyboard_check_pressed(key):
    if key == KEY_ANY:
        return len(INPUT.pressed) > 0
    return key in INPUT.pressed

def keyboard_check_released(key):
    if key == KEY_ANY:
        return len(INPUT.released) > 0
    return key in INPUT.released

def mouse_check_button(button):
    if button == MOUSE_ANY:
        return len(INPUT.buttons) > 0
    return button in INPUT.buttons

def mouse_check_button_pressed(button):
    return button in INPUT.buttons_pressed

def mouse_check_button_released(button):
    return button in INPUT.buttons_released

def mouse_x():
    return INPUT.position.x

def mouse_y():
    return INPUT.position.y

def mouse_position():
    return Vec2(INPUT.position.x, INPUT.position.y)

def mouse_delta():
    return Vec2(INPUT.delta.x, INPUT.delta.y)

def mouse_wheel():
    return INPUT.wheel

def mouse_velocity():
    return INPUT.delta * 60.0

def mouse_set_mode(mode):
    INPUT.mode = mode

def mouse_get_mode():
    return INPUT.mode

def joy_get_connected():
    return []

def joy_check_button(device, button):
    return False

def joy_get_axis(device, axis):
    return 0.0

def joy_start_vibration(device, weak, strong, duration=0.0):
    W.count("vibration")

def joy_stop_vibration(device):
    pass

def action_add(action, deadzone=0.2):
    if action not in INPUT.actions:
        INPUT.actions[action] = []

def action_add_key(action, key):
    INPUT.actions[action].append(key)

def action_add_mouse_button(action, button):
    action_add(action)

def action_exists(action):
    return action in INPUT.actions

def action_check(action):
    for key in INPUT.actions.get(action, []):
        if key in INPUT.held:
            return True
    return action in INPUT.pressed_actions

def action_check_pressed(action):
    for key in INPUT.actions.get(action, []):
        if key in INPUT.pressed:
            return True
    return False

def action_check_released(action):
    for key in INPUT.actions.get(action, []):
        if key in INPUT.released:
            return True
    return False

def action_strength(action):
    return 1.0 if action_check(action) else 0.0

def action_axis(negative, positive):
    return action_strength(positive) - action_strength(negative)

def action_vector(negative_x, positive_x, negative_y, positive_y, deadzone=-1.0):
    return Vec2(action_axis(negative_x, positive_x), action_axis(negative_y, positive_y))

def action_press(action, strength=1.0):
    INPUT.pressed_actions[action] = strength

def action_release(action):
    if action in INPUT.pressed_actions:
        del INPUT.pressed_actions[action]

def input_parse_key(key, pressed, modifiers=0):
    INPUT.key(key, pressed)

def input_parse_mouse_button(x, y, button, pressed, modifiers=0):
    INPUT.button(button, pressed)

def input_parse_mouse_motion(x, y):
    INPUT.position = Vec2(x, y)

def input_parse_mouse_wheel(x, y, delta_x, delta_y):
    INPUT.wheel = delta_y

def input_parse_action(action, pressed):
    ev = InputEvent(EVENT_ACTION)
    ev.action = action
    ev.pressed = pressed
    INPUT.events.append(ev)

# ------------------------------------------------------------------ time, audio, window

def delta_time():
    return W.delta

def physics_delta_time():
    return W.delta

def current_time():
    return W.frame * 1000 // 60

def current_time_usec():
    return W.frame * 1000000 // 60

def clock():
    return W.frame * W.delta

def frame_count():
    return W.frame

def fps():
    return 60.0

def time_scale():
    return W.time_scale

def set_time_scale(scale):
    W.time_scale = scale

def physics_interpolation_fraction():
    return 0.5

def set_bus_pitch(bus, pitch):
    W.count("bus_pitch")

def bus_pitch(bus):
    return 1.0

def set_bus_volume(bus, volume):
    W.count("bus_volume")

def set_bus_effect(bus, slot, effect):
    return True

def set_bus_reverb_preset(bus, preset):
    return True

def is_editor():
    return False

def window_set_fullscreen(on):
    W.count("fullscreen")

def window_is_fullscreen():
    return False

def window_get_size():
    return Vec2(1280, 720)

def window_set_vsync_mode(mode):
    W.count("vsync")

def os_get_name():
    return "Linux"

def user_dir():
    return "."

def create_timer(time_sec, callback, process_always=True, process_in_physics=False):
    W.tree._later.append([time_sec, callback])

# ------------------------------------------------------------------ HUD: counted, not drawn

def hud_width():
    return 1280.0

def hud_height():
    return 720.0

def hud_mouse():
    return mouse_position()

def hud_text(x, y, text, color=None, size=0, font=0):
    W.count("hud_text")

def hud_text_size(text, size=0, font=0):
    s = size if size > 0 else 16
    return Vec2(len(str(text)) * s * 0.5, s)

def hud_load_font(path, baked_size):
    return 1 + len(path) % 7

def hud_load_image(path):
    return 1 + len(path) % 31

def hud_image(image, x, y, width, height, degrees=0, u0=0, v0=0, u1=1, v1=1, color=None):
    W.count("hud_image")

def hud_rect(x, y, width, height, color=None, filled=True):
    W.count("hud_rect")

def hud_rect_outline(x, y, width, height, color=None, thickness=1):
    W.count("hud_rect")

def hud_rect_rounded(x, y, width, height, radius, color=None, thickness=0):
    W.count("hud_rect")

def hud_rect_gradient(x, y, width, height, top, bottom):
    W.count("hud_rect")

def hud_line(x0, y0, x1, y1, color=None, thickness=1):
    W.count("hud_line")

def hud_triangle(x0, y0, x1, y1, x2, y2, color=None):
    W.count("hud_shape")

def hud_circle(x, y, radius, color=None, thickness=0):
    W.count("hud_shape")

def hud_arc(x, y, radius, from_angle, to_angle, color=None, thickness=1):
    W.count("hud_shape")

# ------------------------------------------------------------------ math helpers

def is_valid(value):
    if isinstance(value, Node):
        return not value._e_dead
    return value is not None and not isinstance(value, int) and not isinstance(value, float)

def move_toward(from_, to, step):
    d = to - from_
    if (d if d >= 0 else -d) <= step:
        return to
    return from_ + (step if d > 0 else -step)

def quat_length(q):
    return math.sqrt(q.x * q.x + q.y * q.y + q.z * q.z + q.w * q.w)

def quat_dot(a, b):
    return a.x * b.x + a.y * b.y + a.z * b.z + a.w * b.w

def quat_normalized(q):
    n = quat_length(q)
    if n == 0.0:
        return Quat()
    return Quat(q.x / n, q.y / n, q.z / n, q.w / n)

def quat_inverse(q):
    n = quat_normalized(q)
    return Quat(-n.x, -n.y, -n.z, n.w)

def quat_mul(a, b):
    return Quat(a.w * b.x + a.x * b.w + a.y * b.z - a.z * b.y,
                a.w * b.y - a.x * b.z + a.y * b.w + a.z * b.x,
                a.w * b.z + a.x * b.y - a.y * b.x + a.z * b.w,
                a.w * b.w - a.x * b.x - a.y * b.y - a.z * b.z)

def quat_rotate(q, v):
    u = Vec3(q.x, q.y, q.z)
    return u * (2.0 * u.dot(v)) + v * (q.w * q.w - u.dot(u)) + u.cross(v) * (2.0 * q.w)

def quat_lerp(a, b, t):
    return quat_normalized(Quat(a.x + (b.x - a.x) * t, a.y + (b.y - a.y) * t, a.z + (b.z - a.z) * t, a.w + (b.w - a.w) * t))

def quat_slerp(a, b, t):
    return quat_lerp(a, b, t)

# ------------------------------------------------------------------ the physics world: a floor, boxes, body spheres

def make_boxes():
    rng = Rng(31)
    boxes = []
    for i in range(24):
        x = rng.uniform(-50.0, 50.0)
        z = rng.uniform(-50.0, 50.0)
        if -4.0 < x < 4.0 and -4.0 < z < 4.0:
            continue
        w = rng.uniform(1.0, 5.0)
        h = rng.uniform(1.0, 6.0)
        boxes.append([x - w, 0.0, z - w, x + w, h, z + w])
    return boxes

BOXES = make_boxes()

def slab(lo, hi, o, d, near, far):
    if d == 0.0:
        if o < lo or o > hi:
            return None
        return [near, far]
    a = (lo - o) / d
    b = (hi - o) / d
    if a > b:
        a, b = b, a
    near = a if a > near else near
    far = b if b < far else far
    if near > far:
        return None
    return [near, far]

def raycast(from_, to, mask=None, exclude=None, hit_back_faces=True, hit_from_inside=False):
    dx = to.x - from_.x
    dy = to.y - from_.y
    dz = to.z - from_.z
    length = math.sqrt(dx * dx + dy * dy + dz * dz)
    if length == 0.0:
        return None
    best = 2.0
    normal = Vec3(0.0, 1.0, 0.0)
    node = None
    if dy < 0.0 and from_.y >= 0.0 and to.y <= 0.0:
        best = from_.y / -dy
        node = W.tree._floor
    for b in BOXES:
        r = slab(b[0], b[3], from_.x, dx, 0.0, 1.0)
        if r is not None:
            r = slab(b[1], b[4], from_.y, dy, r[0], r[1])
        if r is not None:
            r = slab(b[2], b[5], from_.z, dz, r[0], r[1])
        if r is not None and r[0] < best and r[0] > 0.0:
            best = r[0]
            node = W.tree._floor
            normal = Vec3(-1.0 if dx > 0 else 1.0, 0.0, 0.0)
    for body in W.tree._bodies:
        if body is exclude or body._e_dead:
            continue
        p = body.global_position
        ox = p.x - from_.x
        oy = p.y + 0.6 - from_.y
        oz = p.z - from_.z
        t = (ox * dx + oy * dy + oz * dz) / (length * length)
        if t <= 0.0 or t >= best:
            continue
        cx = ox - dx * t
        cy = oy - dy * t
        cz = oz - dz * t
        if cx * cx + cy * cy + cz * cz < 0.5:
            best = t
            node = body
            normal = Vec3(-dx / length, -dy / length, -dz / length)
    if best > 1.0:
        return None
    return RayHit(node, Vec3(from_.x + dx * best, from_.y + dy * best, from_.z + dz * best), normal, length * best)

def overlap_sphere(center, radius, mask=None):
    found = []
    for body in W.tree._bodies:
        if not body._e_dead and (body.global_position - center).length_sq() <= (radius + 0.6) * (radius + 0.6):
            found.append(body)
    return found

def overlap_box(center, half_extents, mask=None):
    return overlap_sphere(center, half_extents.length())

# ------------------------------------------------------------------ the scene tree

def hook_name(node, name):
    if node._e_script_path == "" or node._e_disabled:
        return None
    if hasattr(node, "_" + name):
        return "_" + name
    return None

class SceneTree:
    def __init__(self):
        self._paused = False
        self._handled = False
        self._later = []
        self._bodies = []
        self._floor = None
        self._current_path = ""

    def get_root(self):
        return W.root

    def get_current_scene(self):
        return W.current_scene

    def _walk(self):
        out = []
        stack = [W.root]
        while stack:
            node = stack.pop()
            out.append(node)
            kids = node._e_children
            i = len(kids) - 1
            while i >= 0:
                stack.append(kids[i])
                i -= 1
        return out

    def get_nodes_in_group(self, group):
        return [n for n in self._walk() if group in n._e_groups]

    def get_first_node_in_group(self, group):
        for n in self._walk():
            if group in n._e_groups:
                return n
        return None

    def has_group(self, group):
        return self.get_first_node_in_group(group) is not None

    def get_node_count_in_group(self, group):
        return len(self.get_nodes_in_group(group))

    def get_node_count(self):
        return len(self._walk())

    def change_scene(self, path, transition="", seconds=0.5):
        W.pending_scene = path

    def change_scene_to_file(self, path, transition="", seconds=0.5):
        W.pending_scene = path

    def reload_current_scene(self):
        W.pending_scene = self._current_path
        return True

    def quit(self, code=0):
        W.count("quit")

    def set_paused(self, paused):
        self._paused = paused

    def is_paused(self):
        return self._paused

    def set_auto_accept_quit(self, enabled):
        pass

    def is_auto_accept_quit(self):
        return True

    def get_frame(self):
        return W.frame

    def set_input_as_handled(self):
        self._handled = True

    def get_process_delta_time(self):
        return W.delta

    def get_physics_process_delta_time(self):
        return W.delta

    def _fail(self, node, hook, error):
        node._e_disabled = True
        W.errors.append("E %d %s %s %s" % (W.frame, node.get_path(), hook, type(error).__name__))
        if W.trace:
            print("T", node.get_path(), hook, error)
            try:
                import traceback
                traceback.print_exc()
            except ImportError:
                pass

    def _call0(self, node, name):
        hook = hook_name(node, name)
        if hook is None:
            return
        try:
            getattr(node, hook)()
        except Exception as error:
            self._fail(node, hook, error)

    def _call1(self, node, name, arg):
        hook = hook_name(node, name)
        if hook is None:
            return
        try:
            getattr(node, hook)(arg)
        except Exception as error:
            self._fail(node, hook, error)

    def _call2(self, node, name, a, b):
        hook = hook_name(node, name)
        if hook is None:
            return
        try:
            getattr(node, hook)(a, b)
        except Exception as error:
            self._fail(node, hook, error)

    def _enter(self, node):
        parent = node._e_parent
        if parent is None or not parent._e_inside:
            return
        self._mark(node)
        self._ready(node)

    def _mark(self, node):
        node._e_inside = True
        if hasattr(node, "_e_sync"):
            node._e_sync()
        self._call0(node, "enter_tree")
        for child in list(node._e_children):
            self._mark(child)

    def _ready(self, node):
        if node._e_ready_done:
            return
        for child in list(node._e_children):
            self._ready(child)
        node._e_ready_done = True
        self._call0(node, "ready")

    def _leave(self, node):
        for child in list(node._e_children):
            self._leave(child)
        self._call0(node, "exit_tree")
        node._e_inside = False
        node._e_dead = True

    def _free(self, node):
        parent = node._e_parent
        if parent is None or node._e_dead:
            return
        self._leave(node)
        parent._e_children.remove(node)
        node._e_parent = None

    def _build(self, data, parent_path):
        source = data.get("instance", "")
        if source in W.scenes:
            node = self._build(W.scenes[source], source)
            node._e_scene_path = source
            if "name" in data:
                node._e_rename(data["name"])
        else:
            props = data.get("properties", {})
            class_name = data.get("class", "Node3D")
            node = node_new(class_name, data.get("name", class_name), props.get("script"))
            if source != "":
                node._e_open = True
        for group in data.get("groups", []):
            node.add_to_group(group)
        props = data.get("properties", {})
        for key in props:
            if key == "script":
                continue
            name = key.replace("/", "_")
            value = props[key]
            old = getattr(node, name, None)
            if isinstance(value, list):
                if isinstance(old, Vec3) and len(value) == 3:
                    value = Vec3(value[0], value[1], value[2])
                elif isinstance(old, Vec2) and len(value) == 2:
                    value = Vec2(value[0], value[1])
                elif isinstance(old, Color) and len(value) >= 3:
                    value = Color(value[0], value[1], value[2], value[3] if len(value) > 3 else 1.0)
                elif isinstance(old, Quat) and len(value) == 4:
                    value = Quat(value[0], value[1], value[2], value[3])
                else:
                    value = list(value)
            elif isinstance(old, float) and isinstance(value, int):
                value = float(value)
            setattr(node, name, value)
        for child in data.get("children", []):
            node._e_add(self._build(child, parent_path))
        return node

    def _instantiate(self, parent, path):
        data = W.scenes.get(path)
        if data is None:
            data = W.scenes.get("scenes/" + path)
        if data is None:
            node = node_new("Any", "asset")
            node._e_open = True
        else:
            node = self._build(data, path)
            node._e_scene_path = path
        parent._e_add(node)
        self._enter(node)
        return node

    def _load(self, path):
        if W.current_scene is not None:
            self._free(W.current_scene)
        self._current_path = path
        data = W.scenes.get(path, {"class": "Node3D", "name": "Main"})
        scene = self._build(data, path)
        scene._e_scene_path = path
        W.current_scene = scene
        W.root._e_add(scene)
        self._enter(scene)

    def _frame(self):
        W.frame += 1
        INPUT.step(W.frame)
        events = INPUT.events
        INPUT.events = []
        nodes = self._walk()
        for event in events:
            self._handled = False
            i = len(nodes) - 1
            while i >= 0 and not self._handled:
                node = nodes[i]
                if node._e_do_input and not node._e_dead:
                    self._call1(node, "input", event)
                i -= 1
        delta = W.delta * W.time_scale
        bodies = []
        areas = []
        for node in self._walk():
            if hasattr(node, "_e_integrate") or hasattr(node, "_e_on_floor"):
                bodies.append(node)
            elif hasattr(node, "_e_bodies"):
                areas.append(node)
        self._bodies = bodies
        for node in self._walk():
            if node._e_do_physics and not node._e_dead:
                self._call1(node, "physics_process", delta)
        for body in bodies:
            if hasattr(body, "_e_integrate") and not body._e_dead and not getattr(body, "freeze", False):
                body._e_integrate(delta)
        for area in areas:
            if area._e_dead:
                continue
            p = area.global_position
            now = [b for b in bodies if not b._e_dead and (b.global_position - p).length_sq() < 9.0]
            before = area._e_bodies
            area._e_bodies = now
            for body in now:
                if body not in before:
                    self._call1(area, "body_entered", body)
                    self._call1(body, "body_entered", area)
            for body in before:
                if body not in now:
                    self._call1(area, "body_exited", body)
        for node in self._walk():
            if node._e_do_process and not node._e_dead:
                self._call1(node, "process", delta)
            if hasattr(node, "_e_tick"):
                node._e_tick(delta)
        fired = W.timers
        W.timers = []
        for timer in fired:
            target = timer
            while target is not None and target._e_script_path == "":
                target = target._e_parent
            if target is not None:
                self._call1(target, "timeout", timer)
        later = self._later
        self._later = []
        for item in later:
            item[0] -= delta
            if item[0] <= 0.0:
                try:
                    item[1]()
                except Exception as error:
                    W.errors.append("E %d timer %s" % (W.frame, type(error).__name__))
            else:
                self._later.append(item)
        queued = W.free_queue
        W.free_queue = []
        for node in queued:
            self._free(node)
        if W.pending_scene is not None:
            path = W.pending_scene
            W.pending_scene = None
            if path not in W.scenes and "scenes/" + path in W.scenes:
                path = "scenes/" + path
            self._load(path)
        for node in self._walk():
            if hasattr(node, "_e_sync"):
                node._e_sync()

# ------------------------------------------------------------------ state hashes

def text_of(v, depth):
    if v is None:
        return "N"
    kind = type(v).__name__
    if kind == "bool":
        return "T" if v else "F"
    if kind == "int":
        return str(v)
    if kind == "float":
        return repr(v)
    if kind == "str":
        return "'" + v
    if kind == "list" or kind == "tuple":
        if depth > 3:
            return "[" + str(len(v))
        return "[" + ",".join([text_of(x, depth + 1) for x in v]) + "]"
    if kind == "dict":
        if depth > 3:
            return "{" + str(len(v))
        return "{" + ",".join([text_of(k, depth + 1) + ":" + text_of(v[k], depth + 1) for k in v]) + "}"
    if kind == "set":
        return "s" + ",".join(sorted([text_of(x, depth + 1) for x in v]))
    if isinstance(v, Node):
        return "@" + name_of(v)
    if isinstance(v, Vec3):
        return "V" + repr(v.x) + "," + repr(v.y) + "," + repr(v.z)
    if isinstance(v, Vec2):
        return "W" + repr(v.x) + "," + repr(v.y)
    if kind == "Random":
        return kind
    if callable(v):
        return "fn"
    if depth > 2:
        return kind
    return kind + attributes(v, depth + 1)

def attributes(obj, depth):
    parts = []
    for name in sorted(dir(obj)):
        if name.startswith("__") or name == "_e_children" or name == "_e_parent":
            continue
        value = getattr(obj, name)
        # None is left out: zenpy lists a field that was never assigned, as None (bugs.md 134)
        if value is None or callable(value):
            continue
        parts.append(name + "=" + text_of(value, depth))
    return "(" + ";".join(parts) + ")"

def fnv(text):
    h = 2166136261
    for ch in text:
        c = ord(ch)
        if c < 128:
            h = ((h ^ c) * 16777619) % 4294967296
    return h

def checkpoint(tree, out, detail):
    count = 0
    for node in tree._walk():
        if node._e_script_path == "":
            continue
        count += 1
        text = attributes(node, 0)
        out.append("S %d %s %s %d" % (W.frame, node.get_path(), type(node).__name__, fnv(text)))
        if detail:
            out.append("D " + node.get_path() + " " + text)
    keys = sorted(W.counts)
    out.append("C %d nodes=%d scripted=%d %s" % (W.frame, tree.get_node_count(), count,
                                                   " ".join(["%s=%d" % (k, W.counts[k]) for k in keys])))

def run_game(scripts, script_vars, scenes, main_scene, extra, frames, every, detail=0):
    W.scripts = scripts
    W.script_vars = script_vars
    W.scenes = scenes
    tree = SceneTree()
    W.tree = tree
    W.root = node_new("Node", "root")
    W.root._e_inside = True
    W.root._e_ready_done = True
    tree._floor = node_new("StaticBody3D", "Floor")
    tree._load(main_scene)
    # scripts no scene attaches (created by code, or by another scene): one node each, beside the scene
    for item in extra:
        node = node_new(item[1], "x_" + item[2], item[0])
        node._e_open = True
        W.current_scene._e_add(node)
        tree._enter(node)
    shown = 0
    for i in range(frames):
        tree._frame()
        if W.frame % every == 0 or (detail and W.frame == detail):
            out = []
            checkpoint(tree, out, detail and W.frame == detail)
            for line in W.errors[shown:]:
                print(line)
            shown = len(W.errors)
            for line in out:
                print(line)
    for line in W.errors[shown:]:
        print(line)
