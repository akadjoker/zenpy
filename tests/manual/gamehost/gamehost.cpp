/*
** gamehost.cpp -- a windowless game engine in the prisma3d / Godot model, to run deterministic game apps written in
** zenpy and find the bugs a game meets: scene changes, nodes made and freed every frame, signals, errors inside
** callbacks, one VM per scene or one for the whole game.
**
** Built from the mock in tests/cpp/test_node_engine.cpp (Node / Node3D / SceneTree, the ObjectDB, scripts attached
** with make_instance_borrowed, freed nodes tombstoned), plus: scenes read from text files, scripts read from disk,
** Body3D with box collisions and body_entered, Sound / Particles that only count, MeshInstance3D with a Color,
** groups, get_tree() with change_scene / instantiate / meta, recorded input, fixed delta, errors reported and the
** game going on, and a digest.
**
**   gamehost [--frames N] [--digest-every N] [--input FILE] [--vm-per-scene] [--seed S] [--mem] [--collect]
**            [--digest-keys a,b,c] [--lenient] [--reload-at F:file=src] [--reload-every N:file=src,...]
**            [--editor file:Class] GAME_DIR SCENE
** --mem prints the RSS and the GC heap ten times; --collect runs a full collection between the phases of every frame;
** --digest-keys puts the host's node counters and those metas in the digest line instead of the pong's; --editor runs
** a second VM (an editor) that can reload scripts in the game VM and hold references to its instances.
**
** Scene file: one node per line, `#` comments.
**   <path> <Type> <script.py:Class | -> [key=value ...]
** The first line is the scene root; a path is the parent's path plus "/name". Keys: position, rotation, scale,
** size (Body3D half extents), velocity (x,y,z); mode (rigid | kinematic | static); bounce (0/1); layer, mask; color (r,g,b,a);
** fov; group (repeatable); @field=value sets a script field (int, float or string) after the script is attached.
**
** Input file: `repeat P` (frames counted modulo P) and lines `FROM TO KEY` (KEY held on frames FROM..TO-1).
*/

#include "vm.h"
#include "compiler.h"
#include "module.h"
#include "memory.h"
#include "zen_bind.hpp"

#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <map>
#include <memory>
#include <set>
#include <string>
#include <unordered_map>
#include <vector>

using namespace zen;
using zen::bind::ClassOf;
using zen::bind::def_class;
using zen::bind::def_fn;

/* =========================================================
** Errors from the VM
** ========================================================= */
static std::string g_errbuf;
static void capture_err(const char *s, int len, void *) { g_errbuf.append(s, (size_t)len); }
static void capture_print(const char *s, int len, void *) { fwrite(s, 1, (size_t)len, stdout); }

/* "file:line: message" from a traceback: the message is the first line, the place the first `File "x", line N`
** (the innermost frame comes first) */
static std::string error_place(const std::string &text)
{
    std::string msg = text.substr(0, text.find('\n'));
    std::string where = "?";
    size_t at = text.find("File \"");
    if (at != std::string::npos)
    {
        size_t q = text.find('"', at + 6);
        size_t l = text.find("line ", q);
        if (q != std::string::npos && l != std::string::npos)
            where = text.substr(at + 6, q - at - 6) + ":" + std::to_string(atoi(text.c_str() + l + 5));
    }
    return where + ": " + msg;
}

/* =========================================================
** The engine
** ========================================================= */
struct Node;
struct Host;
struct SceneTree;
struct World;
static World *g_world = nullptr;
static Host *g_host = nullptr; /* the live VM's host */

struct ScriptInstance
{
    Value inst = val_nil(); /* kept alive by Host::objectdb */
    bool has_ready = false, has_process = false, has_physics = false, has_body_entered = false;
    std::string file, cls; /* where the class came from: what reload_script() looks for */
};

struct SignalConn
{
    std::string name;
    zen::Ref cb;
    uint64_t serial = 0; /* an emit skips a listener disconnected while it runs, as Godot 4 does */
    /* connect_by_name (Godot's object + method name): cb is empty, the method is looked up on the node's current
    ** instance at each emit, so a reloaded script's new method runs */
    uint64_t target = 0;
    std::string method;
};
static uint64_t g_next_conn = 1;

struct Colorf
{
    float r = 1, g = 1, b = 1, a = 1;
};

static uint64_t g_next_id = 1;
static long g_nodes_alive = 0, g_nodes_made = 0, g_nodes_freed = 0;
/* the nodes the engine registers (by_id): the digest counts these. A node a script makes with Node3D() and never
** adds to the tree is freed by the collector, at a time that depends on the VM mode and the GC, so it is left out. */
static long g_tree_made = 0, g_tree_freed = 0;

struct Node
{
    uint64_t id;
    std::string name;
    Node *parent = nullptr;
    std::vector<Node *> children;
    std::set<std::string> groups;
    bool processing = true;
    bool ready_done = false;
    bool in_tree = false;
    bool gc_owned = false; /* made by a script with Node3D() and not in a tree: its wrapper owns it */
    bool queued = false;
    ScriptInstance *script = nullptr;
    std::vector<SignalConn> conns;

    Node() : id(g_next_id++) { g_nodes_alive++; g_nodes_made++; }
    virtual ~Node();
    virtual ObjClass *engineClass() const;
    virtual const char *typeName() const { return "Node"; }

    void addChild(Node *c);
    void removeChild(Node *c);
    Node *findChild(const char *n) const
    {
        for (Node *c : children)
            if (c->name == n) return c;
        for (Node *c : children)
            if (Node *r = c->findChild(n)) return r;
        return nullptr;
    }
    Node *getNode(const char *path) const
    {
        const Node *cur = this;
        std::string p = path;
        size_t i = 0;
        while (cur && i <= p.size())
        {
            size_t j = p.find('/', i);
            std::string part = p.substr(i, j == std::string::npos ? std::string::npos : j - i);
            if (part == "..") cur = cur->parent;
            else if (!part.empty() && part != ".")
            {
                const Node *nx = nullptr;
                for (Node *c : cur->children)
                    if (c->name == part) { nx = c; break; }
                cur = nx;
            }
            if (j == std::string::npos) break;
            i = j + 1;
        }
        return (Node *)cur;
    }
    void queueFree();
    void emit(const char *signal, const Value *args, int nargs);
};

struct Node3D : Node
{
    Vec3f position{0, 0, 0}, rotation{0, 0, 0}, scale{1, 1, 1};
    ObjClass *engineClass() const override;
    const char *typeName() const override { return "Node3D"; }
    Vec3f globalPosition() const
    {
        Vec3f p = position;
        for (Node *n = parent; n; n = n->parent)
            if (Node3D *n3 = dynamic_cast<Node3D *>(n))
            {
                p.x += n3->position.x; p.y += n3->position.y; p.z += n3->position.z;
            }
        return p;
    }
};

enum BodyMode { BODY_RIGID = 0, BODY_KINEMATIC = 1, BODY_STATIC = 2 };
struct Body3D : Node3D
{
    Vec3f velocity{0, 0, 0}, size{0.5f, 0.5f, 0.5f};
    int mode = BODY_RIGID;
    int layer = 1, mask = 1; /* two bodies meet when one's mask has the other's layer */
    bool bounce = false;
    ObjClass *engineClass() const override;
    const char *typeName() const override { return "Body3D"; }
};

struct Camera3D : Node3D
{
    float fov = 70;
    ObjClass *engineClass() const override;
    const char *typeName() const override { return "Camera3D"; }
};

struct MeshInstance3D : Node3D
{
    Colorf color;
    ObjClass *engineClass() const override;
    const char *typeName() const override { return "MeshInstance3D"; }
};

struct Sound : Node
{
    int plays = 0;
    float pitch_scale = 1, pan = 0;
    ObjClass *engineClass() const override;
    const char *typeName() const override { return "Sound"; }
    void play();
};

struct Particles : Node3D
{
    int emitted = 0;
    ObjClass *engineClass() const override;
    const char *typeName() const override { return "Particles"; }
    void emitBurst(int n);
};

/* a value kept across scenes (and VMs) by get_tree().set_meta() */
struct MetaVal
{
    enum Kind { NIL, BOOL, INT, FLOAT, STR, NODE } kind = NIL;
    bool b = false;
    int64_t i = 0;
    double f = 0;
    std::string s;
    uint64_t node_id = 0;
    std::string node_type; /* the engine class of the node, for the tombstone a later VM hands out */
    zen::Ref ref;          /* the very script value while its VM lives */
};

/* What lives as long as the game: the tree, the input, the counters. Not tied to a VM. */
struct World
{
    Node *root = nullptr;
    Node *scene = nullptr;
    std::string scene_path;
    std::string pending_scene;
    std::string game_dir;
    std::vector<uint64_t> queued_free; /* ids: a queued node may be gone with its parent, or by free() */
    std::set<Node *> orphans; /* instantiated, not (yet) in the tree */
    std::unordered_map<uint64_t, Node *> by_id;
    std::map<std::string, MetaVal> meta;
    /* reload_script: the source each script file is read from now, so a VM made later compiles the same version */
    std::map<std::string, std::string> script_source;
    long reloads = 0, reload_failures = 0;
    std::set<std::pair<uint64_t, uint64_t>> touching;
    long frame = 0;
    long sounds = 0, particles = 0, scenes_loaded = 0, dead_listeners = 0, vms_made = 0;
    long peak_alive = 0, peak_born = 0, peak_died = 0; /* nodes: the most alive, made in a frame, freed in a frame */
    std::vector<std::string> errors;
    bool quit = false;

