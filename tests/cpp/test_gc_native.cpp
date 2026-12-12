/*
** test_gc_native.cpp — natives running with the GC live (ZEN_NATIVE_GC_SAFE).
**
** The default convention pauses the GC for the whole native call. A GC_SAFE
** native runs with the collector on and roots what it keeps via vm->root().
** This test proves the mechanism the only way that counts:
**
**   1. a GC_SAFE native builds 200k unique strings — collections MUST have
**      happened while it ran (the counter says so), and nothing it built
**      may have been swept (the script checks every element).
**   2. the default convention still collects zero times mid-native.
**   3. vm->root() overflow raises a clean runtime error, not a corruption.
*/

#include "vm.h"
#include "compiler.h"
#include "module.h"
#include "memory.h"

#include <cstdio>
#include <cstring>

using namespace zen;

static int g_tests_passed = 0;
static int g_tests_failed = 0;

#define TEST(name) printf("  %-52s", name)
#define PASS() do { printf("OK\n"); g_tests_passed++; } while (0)
#define FAIL(msg) do { printf("FAIL: %s\n", msg); g_tests_failed++; } while (0)
#define CHECK(cond, msg) do { if (cond) PASS(); else FAIL(msg); } while (0)

static bool run_source(VM &vm, const char *source)
{
    Compiler compiler;
    ObjFunc *fn = compiler.compile(&vm.get_gc(), &vm, source, "<gc>");
    if (!fn)
        return false;
    vm.run(fn);
    return !vm.had_error();
}

/* Collections observed inside the most recent burst call. */
static size_t g_cycles_in_native = 0;
/* Whether the burst under test runs GC_SAFE (collect mid-call) or paused. */
static bool nat_burst_gc_safe = true;

/* burst(n) → array of n unique strings. The GC_SAFE discipline in one place:
** the array is rooted through the args window, the string in flight through
** one reusable vm->root() slot — array_push can allocate before storing. */
static int nat_burst(VM *vm, Value *args, int nargs)
{
    if (nargs != 1 || !is_int(args[0]))
    { vm->runtime_error("burst: expected int"); return -1; }
    int64_t n = args[0].as.integer;

    GC *gc = &vm->get_gc();
    size_t before = gc->collections;

    ObjArray *arr = new_array(gc);
    args[0] = val_obj((Obj *)arr);
    Value *tmp = vm->root(val_nil());
    if (!tmp)
        return -1;

    char buf[32];
    for (int64_t i = 0; i < n; i++)
    {
        int len = snprintf(buf, sizeof(buf), "item-%lld", (long long)i);
        *tmp = val_obj((Obj *)vm->make_string(buf, len));
        array_push(gc, arr, *tmp);
        /* The VM's natural trigger points are sparse by design (objects are
        ** born BLACK from the arena; growth reallocs pause around
        ** themselves), so force real cycles to exercise the rooting: every
        ** live object this native holds must survive each one. */
        if ((i & 4095) == 0 && (nat_burst_gc_safe))
            vm->collect();
    }

    g_cycles_in_native = gc->collections - before;
    return 1;
}

/* Same construction under the default paused convention: no explicit
** collects — the point is that allocations alone never trigger one. */
static int nat_burst_paused(VM *vm, Value *args, int nargs)
{
    nat_burst_gc_safe = false;
    int r = nat_burst(vm, args, nargs);
    nat_burst_gc_safe = true;
    return r;
}

/* root_flood() → forces the fiber stack to run out of root slots. */
static int nat_root_flood(VM *vm, Value *args, int nargs)
{
    (void)args; (void)nargs;
    for (int i = 0; i < 1000000; i++)
        if (!vm->root(val_int(i)))
            return -1; /* runtime error already raised */
    return 0;
}

/* Native destructors must receive the VM, whoever frees the object: a
** collection, VM::destroy_instance() or the VM's own destructor. */
static VM *g_dtor_vm = nullptr;
static int g_dtor_good = 0;
static int g_dtor_bad = 0;

static void *probe_ctor(VM *, int, Value *) { return &g_dtor_good; }
static void probe_dtor(VM *vm, void *)
{
    if (vm && vm == g_dtor_vm) g_dtor_good++; else g_dtor_bad++;
}
static void probe_struct_dtor(VM *vm, void *)
{
    if (vm && vm == g_dtor_vm) g_dtor_good++; else g_dtor_bad++;
}

