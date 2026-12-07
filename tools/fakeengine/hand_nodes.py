# Behaviour of the fake engine's node classes. Not imported: gen_api.py copies these methods into the classes it
# generates (p3d_nodes.py) and stubs every other method of API.md. `_e_init_<Class>` runs for the class and its
# subclasses. Engine properties are made with _e_set in the generated `_e_defaults`.


def node_new(class_name, name, script=None):
    cls = W.scripts.get(script) if script else None
    scripted = cls is not None
    if cls is None:
        cls = CLASSES.get(class_name, AnyNode)
    node = cls()
    node._e_setup(name, class_name)
    if scripted:
        node._e_script_path = script
        for var in W.script_vars.get(script, []):
            setattr(node, var, getattr(cls, var))
    return node


# An engine property. A script method with its name wins, as in the engine (and zenpy refuses an attribute that would
# hide a method), so the property is not set on that node.
def _e_set(node, name, value):
    if not callable(getattr(type(node), name, None)):
        setattr(node, name, value)


def name_of(node):
    name = node.name
    return name if isinstance(name, str) else node._e_name


def flat(v):
    return Vec3(v.x, v.y, v.z)


class Node:
    def _e_setup(self, name, class_name):
        self._e_uid = W.next_uid()
        self._e_cls = class_name
        self._e_parent = None
        self._e_children = []
        self._e_groups = []
        self._e_queued = False
        self._e_dead = False
        self._e_inside = False
        self._e_ready_done = False
        self._e_do_process = True
        self._e_do_physics = True
        self._e_do_input = True
        self._e_script_path = ""
        self._e_disabled = False
        self._e_open = False
        self._e_scene_path = ""
        self._e_owner = None
        self._e_defaults()
        _e_set(self, "name", name)
        self._e_name = name

    def _e_add(self, child):
        base = name_of(child)
        wanted = base
        n = 2
        while self._e_child_named(wanted) is not None:
            wanted = base + str(n)
            n += 1
        if wanted != base:
            child._e_rename(wanted)
        child._e_parent = self
        self._e_children.append(child)

    def _e_child_named(self, name):
        for c in self._e_children:
            if name_of(c) == name:
                return c
        return None

    def _e_grow(self, name):
        child = node_new("Any", name)
        child._e_open = True
        self._e_add(child)
        child._e_inside = self._e_inside
        child._e_ready_done = True
        return child

    def _e_rename(self, name):
        self._e_name = name
        if isinstance(getattr(self, "name", None), str):
            _e_set(self, "name", name)

    def get_name(self):
        return name_of(self)

    def set_name(self, name):
        self._e_rename(name)

    def get_parent(self):
        return self._e_parent

    def get_child_count(self):
        return len(self._e_children)

    def get_child(self, index):
        if index < 0 or index >= len(self._e_children):
            return None
        return self._e_children[index]

    def get_children(self):
        return list(self._e_children)

    def get_index(self):
        if self._e_parent is None:
            return 0
        return self._e_parent._e_children.index(self)

    def get_node(self, path):
        node = self
        if path.startswith("/"):
            node = W.root
            path = path[1:]
            if path.startswith("root"):
                path = path[4:]
        for part in path.split("/"):
            if part == "" or part == ".":
                continue
            if part == "..":
                node = node._e_parent
            else:
                found = node._e_child_named(part)
                if found is None and node._e_open:
                    found = node._e_grow(part)
                node = found
            if node is None:
                return None
        return node

    def find_child(self, name, recursive=True):
        found = self._e_child_named(name)
        if found is None and recursive:
            for c in self._e_children:
                found = c._e_search(name)
                if found is not None:
                    break
        if found is None and self._e_open:
            found = self._e_grow(name)
        return found

    def _e_search(self, name):
        found = self._e_child_named(name)
        if found is not None:
            return found
        for c in self._e_children:
            found = c._e_search(name)
            if found is not None:
                return found
        return None

    def create_child(self, class_name, script=None):
        node = node_new(class_name, class_name, script)
        self._e_add(node)
        W.tree._enter(node)
        return node

    def instantiate(self, path):
        return W.tree._instantiate(self, path)

    def queue_free(self):
        if not self._e_queued:
            self._e_queued = True
            W.free_queue.append(self)

    def is_queued_for_deletion(self):
        return self._e_queued

    def add_to_group(self, group):
        if group not in self._e_groups:
            self._e_groups.append(group)

    def remove_from_group(self, group):
        if group in self._e_groups:
            self._e_groups.remove(group)

    def is_in_group(self, group):
        return group in self._e_groups

    def get_groups(self):
        return list(self._e_groups)

    def get_tree(self):
        return W.tree

    def is_inside_tree(self):
        return self._e_inside

    def is_ready(self):
        return self._e_ready_done

    def set_process(self, enabled):
        self._e_do_process = enabled

    def is_processing(self):
        return self._e_do_process

    def set_physics_process(self, enabled):
        self._e_do_physics = enabled

    def is_physics_processing(self):
        return self._e_do_physics

    def set_process_input(self, enabled):
        self._e_do_input = enabled

    def is_processing_input(self):
        return self._e_do_input

    def can_process(self):
        return not W.tree.is_paused()

    def is_enabled(self):
        return True

    def get_path(self):
        parts = []
        node = self
        while node is not None and node is not W.root:
            parts.append(name_of(node))
            node = node._e_parent
        parts.reverse()
        return "/root/" + "/".join(parts)

    def get_class(self):
        return self._e_cls

    def is_class(self, name):
        cls = self._e_cls
        while cls != "":
            if cls == name:
                return True
            cls = PARENTS.get(cls, "")
        return False

    def reparent(self, parent):
        if self._e_parent is not None:
            self._e_parent._e_children.remove(self)
        parent._e_add(self)
        return True

    def get_script(self):
        return self._e_script_path

    def get(self, name):
        return getattr(self, name.replace("/", "_"), None)

    def set(self, name, value):
        setattr(self, name.replace("/", "_"), value)

    def move_child(self, child, to_index):
        self._e_children.remove(child)
        self._e_children.insert(to_index, child)

    def get_path_to(self, node):
        mine = []
        n = self
        while n is not None:
            mine.append(n)
            n = n._e_parent
        down = []
        n = node
        while n is not None and n not in mine:
            down.append(name_of(n))
            n = n._e_parent
        up = [".."] * (mine.index(n) if n is not None else len(mine))
        down.reverse()
        path = "/".join(up + down)
        return path if path != "" else "."

    def is_ancestor_of(self, node):
        n = node._e_parent
        while n is not None:
            if n is self:
                return True
            n = n._e_parent
        return False

    def get_owner(self):
        return self._e_owner

    def is_instance(self):
        return self._e_scene_path != ""

    def get_scene_file_path(self):
        return self._e_scene_path

    def get_process_delta_time(self):
        return W.delta

    def get_physics_process_delta_time(self):
        return W.delta

    def tr(self, message, context=""):
        return message

    def atr(self, message, context=""):
        return message