    /* input */
    long repeat = 0;
    std::vector<std::tuple<long, long, int>> keys;
    std::set<int> held, held_prev;

    /* the one random generator, the same across VMs */
    uint64_t rng = 0x9E3779B97F4A7C15ULL;
    double random01()
    {
        rng ^= rng >> 12;
        rng ^= rng << 25;
        rng ^= rng >> 27;
        return (double)((rng * 0x2545F4914F6CDD1DULL) >> 11) * (1.0 / 9007199254740992.0);
    }

    void error(const std::string &e) { errors.push_back(e); }
};

/* ---- one VM: bindings, ObjectDB, scripts ---- */
struct Host
{
    VM &vm;
    std::unordered_map<Node *, zen::Ref> objectdb;
    std::map<std::string, bool> loaded_scripts;
    zen::Ref tree_obj;
    NativeStructDef *color_def = nullptr;
    int sel_ready, sel_process, sel_physics, sel_body_entered;

    explicit Host(VM &v) : vm(v)
    {
        sel_ready = vm.intern_selector("_ready", 6);
        sel_process = vm.intern_selector("_process", 8);
        sel_physics = vm.intern_selector("_physics_process", 16);
        sel_body_entered = vm.intern_selector("_body_entered", 13);
    }
    ~Host()
    {
        for (auto &kv : objectdb)
        {
            Value v = kv.second.get();
            if (is_instance(v)) as_instance(v)->native_data = nullptr;
        }
        objectdb.clear();
        tree_obj.reset();
    }

    Value instance_for(Node *n)
    {
        if (!n) return val_nil();
        auto it = objectdb.find(n);
        if (it != objectdb.end()) return it->second.get();
        Value v = vm.make_instance_borrowed(n->engineClass(), n);
        objectdb.emplace(n, zen::Ref(vm, v));
        return v;
    }

    static bool overridden(const ObjClass *k, int slot)
    {
        return slot >= 0 && slot < k->vtable_size && is_closure(k->vtable[slot]);
    }
    /* a method of the instance's class (script or native), through the flat vtable */
    bool has_method(Value inst, const std::string &name) const
    {
        if (!is_instance(inst)) return false;
        const ObjClass *k = as_instance(inst)->klass;
        int slot = vm.find_selector(name.c_str(), (int)name.size());
        return slot >= 0 && slot < k->vtable_size && !is_nil(k->vtable[slot]);
    }
    ScriptInstance *finish_script(Node *n, Value v, ObjClass *k)
    {
        delete n->script;
        ScriptInstance *si = new ScriptInstance();
        si->inst = v;
        si->has_ready = overridden(k, sel_ready);
        si->has_process = overridden(k, sel_process);
        si->has_physics = overridden(k, sel_physics);
        si->has_body_entered = overridden(k, sel_body_entered);
        n->script = si;
        return si;
    }
    bool attach(Node *n, ObjClass *k)
    {
        bool derives = false;
        for (ObjClass *c = k; c; c = c->parent)
            if (c == n->engineClass()) derives = true;
        if (!derives) return false;
        Value v = vm.make_instance_borrowed(k, n);
        auto it = objectdb.find(n);
        if (it != objectdb.end()) objectdb.erase(it);
        objectdb.emplace(n, zen::Ref(vm, v));
        finish_script(n, v, k);
        return true;
    }
    /* a node a script made (Node3D()) enters the tree: the tree owns it now */
    void adopt(Node *n, Value v)
    {
        as_instance(v)->borrowed = true;
        if (objectdb.find(n) == objectdb.end()) objectdb.emplace(n, zen::Ref(vm, v));
        if (!n->script) finish_script(n, v, as_instance(v)->klass);
    }
    void forget(Node *n)
    {
        auto it = objectdb.find(n);
        if (it == objectdb.end()) return;
        Value v = it->second.get();
        if (is_instance(v)) as_instance(v)->native_data = nullptr; /* stale references error out */
        objectdb.erase(it);
    }

    /* one script call; an error is reported and the game goes on */
    bool check(const char *what)
    {
        if (!vm.had_error()) return true;
        /* an error held for a try further up is written by clear_error() (bug 172), so it comes first */
        vm.clear_error();
        if (getenv("GAMEHOST_RAW_ERRORS")) fprintf(stderr, "--- raw error (%s) ---\n%s---\n", what, g_errbuf.c_str());
        /* no text would be a bug in the VM now: keep it visible */
        g_world->error(error_place(g_errbuf.empty() ? std::string(what) + " failed with no error text" : g_errbuf));
        g_errbuf.clear();
        return false;
    }
    bool call(ScriptInstance *si, int slot, Value *args, int nargs)
    {
        g_errbuf.clear();
        vm.invoke(si->inst, slot, args, nargs);
        return check("invoke");
    }

    static bool read_source(const std::string &rel, std::string &src)
    {
        std::string path = g_world->game_dir + "/" + rel;
        FILE *f = fopen(path.c_str(), "rb");
        if (!f) return false;
        char buf[4096];
        size_t n;
        while ((n = fread(buf, 1, sizeof buf, f)) > 0) src.append(buf, n);
        fclose(f);
        return true;
    }

    /* scripts: "scripts/ball.py:Ball" -> the class, the file run once per VM */
    ObjClass *script_class(const std::string &spec)
    {
        size_t c = spec.rfind(':');
        std::string file = spec.substr(0, c), cls = spec.substr(c + 1);
        if (!loaded_scripts.count(file))
        {
            loaded_scripts[file] = true;
            auto ov = g_world->script_source.find(file);
            std::string src;
            if (!read_source(ov == g_world->script_source.end() ? file : ov->second, src))
            {
                fprintf(stderr, "gamehost: cannot open %s\n", file.c_str());
                exit(2);
            }
            Compiler compiler;
            g_errbuf.clear();
            ObjFunc *fn = compiler.compile(&vm.get_gc(), &vm, src.c_str(), file.c_str());
            if (!fn) { fprintf(stderr, "gamehost: %s does not compile\n%s", file.c_str(), g_errbuf.c_str()); exit(2); }
            vm.run(fn);
            vm.release_function(fn);
            if (vm.had_error()) { fprintf(stderr, "gamehost: %s failed\n%s", file.c_str(), g_errbuf.c_str()); exit(2); }
        }
        Value k = vm.get_global(cls.c_str());
        if (!is_class(k)) { fprintf(stderr, "gamehost: %s defines no class %s\n", file.c_str(), cls.c_str()); exit(2); }
        return as_class(k);
    }
};

static bool dispatch_ready(Node *n)
{
    ScriptInstance *si = n->script;
    if (!si || !si->has_ready) return false;
    g_host->call(si, g_host->sel_ready, nullptr, 0);
    return true;
}

static void propagate_ready(Node *n)
{
    for (size_t i = 0; i < n->children.size(); i++) propagate_ready(n->children[i]);
    if (!n->ready_done)
    {
        n->ready_done = true;
        dispatch_ready(n);
    }
}

Node::~Node()
{
    g_nodes_alive--;
    g_nodes_freed++;
    for (Node *c : children) delete c;
    if (g_host) g_host->forget(this);
    if (g_world)
    {
        if (g_world->by_id.erase(id)) g_tree_freed++;
        g_world->orphans.erase(this);
    }
    delete script;
}
ObjClass *Node::engineClass() const { return zen::bind::class_of<Node>(g_host->vm); }
ObjClass *Node3D::engineClass() const { return zen::bind::class_of<Node3D>(g_host->vm); }
ObjClass *Body3D::engineClass() const { return zen::bind::class_of<Body3D>(g_host->vm); }
ObjClass *Camera3D::engineClass() const { return zen::bind::class_of<Camera3D>(g_host->vm); }
ObjClass *MeshInstance3D::engineClass() const { return zen::bind::class_of<MeshInstance3D>(g_host->vm); }
ObjClass *Sound::engineClass() const { return zen::bind::class_of<Sound>(g_host->vm); }
ObjClass *Particles::engineClass() const { return zen::bind::class_of<Particles>(g_host->vm); }
void Sound::play() { plays++; g_world->sounds++; }
void Particles::emitBurst(int n) { emitted += n; g_world->particles += n; }