static void test_dtor_vm()
{
    g_dtor_good = g_dtor_bad = 0;
    {
        VM vm;
        g_dtor_vm = &vm;
        vm.open_lib_globals(&zen_lib_base);
        vm.def_class("Probe").ctor(probe_ctor).dtor(probe_dtor).end();
        NativeStructDef *def = vm.register_native_struct("ProbeS", 8, nullptr, probe_struct_dtor)
                                   .i32("a", 0)
                                   .end();

        TEST("class destructor receives the VM in a collection");
        bool ok = run_source(vm, "for i in range(100):\n    p = Probe()\np = None\ncollect()\ncollect()\n");
        CHECK(ok && g_dtor_good >= 99 && g_dtor_bad == 0, "destructor ran without the VM");

        TEST("native struct destructor receives the VM");
        int before = g_dtor_good;
        for (int i = 0; i < 100; i++)
            vm.make_native_struct(def);
        vm.collect();
        vm.collect();
        CHECK(g_dtor_good - before >= 99 && g_dtor_bad == 0, "destructor ran without the VM");

        run_source(vm, "keep = Probe()\n"); /* freed by the VM's destructor */
    }
    TEST("destructors receive the VM at VM teardown");
    CHECK(g_dtor_bad == 0, "destructor ran without the VM");
    g_dtor_vm = nullptr;
}

/* J24: native types whose instances own memory, left to the GC by scripts that keep
** them in lists, dicts, closures and class attributes and drop them in any order.
** Every constructor must be matched by one destructor, and the objects still
** referenced must keep their data. */
struct Owned { int *data; };
struct OwnedPt { int x, y; };
static int g_owned_ctor = 0, g_owned_dtor = 0, g_pt_ctor = 0, g_pt_dtor = 0;

static void *owned_ctor(VM *, int argc, Value *args)
{
    Owned *o = new Owned;
    o->data = new int[16];
    o->data[0] = (argc > 0 && is_int(args[0])) ? (int)args[0].as.integer : 0;
    g_owned_ctor++;
    return o;
}
static void owned_dtor(VM *, void *p)
{
    Owned *o = (Owned *)p;
    delete[] o->data;
    delete o;
    g_owned_dtor++;
}
static int owned_value(VM *, Value *args, int)
{
    Owned *o = zen_instance_data<Owned>(args[-1]);
    args[0] = val_int(o ? o->data[0] : -1);
    return 1;
}
static void owned_pt_ctor(VM *, void *buf, int argc, Value *args)
{
    ((OwnedPt *)buf)->x = (argc > 0 && is_int(args[0])) ? (int)args[0].as.integer : 0;
    g_pt_ctor++;
}
static void owned_pt_dtor(VM *, void *) { g_pt_dtor++; }

static void test_native_types_left_to_gc()
{
    g_owned_ctor = g_owned_dtor = g_pt_ctor = g_pt_dtor = 0;
    {
        VM vm;
        vm.open_lib_globals(&zen_lib_base);
        vm.def_class("Owned").ctor(owned_ctor).dtor(owned_dtor).method("value", owned_value, 0).end();
        vm.register_native_struct("OwnedPt", sizeof(OwnedPt), owned_pt_ctor, owned_pt_dtor)
            .i32("x", offsetof(OwnedPt, x))
            .i32("y", offsetof(OwnedPt, y))
            .end();

        TEST("native instances survive while referenced");
        bool ok = run_source(vm,
            "class Sub(Owned):\n"
            "    def twice(self):\n"
            "        return self.value() * 2\n"
            "last_box = None\n"
            "def reader(i):\n"
            "    o = Owned(i)\n"
            "    def get():\n"
            "        return o.value()\n"
            "    return get\n"
            "def churn():\n"
            "    global last_box\n"
            "    keep = []\n"
            "    table = {}\n"
            "    for i in range(1500):\n"
            "        get = reader(i)\n"
            "        s = Sub(i)\n"
            "        p = OwnedPt(i)\n"
            "        last_box = Owned(i)\n"
            "        if i % 50 == 0:\n"
            "            keep.append([i, get, s, p])\n"
            "            table[i] = Owned(i)\n"
            "        if i % 500 == 499:\n"
            "            del table[i - 499]\n"
            "            keep.pop(len(keep) // 2)\n"
            "        junk = [0] * 50\n"
            "    for k in keep:\n"
            "        i, get, s, p = k\n"
            "        assert get() == i and s.twice() == 2 * i and p.x == i\n"
            "    for i in table:\n"
            "        assert table[i].value() == i\n"
            "    assert last_box.value() == 1499\n"
            "churn()\n"
            "last_box = None\n"
            "collect()\n"
            "collect()\n");
        CHECK(ok, "script failed: an object still in use was freed");

        TEST("dropped native instances are destroyed by the GC");
        vm.collect();
        vm.collect();
        CHECK(g_owned_ctor == 4530 && g_owned_ctor - g_owned_dtor <= 4 &&
                  g_pt_ctor == 1500 && g_pt_ctor - g_pt_dtor <= 2,
              "objects left alive after the references were dropped");
    }
    TEST("every constructor matched by one destructor");
    CHECK(g_owned_dtor == g_owned_ctor && g_pt_dtor == g_pt_ctor, "constructor and destructor counts differ");
}