class Node3D:
    def _e_init_Node3D(self):
        self._e_gx = 0.0
        self._e_gy = 0.0
        self._e_gz = 0.0
        self._e_rx = 0.0
        self._e_ry = 0.0
        self._e_rz = 0.0

    def _e_parent_origin(self):
        p = self._e_parent
        while p is not None:
            if hasattr(p, "_e_gx"):
                return p.global_position
            p = p._e_parent
        return Vec3()

    def _e_sync(self):
        base = self._e_parent_origin()
        g = self.global_position
        if g.x != self._e_gx or g.y != self._e_gy or g.z != self._e_gz:
            self.position = Vec3(g.x - base.x, g.y - base.y, g.z - base.z)
        else:
            p = self.position
            g = Vec3(base.x + p.x, base.y + p.y, base.z + p.z)
            self.global_position = g
        self._e_gx = g.x
        self._e_gy = g.y
        self._e_gz = g.z
        d = self.rotation_degrees
        if d.x != self._e_rx or d.y != self._e_ry or d.z != self._e_rz:
            self.rotation = Vec3(math.radians(d.x), math.radians(d.y), math.radians(d.z))
        else:
            r = self.rotation
            d = Vec3(math.degrees(r.x), math.degrees(r.y), math.degrees(r.z))
            self.rotation_degrees = d
        self._e_rx = d.x
        self._e_ry = d.y
        self._e_rz = d.z
        self.global_rotation = flat(self.rotation)
        self.global_rotation_degrees = flat(d)

    def _e_move(self, offset):
        p = self.position
        self.position = Vec3(p.x + offset.x, p.y + offset.y, p.z + offset.z)
        self._e_sync()

    def _e_turn(self, x, y, z):
        r = self.rotation
        self.rotation = Vec3(r.x + x, r.y + y, r.z + z)
        self._e_sync()

    def translate(self, offset):
        self._e_move(offset)

    def global_translate(self, offset):
        self._e_move(offset)

    def translate_object_local(self, offset):
        self._e_move(self._e_spin(offset))

    def rotate(self, axis, angle):
        self._e_turn(axis.x * angle, axis.y * angle, axis.z * angle)

    def rotate_x(self, angle):
        self._e_turn(angle, 0.0, 0.0)

    def rotate_y(self, angle):
        self._e_turn(0.0, angle, 0.0)

    def rotate_z(self, angle):
        self._e_turn(0.0, 0.0, angle)

    def yaw(self, degrees):
        self._e_turn(0.0, math.radians(degrees), 0.0)

    def pitch(self, degrees):
        self._e_turn(math.radians(degrees), 0.0, 0.0)

    def roll(self, degrees):
        self._e_turn(0.0, 0.0, math.radians(degrees))

    def _e_spin(self, v):
        a = self.rotation.y
        c = math.cos(a)
        s = math.sin(a)
        return Vec3(v.x * c + v.z * s, v.y, -v.x * s + v.z * c)

    def forward(self):
        r = self.rotation
        return Vec3(-math.sin(r.y) * math.cos(r.x), math.sin(r.x), -math.cos(r.y) * math.cos(r.x))

    def right(self):
        a = self.rotation.y
        return Vec3(math.cos(a), 0.0, -math.sin(a))

    def up(self):
        return Vec3(0.0, 1.0, 0.0)

    def move_forward(self, distance):
        self._e_move(self.forward() * distance)

    def move_right(self, distance):
        self._e_move(self.right() * distance)

    def move_up(self, distance):
        self._e_move(Vec3(0.0, distance, 0.0))

    def look_at(self, target, up=None):
        g = self.global_position
        dx = target.x - g.x
        dy = target.y - g.y
        dz = target.z - g.z
        flat_len = math.sqrt(dx * dx + dz * dz)
        if flat_len == 0.0 and dy == 0.0:
            return
        self.rotation = Vec3(math.atan2(dy, flat_len), math.atan2(-dx, -dz), 0.0)
        self._e_sync()

    def look_at_from_position(self, position, target, up=None):
        self.global_position = flat(position)
        self._e_sync()
        self.look_at(target)

    def to_global(self, point):
        return self.global_position + self._e_spin(point)

    def to_local(self, point):
        d = point - self.global_position
        a = -self.rotation.y
        c = math.cos(a)
        s = math.sin(a)
        return Vec3(d.x * c + d.z * s, d.y, -d.x * s + d.z * c)

    def show(self):
        self.visible = True

    def hide(self):
        self.visible = False

    def is_visible_in_tree(self):
        return self.visible