static void enter_tree(Node *n)
{
    n->in_tree = true;
    for (Node *k : n->children) enter_tree(k);
}
void Node::addChild(Node *c)
{
    c->parent = this;
    c->gc_owned = false;
    g_world->orphans.erase(c);
    children.push_back(c);
    if (in_tree)
    {
        enter_tree(c);
        if (ready_done) propagate_ready(c);
    }
}
void Node::removeChild(Node *c)
{
    auto it = std::find(children.begin(), children.end(), c);
    if (it != children.end())
    {
        children.erase(it);
        c->parent = nullptr;
        g_world->orphans.insert(c);
    }
}
void Node::queueFree()
{
    if (gc_owned) return; /* a script-made orphan: its wrapper frees it */
    if (!queued)
    {
        queued = true;
        g_world->queued_free.push_back(id);
    }
}
static bool alive(uint64_t id) { return g_world->by_id.count(id) != 0; }

/* A listener whose receiver is a freed node is dropped, as Godot disconnects it. */
static bool dead_listener(Value cb)
{
    if (!is_bound_method(cb)) return false;
    Value r = as_bound_method(cb)->receiver;
    return zen::bind::is_a<Node>(r) && as_instance(r)->native_data == nullptr;
}
void Node::emit(const char *signal, const Value *args, int nargs)
{
    VM &vm = g_host->vm;
    /* rooted for the whole emit; one connected during the emit does not run in it */
    struct Held { uint64_t serial; int ref; uint64_t target; std::string method; };
    std::vector<Held> hold;
    for (size_t i = 0; i < conns.size();)
    {
        const SignalConn &c = conns[i];
        if (c.name == signal && (c.target ? !alive(c.target) : dead_listener(c.cb.get())))
        {
            g_world->dead_listeners++;
            conns.erase(conns.begin() + (long)i);
            continue;
        }
        if (c.name == signal) hold.push_back({c.serial, c.target ? -1 : vm.ref(c.cb.get()), c.target, c.method});
        i++;
    }
    uint64_t self_id = id;
    for (auto &h : hold)
    {
        /* the emitter was freed by a listener: the rest do not run */
        if (!alive(self_id)) break;
        /* disconnected by an earlier listener of this emit */
        bool still = false;
        for (const SignalConn &c : conns)
            if (c.serial == h.serial) { still = true; break; }
        if (!still) continue;
        Value a[4];
        for (int k = 0; k < nargs && k < 4; k++) a[k] = args[k];
        g_errbuf.clear();
        if (h.target)
        {
            /* by name, on the node's instance now: freed by an earlier listener, or no such method, is skipped */
            if (!alive(h.target)) continue;
            Node *t = g_world->by_id[h.target];
            Value inst = g_host->instance_for(t);
            if (!g_host->has_method(inst, h.method))
            {
                g_world->error(std::string("signal ") + signal + ": " + as_instance(inst)->klass->name->chars +
                               " has no method '" + h.method + "' (connect_by_name)");
                continue;
            }
            vm.invoke(inst, h.method.c_str(), a, nargs);
        }
        else vm.call_fn(vm.deref(h.ref), a, nargs);
        g_host->check("signal");
    }
    for (auto &h : hold)
        if (h.ref >= 0) vm.unref(h.ref);
}

/* ---- the frame ---- */
/* A callback may free() any node at once, this one or its parent included: n is not touched after a call that
** freed it. A child that frees an earlier sibling makes the walk skip one node this frame. */
static void walk(Node *n, float dt, bool physics)
{
    const uint64_t id = n->id;
    if (n->processing && !n->queued && n->script)
    {
        ScriptInstance *si = n->script;
        if (physics ? si->has_physics : si->has_process)
        {
            Value a[1] = {val_float(dt)};
            g_host->call(si, physics ? g_host->sel_physics : g_host->sel_process, a, 1);
            if (!alive(id)) return;
        }
    }
    for (size_t i = 0; i < n->children.size(); i++)
    {
        walk(n->children[i], dt, physics);
        if (!alive(id)) return;
    }
}

static void collect_bodies(Node *n, std::vector<Body3D *> &out)
{
    if (n->queued) return;
    if (Body3D *b = dynamic_cast<Body3D *>(n)) out.push_back(b);
    for (Node *c : n->children) collect_bodies(c, out);
}

/* by id: the callback of one side may free either body */
static void body_entered(uint64_t self_id, uint64_t other_id)
{
    if (!alive(self_id) || !alive(other_id)) return;
    Node *self = g_world->by_id[self_id], *other = g_world->by_id[other_id];
    Value o = g_host->instance_for(other);
    int h = g_host->vm.ref(o);
    if (self->script && self->script->has_body_entered)
    {
        Value a[1] = {o};
        g_host->call(self->script, g_host->sel_body_entered, a, 1);
    }
    if (alive(self_id))
    {
        Value a[1] = {g_host->vm.deref(h)};
        g_world->by_id[self_id]->emit("body_entered", a, 1);
    }
    g_host->vm.unref(h);
}

static void physics_step(float dt)
{
    std::vector<Body3D *> bodies;
    collect_bodies(g_world->root, bodies);
    for (Body3D *b : bodies)
        if (b->mode == BODY_RIGID)
        {
            b->position.x += b->velocity.x * dt;
            b->position.y += b->velocity.y * dt;
            b->position.z += b->velocity.z * dt;
        }
    std::vector<std::pair<uint64_t, uint64_t>> entered;
    std::set<std::pair<uint64_t, uint64_t>> now;
    for (size_t i = 0; i < bodies.size(); i++)
        for (size_t j = i + 1; j < bodies.size(); j++)
        {
            Body3D *a = bodies[i], *b = bodies[j];
            if (a->mode != BODY_RIGID && b->mode != BODY_RIGID) continue;
            if (!(a->mask & b->layer) && !(b->mask & a->layer)) continue;
            Vec3f pa = a->globalPosition(), pb = b->globalPosition();
            float ox = a->size.x + b->size.x - std::fabs(pa.x - pb.x);
            float oy = a->size.y + b->size.y - std::fabs(pa.y - pb.y);
            float oz = a->size.z + b->size.z - std::fabs(pa.z - pb.z);
            if (ox <= 0 || oy <= 0 || oz <= 0) continue;
            auto key = std::make_pair(std::min(a->id, b->id), std::max(a->id, b->id));
            now.insert(key);
            if (!g_world->touching.count(key)) entered.push_back(key);
            /* a bouncing rigid body against a non-rigid one: pushed out along the smallest overlap, velocity mirrored */
            Body3D *r = a->mode == BODY_RIGID ? a : b, *w = r == a ? b : a;
            if (r->bounce && w->mode != BODY_RIGID)
            {
                Vec3f pr = r == a ? pa : pb, pw = r == a ? pb : pa;
                if (ox <= oz)
                {
                    float s = pr.x < pw.x ? -1.0f : 1.0f;
                    r->position.x += s * ox;
                    if (r->velocity.x * s < 0) r->velocity.x = -r->velocity.x;
                }
                else
                {
                    float s = pr.z < pw.z ? -1.0f : 1.0f;
                    r->position.z += s * oz;
                    if (r->velocity.z * s < 0) r->velocity.z = -r->velocity.z;
                }
            }
        }
    g_world->touching.swap(now);
    for (auto &k : entered)
    {
        body_entered(k.first, k.second);
        body_entered(k.second, k.first);
    }
}

static void flush()
{
    std::vector<uint64_t> q;
    q.swap(g_world->queued_free);
    for (uint64_t id : q)
    {
        auto it = g_world->by_id.find(id);
        if (it == g_world->by_id.end()) continue; /* already gone with its parent, or by free() */
        Node *n = it->second;
        if (n->parent) n->parent->removeChild(n);
        g_world->orphans.erase(n);
        delete n;
    }
}