#ifdef ZEN_ASAN
/* An object freed by the sweep must be invisible to the program: without the arena's poisoning ASAN sees none of it. */
static Obj *swept_object(VM &vm)
{
    Obj *o = (Obj *)new_array(&vm.get_gc());
    vm.collect();
    vm.collect();
    return o;
}

static void test_asan_sees_swept_objects()
{
    VM vm;
    TEST("ASAN sees a live object as live");
    Obj *live = (Obj *)new_array(&vm.get_gc());
    CHECK(!__asan_region_is_poisoned(live, sizeof(ObjArray)), "a live object is poisoned");

    TEST("ASAN sees a swept object as freed");
    Obj *o = swept_object(vm);
    CHECK(__asan_address_is_poisoned(o) && __asan_address_is_poisoned((char *)o + sizeof(ObjArray) - 1),
          "a swept object can still be read");
}
#endif

int main(int argc, char **argv)
{
#ifdef ZEN_ASAN
    /* Reads a swept object on purpose: must end in an ASAN report, never in the line below. */
    if (argc > 1 && strcmp(argv[1], "--use-after-free") == 0)
    {
        VM vm;
        volatile Obj *o = swept_object(vm);
        printf("read %d from a swept object\n", (int)o->type);
        return 0;
    }
#endif
    (void)argc;
    (void)argv;
    printf("=== GC-safe natives ===\n");
    test_dtor_vm();
    test_native_types_left_to_gc();
#ifdef ZEN_ASAN
    test_asan_sees_swept_objects();
#endif

    {
        VM vm;
        vm.open_lib_globals(&zen_lib_base);
        vm.def_native("burst", nat_burst, 1, ZEN_NATIVE_GC_SAFE);

        TEST("GC_SAFE native survives live collections");
        bool ok = run_source(vm,
            "a = burst(200000)\n"
            "assert len(a) == 200000\n"
            "assert a[0] == \"item-0\"\n"
            "assert a[123456] == \"item-123456\"\n"
            "assert a[199999] == \"item-199999\"\n");
        CHECK(ok, "script failed — something was swept or corrupted");

        TEST("collections really happened mid-call");
        CHECK(g_cycles_in_native >= 40, "fewer cycles than forced — trigger broken");
        printf("      (%zu collection(s) inside one call)\n", g_cycles_in_native);
    }

    {
        VM vm;
        vm.open_lib_globals(&zen_lib_base);
        vm.def_native("burst", nat_burst_paused, 1); /* default: paused */

        TEST("default convention still pauses the GC");
        bool ok = run_source(vm,
            "a = burst(200000)\n"
            "assert len(a) == 200000\n"
            "assert a[199999] == \"item-199999\"\n");
        CHECK(ok && g_cycles_in_native == 0, "expected zero cycles mid-native");
    }

    {
        VM vm;
        vm.open_lib_globals(&zen_lib_base);
        vm.def_native("flood", nat_root_flood, 0, ZEN_NATIVE_GC_SAFE);

        TEST("root overflow is a clean runtime error");
        bool ok = run_source(vm, "flood()\n");
        CHECK(!ok, "flood was expected to raise");
    }

    {
        /* The stack_top restore after a native must leave the interpreter
        ** healthy: keep computing afterwards. */
        VM vm;
        vm.open_lib_globals(&zen_lib_base);
        vm.def_native("burst", nat_burst, 1, ZEN_NATIVE_GC_SAFE);

        TEST("interpreter healthy after GC_SAFE calls");
        bool ok = run_source(vm,
            "total = 0\n"
            "for i in range(10):\n"
            "    total += len(burst(1000))\n"
            "assert total == 10000\n");
        CHECK(ok, "post-native execution broke");
    }

    printf("\n  passed: %d  failed: %d\n", g_tests_passed, g_tests_failed);
    return g_tests_failed == 0 ? 0 : 1;
}