class CharacterBody3D:
    def _e_init_CharacterBody3D(self):
        self._e_on_floor = False
        self._e_on_wall = False

    def set_velocity(self, velocity):
        self.velocity = flat(velocity)

    def get_velocity(self):
        return flat(self.velocity)

    def move_and_slide(self, delta_time=0.0):
        dt = delta_time if delta_time > 0.0 else W.delta
        v = self.velocity
        p = self.position
        x = p.x + v.x * dt
        y = p.y + v.y * dt
        z = p.z + v.z * dt
        self._e_on_floor = y <= 0.0
        if y <= 0.0:
            y = 0.0
            if v.y < 0.0:
                self.velocity = Vec3(v.x, 0.0, v.z)
        self._e_on_wall = x < -60.0 or x > 60.0 or z < -60.0 or z > 60.0
        x = -60.0 if x < -60.0 else (60.0 if x > 60.0 else x)
        z = -60.0 if z < -60.0 else (60.0 if z > 60.0 else z)
        self.position = Vec3(x, y, z)
        self._e_sync()
        return self._e_on_floor or self._e_on_wall

    def is_on_floor(self):
        return self._e_on_floor

    def is_on_floor_only(self):
        return self._e_on_floor and not self._e_on_wall

    def is_on_wall(self):
        return self._e_on_wall

    def is_on_wall_only(self):
        return self._e_on_wall and not self._e_on_floor

    def is_on_ceiling(self):
        return False

    def get_floor_normal(self):
        return Vec3(0.0, 1.0, 0.0)

    def get_wall_normal(self):
        return Vec3(1.0, 0.0, 0.0)

    def get_real_velocity(self):
        return flat(self.velocity)

    def is_near_ground(self, distance):
        return self.position.y <= distance