/* ---- reload_script: read and compile a script file again in the live VM, as the Godot editor does ----
** Every node with a script from that file gets an instance of the new class: the fields with the same name (and a
** value of the instance's own, not the old class's) are copied, the instance is attached to the node (ObjectDB),
** and _ready does not run. The old instance is left without native_data: whatever still holds it (a listener, a
** generator, a bound method) gets a stale reference. A source that does not compile or run is an error and the old
** version stays. */
static bool same_bits(Value a, Value b) { return a.type == b.type && a.as.integer == b.as.integer; }
static void nodes_of_file(Node *n, const std::string &file, std::vector<Node *> &out)
{
    if (n->script && n->script->file == file) out.push_back(n);
    for (Node *c : n->children) nodes_of_file(c, file, out);
}
static bool reload_script(const std::string &file, const std::string &source)
{
    Host &h = *g_host;
    VM &vm = h.vm;
    std::string src;
    if (!Host::read_source(source, src))
    {
        g_world->error("reload " + file + ": cannot open " + source);
        g_world->reload_failures++;
        return false;
    }
    Compiler compiler;
    g_errbuf.clear();
    ObjFunc *fn = compiler.compile(&vm.get_gc(), &vm, src.c_str(), file.c_str());
    if (!fn)
    {
        /* the compiler writes to the process's error output, not the VM's print_err: its own record has the text */
        std::string what = compiler.error_info_count() > 0
                               ? file + ":" + std::to_string(compiler.error_line(0)) + ": " + compiler.error_message(0)
                               : file + ": ?";
        g_world->error("reload (" + source + ") does not compile: " + what);
        g_errbuf.clear();
        vm.clear_error();
        g_world->reload_failures++;
        return false;
    }
    /* the globals before the module runs: a top level that fails half way has already put its new class (and
    ** whatever came before the failure) in them; they are put back, so the old version stays in this VM too */
    std::vector<int> before((size_t)vm.num_globals());
    for (int g = 0; g < vm.num_globals(); g++) before[(size_t)g] = vm.ref(vm.get_global(g));
    vm.run(fn);
    vm.release_function(fn);
    const bool failed = vm.had_error();
    std::string put_back;
    if (failed)
    {
        vm.clear_error();
        for (int g = 0; g < (int)before.size() && g < vm.num_globals(); g++)
            if (!same_bits(vm.get_global(g), vm.deref(before[(size_t)g])))
            {
                vm.set_global(g, vm.deref(before[(size_t)g]));
                put_back += std::string(put_back.empty() ? "" : ",") + (vm.global_name(g) ? vm.global_name(g) : "?");
            }
    }
    for (int r : before) vm.unref(r);
    if (failed)
    {
        g_world->error("reload " + file + " (" + source + ") failed: " + error_place(g_errbuf) +
                       (put_back.empty() ? "" : " [globals put back: " + put_back + "]"));
        g_errbuf.clear();
        g_world->reload_failures++;
        return false;
    }
    g_world->script_source[file] = source;
    h.loaded_scripts[file] = true;
    std::vector<Node *> nodes;
    nodes_of_file(g_world->root, file, nodes);
    for (Node *o : g_world->orphans) nodes_of_file(o, file, nodes);
    for (Node *n : nodes)
    {
        ScriptInstance *old_si = n->script;
        const std::string cls = old_si->cls;
        Value kv = vm.get_global(cls.c_str());
        if (!is_class(kv))
        {
            g_world->error("reload " + file + ": no class " + cls + " any more; the node keeps the old one");
            continue;
        }
        ObjClass *nk = as_class(kv);
        Value oldv = old_si->inst;
        int hold_old = vm.ref(oldv);
        Value nv = vm.make_instance_borrowed(nk, n);
        int hold_new = vm.ref(nv);
        ObjInstance *oi = as_instance(oldv);
        const ObjClass *ok = oi->klass;
        for (int32_t fi = 0; fi < ok->num_fields && fi < oi->num_fields; fi++)
        {
            ObjString *name = ok->field_names[fi];
            if (!name) continue;
            Value v = oi->fields[fi];
            if (is_missing_field(v)) continue;
            if (fi < ok->num_field_defaults && same_bits(v, ok->field_defaults[fi])) continue; /* the old class's value */
            bool declared = false;
            for (int32_t nf = 0; nf < nk->num_fields && !declared; nf++) declared = nk->field_names[nf] == name;
            if (declared) vm.instance_set_attr(vm.deref(hold_new), name, v);
        }
        oi->native_data = nullptr; /* the old instance is an orphan: stale for whoever still holds it */
        auto it = h.objectdb.find(n);
        if (it != h.objectdb.end()) h.objectdb.erase(it);
        h.objectdb.emplace(n, zen::Ref(vm, vm.deref(hold_new)));
        ScriptInstance *si = h.finish_script(n, vm.deref(hold_new), nk);
        si->file = file;
        si->cls = cls;
        vm.unref(hold_new);
        vm.unref(hold_old);
    }
    g_world->reloads++;
    return true;
}

/* =========================================================
** Scenes
** ========================================================= */
static Node *make_typed(const std::string &type)
{
    Node *n = nullptr;
    if (type == "Node") n = new Node();
    else if (type == "Node3D") n = new Node3D();
    else if (type == "Body3D") n = new Body3D();
    else if (type == "Camera3D") n = new Camera3D();
    else if (type == "MeshInstance3D") n = new MeshInstance3D();
    else if (type == "Sound") n = new Sound();
    else if (type == "Particles") n = new Particles();
    if (n)
    {
        g_world->by_id[n->id] = n;
        g_tree_made++;
    }
    return n;
}

static bool parse_vec(const std::string &s, float *out, int n)
{
    const char *p = s.c_str();
    for (int i = 0; i < n; i++)
    {
        char *e;
        out[i] = strtof(p, &e);
        if (e == p) return false;
        p = e;
        if (i + 1 < n)
        {
            if (*p != ',') return false;
            p++;
        }
    }
    return *p == 0;
}

/* a scene or prefab file -> a node tree (not in the tree yet), scripts attached */
static Node *load_scene_file(const std::string &rel)
{
    std::string path = g_world->game_dir + "/" + rel;
    FILE *f = fopen(path.c_str(), "r");
    if (!f) { g_world->error("scene not found: " + rel); return nullptr; }
    std::map<std::string, Node *> by_path;
    std::vector<std::pair<Node *, std::vector<std::pair<std::string, std::string>>>> fields;
    Node *root = nullptr;
    char line[1024];
    int lineno = 0;
    while (fgets(line, sizeof line, f))
    {
        lineno++;
        std::vector<std::string> w;
        for (char *t = strtok(line, " \t\r\n"); t; t = strtok(nullptr, " \t\r\n")) w.push_back(t);
        if (w.empty() || w[0][0] == '#') continue;
        if (w.size() < 3) { fprintf(stderr, "gamehost: %s:%d: path type script\n", rel.c_str(), lineno); exit(2); }
        Node *n = make_typed(w[1]);
        if (!n) { fprintf(stderr, "gamehost: %s:%d: unknown type %s\n", rel.c_str(), lineno, w[1].c_str()); exit(2); }
        size_t slash = w[0].rfind('/');
        n->name = slash == std::string::npos ? w[0] : w[0].substr(slash + 1);
        std::vector<std::pair<std::string, std::string>> script_fields;
        for (size_t i = 3; i < w.size(); i++)
        {
            size_t eq = w[i].find('=');
            std::string k = w[i].substr(0, eq), v = eq == std::string::npos ? "" : w[i].substr(eq + 1);
            float x[4];
            Node3D *n3 = dynamic_cast<Node3D *>(n);
            Body3D *b = dynamic_cast<Body3D *>(n);
            bool ok = true;
            if (k[0] == '@') script_fields.push_back({k.substr(1), v});
            else if (k == "group") n->groups.insert(v);
            else if (k == "position" && n3 && (ok = parse_vec(v, x, 3))) n3->position = {x[0], x[1], x[2]};
            else if (k == "rotation" && n3 && (ok = parse_vec(v, x, 3))) n3->rotation = {x[0], x[1], x[2]};
            else if (k == "scale" && n3 && (ok = parse_vec(v, x, 3))) n3->scale = {x[0], x[1], x[2]};
            else if (k == "size" && b && (ok = parse_vec(v, x, 3))) b->size = {x[0], x[1], x[2]};
            else if (k == "velocity" && b && (ok = parse_vec(v, x, 3))) b->velocity = {x[0], x[1], x[2]};
            else if (k == "mode" && b) b->mode = v == "static" ? BODY_STATIC : v == "kinematic" ? BODY_KINEMATIC : BODY_RIGID;
            else if (k == "bounce" && b) b->bounce = v == "1";
            else if (k == "layer" && b) b->layer = atoi(v.c_str());
            else if (k == "mask" && b) b->mask = atoi(v.c_str());
            else if (k == "color" && dynamic_cast<MeshInstance3D *>(n) && (ok = parse_vec(v, x, 4)))
                ((MeshInstance3D *)n)->color = {x[0], x[1], x[2], x[3]};
            else if (k == "fov" && dynamic_cast<Camera3D *>(n)) ((Camera3D *)n)->fov = strtof(v.c_str(), nullptr);
            else ok = false;
            if (!ok) { fprintf(stderr, "gamehost: %s:%d: bad property %s\n", rel.c_str(), lineno, w[i].c_str()); exit(2); }
        }
        if (!root)
        {
            root = n;
            g_world->orphans.insert(n);
        }
        else
        {
            std::string pp = slash == std::string::npos ? "" : w[0].substr(0, slash);
            auto it = by_path.find(pp);
            if (it == by_path.end()) { fprintf(stderr, "gamehost: %s:%d: no parent %s\n", rel.c_str(), lineno, pp.c_str()); exit(2); }
            n->parent = it->second;
            it->second->children.push_back(n);
        }
        by_path[w[0]] = n;
        if (w[2] != "-")
        {
            ObjClass *k = g_host->script_class(w[2]);
            if (!g_host->attach(n, k)) { fprintf(stderr, "gamehost: %s:%d: %s does not extend %s\n", rel.c_str(), lineno, w[2].c_str(), w[1].c_str()); exit(2); }
            size_t colon = w[2].rfind(':');
            n->script->file = w[2].substr(0, colon);
            n->script->cls = w[2].substr(colon + 1);
            if (!script_fields.empty()) fields.push_back({n, script_fields});
        }
    }
    fclose(f);
    VM &vm = g_host->vm;
    for (auto &nf : fields)
        for (auto &kv : nf.second)
        {
            char *e;
            Value v;
            long long iv = strtoll(kv.second.c_str(), &e, 10);
            if (*e == 0) v = val_int(iv);
            else
            {
                double d = strtod(kv.second.c_str(), &e);
                v = *e == 0 ? val_float(d) : val_obj((Obj *)new_string(&vm.get_gc(), kv.second.c_str(), (int)kv.second.size()));
            }
            int h = vm.ref(v);
            ObjString *name = intern_string(&vm.get_gc(), kv.first.c_str(), (int)kv.first.size());
            int hn = vm.ref(val_obj((Obj *)name));
            vm.instance_set_attr(g_host->instance_for(nf.first), name, vm.deref(h));
            vm.unref(hn);
            vm.unref(h);
        }
    return root;
}