class RigidBody3D:
    def _e_init_RigidBody3D(self):
        self._e_lv = Vec3()
        self._e_av = Vec3()

    def set_linear_velocity(self, velocity):
        self._e_lv = flat(velocity)

    def get_linear_velocity(self):
        return flat(self._e_lv)

    def set_angular_velocity(self, velocity):
        self._e_av = flat(velocity)

    def get_angular_velocity(self):
        return flat(self._e_av)

    def apply_central_impulse(self, impulse):
        m = self.mass if self.mass > 0.0 else 1.0
        self._e_lv = self._e_lv + impulse / m

    def apply_impulse(self, impulse, offset=None):
        self.apply_central_impulse(impulse)

    def apply_central_force(self, force):
        m = self.mass if self.mass > 0.0 else 1.0
        self._e_lv = self._e_lv + force * (W.delta / m)

    def apply_force(self, force, offset=None):
        self.apply_central_force(force)

    def apply_torque(self, torque):
        self._e_av = self._e_av + torque * W.delta * 0.001

    def apply_torque_impulse(self, impulse):
        self._e_av = self._e_av + impulse * 0.001

    def get_velocity_at_position(self, global_position):
        return flat(self._e_lv)

    def _e_drive(self, dt):
        pass

    def _e_integrate(self, dt):
        self._e_drive(dt)
        v = self._e_lv
        p = self.position
        vy = v.y - 9.8 * dt
        x = p.x + v.x * dt
        y = p.y + vy * dt
        z = p.z + v.z * dt
        if y <= 0.0:
            y = 0.0
            vy = -vy * 0.25 if vy < -2.0 else 0.0
        vx = v.x * 0.995
        vz = v.z * 0.995
        if x < -80.0 or x > 80.0:
            vx = -vx * 0.5
            x = -80.0 if x < 0.0 else 80.0
        if z < -80.0 or z > 80.0:
            vz = -vz * 0.5
            z = -80.0 if z < 0.0 else 80.0
        self._e_lv = Vec3(vx, vy, vz)
        self.position = Vec3(x, y, z)
        a = self._e_av
        self.rotation = Vec3(self.rotation.x, self.rotation.y + a.y * dt, self.rotation.z)
        self._e_av = a * 0.98
        self._e_sync()


class GroundVehicle3D:
    def _e_drive(self, dt):
        f = self.forward()
        speed = self._e_lv.dot(f)
        speed += float(self.throttle) * 14.0 * dt - float(self.brake) * 0.4 * speed * dt
        speed = speed * 0.998
        speed = -12.0 if speed < -12.0 else (70.0 if speed > 70.0 else speed)
        r = self.rotation
        self.rotation = Vec3(r.x, r.y + float(self.steering) * dt, r.z)
        f = self.forward()
        self._e_lv = Vec3(f.x * speed, self._e_lv.y, f.z * speed)

    def get_speed_kmh(self):
        return self._e_lv.length() * 3.6

    def get_forward_speed(self):
        return self._e_lv.dot(self.forward())

    def get_rpm(self):
        return 900.0 + (self._e_lv.length() % 12.0) * 600.0

    def get_gear(self):
        if self.get_forward_speed() < -0.5:
            return -1
        gear = 1 + int(self._e_lv.length() / 12.0)
        return gear if gear < 6 else 6

    def get_wheel_count(self):
        return 4

    def is_wheel_in_contact(self, wheel):
        return self.position.y < 0.4

    def is_reversing(self):
        return self.get_forward_speed() < -0.5