/* =========================================================
** Bindings
** ========================================================= */
static Value n_get_parent(VM *, Node *s) { return g_host->instance_for(s->parent); }
static Value n_get_node(VM *, Node *s, const char *p) { return g_host->instance_for(s->getNode(p)); }
static Value n_find_child(VM *, Node *s, const char *p) { return g_host->instance_for(s->findChild(p)); }
static Value n_get_child(VM *, Node *s, int i) { return g_host->instance_for(i >= 0 && (size_t)i < s->children.size() ? s->children[(size_t)i] : nullptr); }
static int n_child_count(VM *, Node *s) { return (int)s->children.size(); }
static Value n_get_tree(VM *, Node *) { return g_host->tree_obj.get(); }
static const char *n_get_name(VM *, Node *s) { return s->name.c_str(); }
static void n_set_name(VM *, Node *s, const char *n) { s->name = n; }
static void n_add_child(VM *vm, Node *s, Value child)
{
    if (!is_instance(child) || !as_instance(child)->native_data || !zen::bind::is_a<Node>(child))
    {
        vm->runtime_error("add_child: argument must be a live Node");
        return;
    }
    Node *c = zen_instance_data<Node>(child);
    if (c == s || c->parent)
    {
        vm->runtime_error("add_child: node '%s' already has a parent", c->name.c_str());
        return;
    }
    if (!g_world->by_id.count(c->id)) /* made by the script */
    {
        g_world->by_id[c->id] = c;
        g_tree_made++;
    }
    g_host->adopt(c, child);
    s->addChild(c);
}
static void n_remove_child(VM *, Node *s, Node *c) { s->removeChild(c); }
static void n_queue_free(VM *, Node *s) { s->queueFree(); }
/* Object.free(): gone at once, with its children; every reference to it is a tombstone from here */
static void n_free(VM *vm, Node *s)
{
    if (s == g_world->root || s == g_world->scene)
    {
        vm->runtime_error("free: the scene root goes with change_scene");
        return;
    }
    if (s->gc_owned) return; /* a script-made orphan: its wrapper frees it */
    if (s->parent) s->parent->removeChild(s);
    delete s;
}
static void n_add_to_group(VM *, Node *s, const char *g) { s->groups.insert(g); }
static bool n_is_in_group(VM *, Node *s, const char *g) { return s->groups.count(g) != 0; }
static bool n_is_inside_tree(VM *, Node *s) { return s->in_tree; }
static void n_set_process(VM *, Node *s, bool b) { s->processing = b; }
static void n_emit(VM *, Node *s, const char *sig) { s->emit(sig, nullptr, 0); }
static void n_emit_with(VM *, Node *s, const char *sig, Value v) { s->emit(sig, &v, 1); }
static void n_connect(VM *vm, Node *s, const char *sig, Value cb)
{
    SignalConn c;
    c.name = sig;
    c.cb = zen::Ref(*vm, cb);
    c.serial = g_next_conn++;
    s->conns.push_back(std::move(c));
}
/* connect_by_name(signal, target, "method"): Godot's way; the method is looked up on target's instance at each emit */
static void n_connect_by_name(VM *, Node *s, const char *sig, Node *target, const char *method)
{
    SignalConn c;
    c.name = sig;
    c.serial = g_next_conn++;
    c.target = target->id;
    c.method = method;
    s->conns.push_back(std::move(c));
}
static bool same_callable(Value a, Value b)
{
    if (is_bound_method(a) && is_bound_method(b))
        return as_bound_method(a)->receiver.as.obj == as_bound_method(b)->receiver.as.obj &&
               as_bound_method(a)->method.as.obj == as_bound_method(b)->method.as.obj;
    return is_obj(a) && is_obj(b) && a.as.obj == b.as.obj;
}
static bool n_disconnect(VM *, Node *s, const char *sig, Value cb)
{
    for (size_t i = 0; i < s->conns.size(); i++)
        if (s->conns[i].name == sig && same_callable(s->conns[i].cb.get(), cb))
        {
            s->conns.erase(s->conns.begin() + (long)i);
            return true;
        }
    return false;
}
static Vec3f n3_global_position(VM *, Node3D *s) { return s->globalPosition(); }
static Vec3f b_get_velocity(VM *, Body3D *b) { return b->velocity; }
static void b_set_velocity(VM *, Body3D *b, Vec3f v) { b->velocity = v; }
static void s_play(VM *, Sound *s) { s->play(); }
static void p_emit_burst(VM *, Particles *p, int n) { p->emitBurst(n); }

static Value make_color(VM *vm, const Colorf &c)
{
    Value args[4] = {val_float(c.r), val_float(c.g), val_float(c.b), val_float(c.a)};
    return vm->make_native_struct(g_host->color_def, args, 4);
}
static void color_ctor(VM *, void *buf, int argc, Value *args)
{
    Colorf *c = (Colorf *)buf;
    float *f = &c->r;
    for (int i = 0; i < 4; i++) f[i] = i < argc && is_numeric_like(args[i]) ? (float)to_number(args[i]) : 1.0f;
}
static Value m_get_color(VM *vm, MeshInstance3D *m) { return make_color(vm, m->color); }
static void m_set_color(VM *vm, MeshInstance3D *m, Value v)
{
    if (!is_native_struct(v) || as_native_struct(v)->def != g_host->color_def)
    {
        vm->runtime_error("TypeError: color must be a Color");
        return;
    }
    m->color = *zen_struct_ptr(v, Colorf);
}

/* the tree object */
struct TreeHandle { int unused = 0; };
static TreeHandle g_tree_handle;
static void t_change_scene(VM *, TreeHandle *, const char *path) { g_world->pending_scene = path; }
static void t_quit(VM *, TreeHandle *) { g_world->quit = true; }
static int t_frame(VM *, TreeHandle *) { return (int)g_world->frame; }
static Value t_current_scene(VM *, TreeHandle *) { return g_host->instance_for(g_world->scene); }
static Value t_instantiate(VM *, TreeHandle *, const char *path)
{
    Node *n = load_scene_file(path);
    return n ? g_host->instance_for(n) : val_nil();
}
static void t_set_meta(VM *vm, TreeHandle *, const char *key, Value v)
{
    MetaVal m;
    if (is_nil(v)) m.kind = MetaVal::NIL;
    else if (is_bool(v)) { m.kind = MetaVal::BOOL; m.b = v.as.boolean; }
    else if (is_int(v)) { m.kind = MetaVal::INT; m.i = v.as.integer; }
    else if (is_float(v)) { m.kind = MetaVal::FLOAT; m.f = v.as.number; }
    else if (is_string(v)) { m.kind = MetaVal::STR; m.s = as_string(v)->chars; }
    else if (zen::bind::is_a<Node>(v) && as_instance(v)->native_data)
    {
        Node *n = zen_instance_data<Node>(v);
        m.kind = MetaVal::NODE;
        m.node_id = n->id;
        m.node_type = n->typeName();
        m.ref = zen::Ref(*vm, v);
    }
    else
    {
        vm->runtime_error("TypeError: set_meta takes None, bool, int, float, str or a live Node");
        return;
    }
    g_world->meta[key] = std::move(m);
}
static Value t_get_meta(VM *vm, TreeHandle *, const char *key, Value dflt)
{
    auto it = g_world->meta.find(key);
    if (it == g_world->meta.end()) return dflt;
    MetaVal &m = it->second;
    switch (m.kind)
    {
    case MetaVal::NIL: return val_nil();
    case MetaVal::BOOL: return val_bool(m.b);
    case MetaVal::INT: return val_int(m.i);
    case MetaVal::FLOAT: return val_float(m.f);
    case MetaVal::STR: return val_obj((Obj *)new_string(&vm->get_gc(), m.s.c_str(), (int)m.s.size()));
    case MetaVal::NODE:
    {
        if (m.ref) return m.ref.get(); /* this VM's value: tombstoned if the node was freed */
        auto n = g_world->by_id.find(m.node_id);
        if (n != g_world->by_id.end()) return g_host->instance_for(n->second);
        /* the node and its VM are gone: a tombstone of the same class, as a stale reference would be */
        Node *tmp = make_typed(m.node_type);
        Value t = vm->make_instance_borrowed(tmp->engineClass(), tmp);
        as_instance(t)->native_data = nullptr;
        g_world->by_id.erase(tmp->id);
        g_tree_made--; /* a stand-in only one VM mode makes: not a node of the game */
        delete tmp;
        return t;
    }
    }
    return val_nil();
}

/* get_tree().reload_script(file, source): reload at once, from inside the calling script (old frames on the stack);
** True when the new version is in */
static bool reload_script(const std::string &file, const std::string &source);
static bool t_reload_script(VM *, TreeHandle *, const char *file, const char *source) { return reload_script(file, source); }

/* get_tree().count(k, n): an int meta += n, for the counters of a digest */
static void t_count(VM *, TreeHandle *, const char *key, int n)
{
    MetaVal &m = g_world->meta[key];
    if (m.kind != MetaVal::INT) { m = MetaVal(); m.kind = MetaVal::INT; }
    m.i += n;
}

static bool key_check(int k) { return g_world->held.count(k) != 0; }
static bool key_check_pressed(int k) { return g_world->held.count(k) && !g_world->held_prev.count(k); }
static bool is_valid(Value v) { return is_instance(v) && as_instance(v)->native_data != nullptr; }

/* script-made nodes (Node3D()) belong to their wrapper until a tree takes them */
template <typename T> static T *make_owned()
{
    T *n = new T();
    n->gc_owned = true;
    return n;
}

/* math with a random that is seeded by the host and shared by every VM */
static int host_math_random(VM *vm, Value *args, int nargs)
{
    double r = g_world->random01();
    if (nargs > 2) { vm->runtime_error("TypeError: random() takes at most 2 arguments (%d given)", nargs); return -1; }
    for (int i = 0; i < nargs; i++)
        if (!is_numeric_like(args[i])) { vm->runtime_error("TypeError: random() takes numbers"); return -1; }
    if (nargs == 0) args[0] = val_float(r);
    else if (nargs == 1) args[0] = val_float(r * to_number(args[0]));
    else args[0] = val_float(to_number(args[0]) + r * (to_number(args[1]) - to_number(args[0])));
    return 1;
}
static std::vector<NativeReg> g_math_fns;
static NativeLib g_math_lib;
static void make_math_lib()
{
    /* num_functions bounds the table: the library's own array has no null entry at the end */
    for (int i = 0; i < zen_lib_math.num_functions; i++)
    {
        NativeReg r = zen_lib_math.functions[i];
        if (strcmp(r.name, "random") == 0) r.fn = host_math_random;
        g_math_fns.push_back(r);
    }
    const int n = (int)g_math_fns.size();
    g_math_fns.push_back({nullptr, nullptr, 0, 0});
    g_math_lib = zen_lib_math;
    g_math_lib.functions = g_math_fns.data();
    g_math_lib.num_functions = n;
}

static void bind_engine(VM &vm)
{
    def_class<Node>(vm, "Node")
        .ctor<&make_owned<Node>>()
        .dtor()
        .property<&n_get_name, &n_set_name>("name")
        .method<&n_get_name>("get_name")
        .method<&n_set_name>("set_name")
        .method<&n_add_child>("add_child")
        .method<&n_remove_child>("remove_child")
        .method<&n_get_child>("get_child")
        .method<&n_child_count>("get_child_count")
        .method<&n_get_parent>("get_parent")
        .method<&n_get_node>("get_node")
        .method<&n_find_child>("find_child")
        .method<&n_get_tree>("get_tree")
        .method<&n_queue_free>("queue_free")
        .method<&n_free>("free")
        .method<&n_add_to_group>("add_to_group")
        .method<&n_is_in_group>("is_in_group")
        .method<&n_is_inside_tree>("is_inside_tree")
        .method<&n_set_process>("set_process")
        .method<&n_connect>("connect")
        .method<&n_connect_by_name>("connect_by_name")
        .method<&n_disconnect>("disconnect")
        .method<&n_emit>("emit")
        .method<&n_emit_with>("emit_with")
        .end();
    def_class<Node3D>(vm, "Node3D")
        .parent("Node")
        .ctor<&make_owned<Node3D>>()
        .property<&Node3D::position>("position")
        .property<&Node3D::rotation>("rotation")
        .property<&Node3D::scale>("scale")
        .method<&n3_global_position>("global_position")
        .end();
    def_class<Body3D>(vm, "Body3D")
        .parent("Node3D")
        .ctor<&make_owned<Body3D>>()
        .property<&Body3D::size>("size")
        .method<&b_get_velocity>("get_linear_velocity")
        .method<&b_set_velocity>("set_linear_velocity")
        .end();
    def_class<Camera3D>(vm, "Camera3D").parent("Node3D").ctor<&make_owned<Camera3D>>().property<&Camera3D::fov>("fov").end();
    def_class<MeshInstance3D>(vm, "MeshInstance3D")
        .parent("Node3D")
        .ctor<&make_owned<MeshInstance3D>>()
        .property<&m_get_color, &m_set_color>("color")
        .end();
    def_class<Sound>(vm, "Sound")
        .parent("Node")
        .ctor<&make_owned<Sound>>()
        .property<&Sound::pitch_scale>("pitch_scale")
        .property<&Sound::pan>("pan")
        .getter<&Sound::plays>("plays")
        .method<&s_play>("play")
        .end();
    def_class<Particles>(vm, "Particles")
        .parent("Node3D")
        .ctor<&make_owned<Particles>>()
        .getter<&Particles::emitted>("emitted")
        .method<&p_emit_burst>("emit_burst")
        .end();
    def_class<TreeHandle>(vm, "SceneTree")
        .constructable(false)
        .method<&t_change_scene>("change_scene")
        .method<&t_instantiate>("instantiate")
        .method<&t_set_meta>("set_meta")
        .method<&t_get_meta>("get_meta")
        .method<&t_count>("count")
        .method<&t_reload_script>("reload_script")
        .method<&t_frame>("frame")
        .method<&t_current_scene>("current_scene")
        .method<&t_quit>("quit")
        .end();
    g_host->color_def = vm.register_native_struct("Color", sizeof(Colorf), color_ctor)
                            .f32("r", offsetof(Colorf, r)).f32("g", offsetof(Colorf, g))
                            .f32("b", offsetof(Colorf, b)).f32("a", offsetof(Colorf, a)).end();
    def_fn<&key_check>(vm, "keyboard_check");
    def_fn<&key_check_pressed>(vm, "keyboard_check_pressed");
    def_fn<&is_valid>(vm, "is_valid");
    static const struct { const char *n; int k; } keys[] = {
        {"KEY_W", 87}, {"KEY_S", 83}, {"KEY_UP", 265}, {"KEY_DOWN", 264}, {"KEY_ENTER", 257},
        {"KEY_SPACE", 32}, {"KEY_ESCAPE", 256}, {"KEY_1", 49}, {"KEY_2", 50}, {"KEY_LEFT", 263}, {"KEY_RIGHT", 262}};
    for (auto &k : keys) vm.def_global(k.n, val_int(k.k));
    g_host->tree_obj = zen::Ref(vm, zen::bind::wrap(vm, &g_tree_handle));
}

static int key_code(const std::string &name)
{
    static const std::map<std::string, int> m = {{"W", 87}, {"S", 83}, {"UP", 265}, {"DOWN", 264}, {"ENTER", 257},
                                                 {"SPACE", 32}, {"ESCAPE", 256}, {"1", 49}, {"2", 50},
                                                 {"LEFT", 263}, {"RIGHT", 262}};
    auto it = m.find(name);
    return it == m.end() ? -1 : it->second;
}

/* =========================================================
** The editor (--editor file:Class): a second VM, alive for the whole run, with the engine's types bound too, as an
** engine with an editor has. Editor.tick(frame) runs every frame after the game's _process; its natives drive the
** game VM from inside the editor's callback (one VM running inside a native of the other).
** g_host is the host of the VM that runs now: it is swapped around each entry into the other VM.
** ========================================================= */
static Host *g_game_host = nullptr;
static std::unique_ptr<VM> g_editor_vm;
static std::unique_ptr<Host> g_editor_host;
static zen::Ref g_editor_inst;
/* the editor's host references to game instances: dropped (empty Ref) before the game VM goes */
static std::vector<zen::Ref> g_editor_held;

struct HostSwap
{
    Host *saved;
    explicit HostSwap(Host *h) : saved(g_host) { g_host = h; }
    ~HostSwap() { g_host = saved; }
};