class Motorcycle3D:
    def _e_drive(self, dt):
        f = self.forward()
        speed = self._e_lv.dot(f)
        speed += float(self.throttle) * 16.0 * dt - (float(self.front_brake) + float(self.rear_brake)) * 14.0 * dt
        speed = speed * 0.998
        speed = 0.0 if speed < 0.0 else (75.0 if speed > 75.0 else speed)
        r = self.rotation
        self.rotation = Vec3(r.x, r.y + float(self.lean) * dt, r.z)
        f = self.forward()
        self._e_lv = Vec3(f.x * speed, self._e_lv.y, f.z * speed)

    def get_speed_kmh(self):
        return self._e_lv.length() * 3.6


class VehicleBody3D:
    def _e_drive(self, dt):
        f = self.forward()
        speed = self._e_lv.dot(f)
        speed += float(self.engine_force) * 0.01 * dt - float(self.brake) * 0.05 * dt
        speed = -12.0 if speed < -12.0 else (70.0 if speed > 70.0 else speed * 0.998)
        r = self.rotation
        self.rotation = Vec3(r.x, r.y + float(self.steering) * dt, r.z)
        f = self.forward()
        self._e_lv = Vec3(f.x * speed, self._e_lv.y, f.z * speed)

    def get_speed_kmh(self):
        return self._e_lv.length() * 3.6


class Area3D:
    def _e_init_Area3D(self):
        self._e_bodies = []

    def get_overlapping_bodies(self):
        return list(self._e_bodies)

    def has_overlapping_bodies(self):
        return len(self._e_bodies) > 0

    def overlaps_body(self, body):
        return body in self._e_bodies


class Camera3D:
    def make_current(self):
        self.current = True

    def is_current(self):
        return True

    def project_ray_origin(self, point):
        return flat(self.global_position)

    def project_ray_normal(self, point):
        f = self.forward()
        r = self.right()
        return (f + r * ((point.x - 640.0) / 900.0) + Vec3(0.0, (360.0 - point.y) / 900.0, 0.0)).normalized()

    def project_ray(self, point):
        return Ray(self.project_ray_origin(point), self.project_ray_normal(point))

    def project_mouse_ray(self):
        return self.project_ray(Vec2(640.0, 360.0))

    def unproject_position(self, position):
        d = position - self.global_position
        depth = d.dot(self.forward())
        if depth < 0.1:
            depth = 0.1
        return Vec2(640.0 + d.dot(self.right()) / depth * 600.0, 360.0 - d.y / depth * 600.0)

    def is_position_behind(self, position):
        return (position - self.global_position).dot(self.forward()) < 0.0

    def is_position_in_frustum(self, position):
        return not self.is_position_behind(position)

    def project_position(self, point, depth):
        return self.project_ray_origin(point) + self.project_ray_normal(point) * depth


class Skeleton3D:
    def get_bone_count(self):
        return 64

    def find_bone(self, name):
        n = 0
        for ch in name:
            n = (n * 31 + ord(ch)) % 64
        return n

    def get_bone_name(self, bone):
        return "bone" + str(bone)

    def get_bone_parent(self, bone):
        return bone - 1

    def get_bone_world_position(self, bone):
        return self.global_position + Vec3(0.0, 0.025 * bone, 0.0)


class AnimationPlayer:
    def _e_init_AnimationPlayer(self):
        self._e_anim = ""
        self._e_anim_time = 0.0
        self._e_anim_on = False
        self._e_anim_next = {}
        self._e_anim_loops = {}

    def _e_anim_length(self, name):
        return 0.5 + (len(name) % 4) * 0.4

    def play(self, name="", custom_blend=-1.0, custom_speed=1.0, from_end=False):
        if name != "" and name != self._e_anim:
            self._e_anim = name
            self._e_anim_time = 0.0
        self._e_anim_on = True
        return True

    def stop(self, keep_state=False):
        self._e_anim_on = False

    def pause(self):
        self._e_anim_on = False

    def seek(self, time, update=False):
        self._e_anim_time = time

    def is_playing(self):
        return self._e_anim_on

    def has_animation(self, name):
        return True

    def get_current_animation(self):
        return self._e_anim

    def get_assigned_animation(self):
        return self._e_anim

    def get_current_animation_position(self):
        return self._e_anim_time

    def get_current_animation_length(self):
        return self._e_anim_length(self._e_anim)

    def animation_set_next(self, animation, next):
        self._e_anim_next[animation] = next

    def set_animation_loop(self, name, loop):
        self._e_anim_loops[name] = loop

    def _e_tick(self, dt):
        if not self._e_anim_on:
            return
        self._e_anim_time += dt
        length = self._e_anim_length(self._e_anim)
        if self._e_anim_time >= length:
            if self._e_anim_loops.get(self._e_anim, False):
                self._e_anim_time -= length
            elif self._e_anim in self._e_anim_next:
                self._e_anim = self._e_anim_next[self._e_anim]
                self._e_anim_time = 0.0
            else:
                self._e_anim_on = False


class AudioStreamPlayer3D:
    def _e_init_AudioStreamPlayer3D(self):
        self._e_left = 0.0

    def play(self):
        W.count("sounds")
        self._e_left = 0.4
        return True

    def stop(self):
        self._e_left = 0.0

    def is_playing(self):
        return self._e_left > 0.0

    def _e_tick(self, dt):
        if self._e_left > 0.0:
            self._e_left -= dt


class AudioStreamPlayer:
    def _e_init_AudioStreamPlayer(self):
        self._e_left = 0.0

    def play(self):
        W.count("sounds")
        self._e_left = 0.4
        return True

    def stop(self):
        self._e_left = 0.0

    def is_playing(self):
        return self._e_left > 0.0

    def _e_tick(self, dt):
        if self._e_left > 0.0:
            self._e_left -= dt


class Path3D:
    def sample_baked(self, offset, cubic=False):
        a = offset / 125.66370614359172 * 6.283185307179586
        return Vec3(math.cos(a) * 20.0, 0.0, math.sin(a) * 20.0)

    def get_baked_length(self):
        return 125.66370614359172

    def get_closest_offset(self, to_point):
        a = math.atan2(to_point.z, to_point.x)
        if a < 0.0:
            a += 6.283185307179586
        return a * 20.0

    def get_closest_point(self, to_point):
        return self.sample_baked(self.get_closest_offset(to_point))


class Terrain3D:
    def get_world_height_at(self, position):
        return math.sin(position.x * 0.05) * math.cos(position.z * 0.05)

    def get_height_at(self, x, z=None):
        if z is None:
            return self.get_world_height_at(x)
        return math.sin(x * 0.05) * math.cos(z * 0.05)

    def get_normal_at(self, position):
        return Vec3(0.0, 1.0, 0.0)


class Timer:
    def _e_init_Timer(self):
        self._e_running = False
        self._e_started = False

    def start(self, time=-1.0):
        if time > 0.0:
            self.wait_time = time
        self.time_left = float(self.wait_time) if self.wait_time > 0.0 else 1.0
        self._e_running = True
        self._e_started = True

    def stop(self):
        self._e_running = False
        self._e_started = True
        self.time_left = 0.0

    def is_stopped(self):
        return not self._e_running

    def _e_tick(self, dt):
        if not self._e_started and self.autostart:
            self.start()
        if not self._e_running or self.paused:
            return
        self.time_left -= dt
        if self.time_left <= 0.0:
            if self.one_shot:
                self._e_running = False
                self.time_left = 0.0
            else:
                self.time_left += self.wait_time if self.wait_time > 0.0 else 1.0
            W.timers.append(self)