/* game_reload(file, source): reload_script in the game VM, now */
static bool e_game_reload(VM *, const char *file, const char *source)
{
    if (!g_game_host) return false;
    HostSwap s(g_game_host);
    return reload_script(file, source);
}
/* game_hold(path): the editor keeps a host reference to the game's instance of the scene node at path; its index */
static int e_game_hold(VM *vm, const char *path)
{
    Node *n = g_game_host && g_world->scene ? g_world->scene->getNode(path) : nullptr;
    if (!n)
    {
        vm->runtime_error("game_hold: no node %s in the game's scene", path);
        return -1;
    }
    HostSwap s(g_game_host);
    g_editor_held.push_back(zen::Ref(g_game_host->vm, g_game_host->instance_for(n)));
    return (int)g_editor_held.size() - 1;
}
/* game_held(i): "dead" (its VM went), "stale" (its node was freed, or a reload left it behind) or "alive" */
static const char *e_game_held(VM *, int i)
{
    if (i < 0 || (size_t)i >= g_editor_held.size() || !g_editor_held[(size_t)i]) return "dead";
    Value v = g_editor_held[(size_t)i].get();
    return is_instance(v) && as_instance(v)->native_data ? "alive" : "stale";
}
/* game_call(i, method): calls the method on the held game instance, in the game VM; an int or a str comes back */
static Value e_game_call(VM *vm, int i, const char *method)
{
    if (i < 0 || (size_t)i >= g_editor_held.size() || !g_editor_held[(size_t)i])
    {
        vm->runtime_error("game_call: reference %d is dead (its VM is gone)", i);
        return val_nil();
    }
    HostSwap s(g_game_host);
    VM &game = g_game_host->vm;
    Value inst = g_editor_held[(size_t)i].get();
    if (!g_game_host->has_method(inst, method))
    {
        vm->runtime_error("game_call: no method %s", method);
        return val_nil();
    }
    g_errbuf.clear();
    Value r = game.invoke(inst, method, nullptr, 0);
    if (!g_game_host->check("game_call")) return val_nil();
    if (is_int(r)) return r;
    if (is_string(r)) return val_obj((Obj *)new_string(&vm->get_gc(), as_string(r)->chars, as_string(r)->length));
    return val_nil();
}
/* editor_class("file:Class"): that script's class in the editor VM (the file run once in this VM) */
static Value e_editor_class(VM *, const char *spec) { return val_obj((Obj *)g_editor_host->script_class(spec)); }

/* =========================================================
** The game: VMs, scene changes, digest
** ========================================================= */
struct Game
{
    std::unique_ptr<VM> vm;
    std::unique_ptr<Host> host;
    bool vm_per_scene = false;
    bool lenient = false; /* strict mode is on unless --lenient: a game wants the errors Python gives */

    void new_vm()
    {
        vm.reset(new VM());
        ZenCallbacks cb = zen_default_callbacks();
        cb.print_err = capture_err;
        cb.print = capture_print;
        vm->set_callbacks(cb);
        vm->open_lib_globals(&zen_lib_base);
        vm->set_strict(!lenient);
        vm->register_lib(&g_math_lib);
        host.reset(new Host(*vm));
        g_host = host.get();
        g_game_host = host.get();
        bind_engine(*vm);
        g_world->vms_made++;
    }
    void drop_vm()
    {
        /* every value of this VM the world holds goes first */
        for (auto &kv : g_world->meta) kv.second.ref.reset();
        /* the editor's references into this VM: a zen::Ref must not outlive its VM, so the host empties them
        ** (the editor sees them as dead) */
        for (zen::Ref &r : g_editor_held)
            if (r.vm == vm.get()) r.reset();
        g_world->root->conns.clear();
        host.reset();
        g_host = nullptr;
        g_game_host = nullptr;
        vm.reset();
    }
    void free_scene()
    {
        g_world->queued_free.clear();
        if (g_world->scene)
        {
            g_world->root->removeChild(g_world->scene);
            delete g_world->scene;
            g_world->scene = nullptr;
        }
        std::vector<Node *> o(g_world->orphans.begin(), g_world->orphans.end());
        for (Node *n : o)
            if (g_world->orphans.count(n) && !n->gc_owned)
            {
                g_world->orphans.erase(n);
                delete n;
            }
        g_world->touching.clear();
    }
    void load_scene(const std::string &path)
    {
        if (vm_per_scene || !vm)
        {
            if (vm) drop_vm();
            new_vm();
        }
        Node *s = load_scene_file(path);
        if (!s) { fprintf(stderr, "gamehost: no scene %s\n", path.c_str()); exit(2); }
        g_world->scene = s;
        g_world->scene_path = path;
        g_world->scenes_loaded++;
        g_world->root->addChild(s);
    }
    void change_scene()
    {
        std::string p = g_world->pending_scene;
        g_world->pending_scene.clear();
        free_scene();
        load_scene(p);
    }
};

static uint64_t fnv(uint64_t h, const std::string &s)
{
    for (unsigned char c : s) { h ^= c; h *= 0x100000001b3ULL; }
    return h;
}

static float node_z(const char *path)
{
    Node *n = g_world->scene ? g_world->scene->getNode(path) : nullptr;
    Node3D *n3 = dynamic_cast<Node3D *>(n);
    return n3 ? n3->position.z : 0.0f;
}

/* --digest-keys a,b,c: the node counters of the host and those metas, instead of the pong's line */
static std::vector<std::string> g_digest_keys;

/* --reload-at F:file=source and --reload-every N:file=source1,source2,... (the sources in turn) */
struct ReloadPlan
{
    long at = -1, every = 0;
    std::string file;
    std::vector<std::string> sources;
    size_t next = 0;
};
static std::vector<ReloadPlan> g_reloads;
static bool parse_reload(const char *arg, bool every)
{
    std::string a = arg;
    size_t colon = a.find(':'), eq = a.find('=');
    if (colon == std::string::npos || eq == std::string::npos || eq < colon) return false;
    ReloadPlan r;
    (every ? r.every : r.at) = atol(a.substr(0, colon).c_str());
    r.file = a.substr(colon + 1, eq - colon - 1);
    std::string list = a.substr(eq + 1);
    for (size_t i = 0; i <= list.size();)
    {
        size_t c = list.find(',', i);
        if (c == std::string::npos) c = list.size();
        if (c > i) r.sources.push_back(list.substr(i, c - i));
        i = c + 1;
    }
    if (r.sources.empty() || (every && r.every <= 0)) return false;
    g_reloads.push_back(r);
    return true;
}
static std::string digest_keys_line()
{
    const std::string &sp = g_world->scene_path;
    char buf[256];
    snprintf(buf, sizeof buf, "f=%ld %s nodes=%ld peak=%ld made=%ld freed=%ld born_max=%ld died_max=%ld err=%zu dead=%ld",
             g_world->frame, sp.substr(sp.rfind('/') + 1).c_str(), (long)g_world->by_id.size(), g_world->peak_alive, g_tree_made,
             g_tree_freed, g_world->peak_born, g_world->peak_died, g_world->errors.size(), g_world->dead_listeners);
    std::string line = buf;
    if (!g_reloads.empty())
        line += " reloads=" + std::to_string(g_world->reloads) + " reload_fail=" + std::to_string(g_world->reload_failures);
    for (const std::string &k : g_digest_keys)
    {
        auto it = g_world->meta.find(k);
        line += " " + k + "=";
        if (it == g_world->meta.end()) { line += "-"; continue; }
        const MetaVal &m = it->second;
        if (m.kind == MetaVal::INT) line += std::to_string(m.i);
        else if (m.kind == MetaVal::FLOAT) { snprintf(buf, sizeof buf, "%.2f", m.f); line += buf; }
        else if (m.kind == MetaVal::STR) line += m.s;
        else if (m.kind == MetaVal::BOOL) line += m.b ? "1" : "0";
        else line += "?";
    }
    return line;
}

static std::string digest_line()
{
    if (!g_digest_keys.empty()) return digest_keys_line();
    char buf[512];
    Node *ball = g_world->scene ? g_world->scene->getNode("Ball") : nullptr;
    Node3D *b3 = dynamic_cast<Node3D *>(ball);
    auto meta_int = [](const char *k) -> long {
        auto it = g_world->meta.find(k);
        return it != g_world->meta.end() && it->second.kind == MetaVal::INT ? (long)it->second.i : 0;
    };
    const std::string &sp = g_world->scene_path;
    std::string scene = sp.substr(sp.rfind('/') + 1);
    snprintf(buf, sizeof buf,
             "f=%ld %s ball=(%.2f,%.2f) pl=%.2f pr=%.2f score=%ld-%ld laps=%ld snd=%ld prt=%ld scenes=%ld err=%zu dead=%ld "
             "stale=%ld",
             g_world->frame, scene.c_str(), b3 ? b3->position.x : 0.0, b3 ? b3->position.z : 0.0,
             node_z("PaddleLeft"), node_z("PaddleRight"), meta_int("left"), meta_int("right"), meta_int("laps"),
             g_world->sounds, g_world->particles, g_world->scenes_loaded, g_world->errors.size(),
             g_world->dead_listeners, meta_int("stale"));
    return buf;
}

static long rss_kb()
{
    FILE *f = fopen("/proc/self/statm", "r");
    long a = 0, b = 0;
    if (f)
    {
        if (fscanf(f, "%ld %ld", &a, &b) != 2) b = 0;
        fclose(f);
    }
    return b * 4;
}

static void load_input(const char *path)
{
    FILE *f = fopen(path, "r");
    if (!f) { fprintf(stderr, "gamehost: no input file %s\n", path); exit(2); }
    char line[256];
    while (fgets(line, sizeof line, f))
    {
        char a[64], b[64], c[64];
        int n = sscanf(line, "%63s %63s %63s", a, b, c);
        if (n <= 0 || a[0] == '#') continue;
        if (strcmp(a, "repeat") == 0 && n >= 2) { g_world->repeat = atol(b); continue; }
        int k = n == 3 ? key_code(c) : -1;
        if (k < 0) { fprintf(stderr, "gamehost: bad input line: %s", line); exit(2); }
        g_world->keys.push_back({atol(a), atol(b), k});
    }
    fclose(f);
}

int main(int argc, char **argv)
{
    long frames = 600, every = 60, seed = 12345;
    bool mem = false, collect = false;
    const char *input = nullptr, *editor = nullptr;
    std::vector<const char *> pos;
    Game game;
    for (int i = 1; i < argc; i++)
    {
        if (!strcmp(argv[i], "--frames") && i + 1 < argc) frames = atol(argv[++i]);
        else if (!strcmp(argv[i], "--digest-every") && i + 1 < argc) every = atol(argv[++i]);
        else if (!strcmp(argv[i], "--input") && i + 1 < argc) input = argv[++i];
        else if (!strcmp(argv[i], "--seed") && i + 1 < argc) seed = atol(argv[++i]);
        else if (!strcmp(argv[i], "--vm-per-scene")) game.vm_per_scene = true;
        else if (!strcmp(argv[i], "--lenient")) game.lenient = true; /* the default mode of the VM, not strict */
        else if ((!strcmp(argv[i], "--reload-at") || !strcmp(argv[i], "--reload-every")) && i + 1 < argc)
        {
            const bool every = !strcmp(argv[i], "--reload-every");
            if (!parse_reload(argv[++i], every))
            {
                fprintf(stderr, "gamehost: %s takes N:file=source[,source...]\n", argv[i - 1]);
                return 2;
            }
        }
        else if (!strcmp(argv[i], "--editor") && i + 1 < argc) editor = argv[++i];
        else if (!strcmp(argv[i], "--mem")) mem = true;
        else if (!strcmp(argv[i], "--collect")) collect = true; /* a full collection between the phases of a frame */
        else if (!strcmp(argv[i], "--digest-keys") && i + 1 < argc)
        {
            std::string ks = argv[++i];
            for (size_t a = 0; a <= ks.size();)
            {
                size_t c = ks.find(',', a);
                if (c == std::string::npos) c = ks.size();
                if (c > a) g_digest_keys.push_back(ks.substr(a, c - a));
                a = c + 1;
            }
        }
        else pos.push_back(argv[i]);
    }
    if (pos.size() != 2)
    {
        fprintf(stderr, "usage: gamehost [--frames N] [--digest-every N] [--input FILE] [--vm-per-scene] [--seed S] [--mem] [--collect] [--digest-keys a,b,c] [--lenient] [--reload-at F:file=src] [--reload-every N:file=src,...] [--editor file:Class] GAME_DIR SCENE\n");
        return 2;
    }
    World world;
    g_world = &world;
    world.game_dir = pos[0];
    world.rng ^= (uint64_t)seed * 0x9E3779B97F4A7C15ULL;
    if (!world.rng) world.rng = 1;
    if (input) load_input(input);
    make_math_lib();
    world.root = new Node();
    world.root->name = "root";
    world.root->in_tree = true;
    world.root->ready_done = true;
    world.by_id[world.root->id] = world.root;
    g_tree_made++;

    game.load_scene(pos[1]);
    if (editor)
    {
        /* after the game's first VM: the editor script's top level may already drive it */
        g_editor_vm.reset(new VM());
        VM &ev = *g_editor_vm;
        ZenCallbacks cb = zen_default_callbacks();
        cb.print_err = capture_err;
        cb.print = capture_print;
        ev.set_callbacks(cb);
        ev.open_lib_globals(&zen_lib_base);
        ev.set_strict(!game.lenient);
        ev.register_lib(&g_math_lib);
        g_editor_host.reset(new Host(ev));
        HostSwap s(g_editor_host.get());
        bind_engine(ev);
        zen::bind::def_fn<&e_game_reload>(ev, "game_reload");
        zen::bind::def_fn<&e_game_hold>(ev, "game_hold");
        zen::bind::def_fn<&e_game_held>(ev, "game_held");
        zen::bind::def_fn<&e_game_call>(ev, "game_call");
        zen::bind::def_fn<&e_editor_class>(ev, "editor_class");
        Value inst = ev.make_instance(g_editor_host->script_class(editor), nullptr, 0);
        if (ev.had_error()) { fprintf(stderr, "gamehost: the editor's %s failed\n%s", editor, g_errbuf.c_str()); return 2; }
        g_editor_inst = zen::Ref(ev, inst);
    }
    const float dt = 1.0f / 60.0f;
    uint64_t h = 0xcbf29ce484222325ULL;
    auto t0 = std::chrono::steady_clock::now();
    auto t_mark = t0;
    long f_mark = 0;
    auto mem_line = [&](const char *when) {
        if (!mem) return;
        auto now = std::chrono::steady_clock::now();
        double seg = std::chrono::duration<double, std::milli>(now - t_mark).count();
        long nf = world.frame - f_mark;
        /* the time is on stderr: the digest output stays the same from run to run */
        printf("mem %s f=%ld rss=%ld KB gc=%zu B collections=%zu nodes=%ld orphans=%zu vms=%ld\n", when, world.frame,
               rss_kb(), g_host ? g_host->vm.get_gc().bytes_allocated : (size_t)0,
               g_host ? g_host->vm.get_gc().collections : (size_t)0, g_nodes_alive, world.orphans.size(), world.vms_made);
        if (nf > 0) fprintf(stderr, "time f=%ld %.4f ms/frame over the last %ld frames, nodes=%ld\n", world.frame, seg / (double)nf, nf, g_nodes_alive);
        t_mark = now;
        f_mark = world.frame;
    };
    long made_mark = g_tree_made, freed_mark = g_tree_freed;
    mem_line("start");
    for (world.frame = 0; world.frame < frames && !world.quit; world.frame++)
    {
        world.held_prev.swap(world.held);
        world.held.clear();
        long f = world.repeat > 0 ? world.frame % world.repeat : world.frame;
        for (auto &k : world.keys)
            if (f >= std::get<0>(k) && f < std::get<1>(k)) world.held.insert(std::get<2>(k));

        walk(world.root, dt, true);
        if (collect) g_host->vm.collect();
        physics_step(dt);
        if (collect) g_host->vm.collect();
        walk(world.root, dt, false);
        if (collect) g_host->vm.collect();
        if (g_editor_vm)
        {
            HostSwap s(g_editor_host.get());
            Value a[1] = {val_int(world.frame)};
            g_errbuf.clear();
            g_editor_vm->invoke(g_editor_inst.get(), "tick", a, 1);
            g_editor_host->check("editor");
            if (collect) g_editor_vm->collect();
        }
        world.peak_alive = std::max(world.peak_alive, (long)world.by_id.size());
        flush();
        /* inside the scene: the scene change itself does not count */
        world.peak_born = std::max(world.peak_born, g_tree_made - made_mark);
        world.peak_died = std::max(world.peak_died, g_tree_freed - freed_mark);
        /* script reloads at the end of the frame, before a scene change */
        for (ReloadPlan &r : g_reloads)
        {
            const long f1 = world.frame + 1;
            if ((r.at >= 0 && f1 == r.at) || (r.every > 0 && f1 % r.every == 0))
            {
                reload_script(r.file, r.sources[r.next % r.sources.size()]);
                r.next++;
            }
        }
        if (!world.pending_scene.empty()) game.change_scene();
        if (collect) g_host->vm.collect();
        made_mark = g_tree_made;
        freed_mark = g_tree_freed;

        if (every > 0 && (world.frame + 1) % every == 0)
        {
            std::string l = digest_line();
            h = fnv(h, l);
            printf("%s\n", l.c_str());
        }
        if (world.frame == frames / 2) mem_line("middle");
        else if (frames >= 10 && world.frame > 0 && world.frame % (frames / 10) == 0) mem_line("at");
    }
    double ms = std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - t0).count();
    std::string last = digest_line();
    h = fnv(h, last);
    printf("end %s\n", last.c_str());
    mem_line("end");
    printf("errors %zu\n", world.errors.size());
    std::map<std::string, int> grouped;
    for (auto &e : world.errors) grouped[e]++;
    for (auto &kv : grouped) printf("  %dx %s\n", kv.second, kv.first.c_str());
    printf("digest %016llx\n", (unsigned long long)h);
    fprintf(stderr, "time %.1f ms, %.4f ms/frame, %ld frames\n", ms, ms / (double)(world.frame ? world.frame : 1), world.frame);

    game.free_scene();
    game.drop_vm();
    g_editor_held.clear();
    g_editor_inst.reset();
    {
        HostSwap s(g_editor_host.get());
        g_editor_host.reset();
    }
    g_editor_vm.reset();
    delete world.root;
    g_world = nullptr;
    return 0;
}
