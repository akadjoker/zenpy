/*
** test_multi_vm.cpp — several VMs in one process, one after the other.
**
** VM::run starts the script in the main fiber with stack_top = stack + num_regs, and the GC marks every
** register below stack_top. The registers the script has not written yet held whatever was there: the
** arena's uninitialised memory in a new VM (often a freed block of the VM before it: dangling pointers
** into its objects), or the previous run's values in the same VM (objects swept since). A collection
** before those registers were written marked them: a crash in gc_collect, the first time in
** test_embedding's test_signal_damaged once the allocation pattern changed enough.
**
**   1. Two VMs in a row, the first with a hot loop keeping lists in many registers, the second collecting
**      before its high registers are written; repeated so a freed block gets reused (small: the ASAN build
**      collects at every allocation).
**      Without the fix this crashed in a Release build (not deterministic: it needs the stale bits).
**   2. Deterministic: the main fiber's stack filled with a sentinel before run(); a GC hook checks that no
**      register below stack_top still holds it while the script runs.
**   3. Bug 177: two VMs alive with the same zen_bind type.
**   4. Bugs 179 and 180: a VM run from inside a native of another (an editor that has the game VM run code): the
**      thread's running VM for the dict code, and the modules being imported, are put back / kept per VM.
**   5. The net module's socket table, per thread: each socket belongs to the VM that opened it; ~VM closes them.
*/

#include "vm.h"
#include "compiler.h"
#include "memory.h"
#include "module.h"
#include "zen_bind.hpp"

#include <cstdio>
#include <cstring>
#ifdef __linux__
#include <dirent.h>
#endif

using namespace zen;

static int g_tests_passed = 0;
static int g_tests_failed = 0;

#define TEST(name) printf("  %-60s", name)
#define PASS() do { printf("OK\n"); g_tests_passed++; } while (0)
#define FAIL(msg) do { printf("FAIL: %s\n", msg); g_tests_failed++; } while (0)
#define CHECK(cond, msg) do { if (cond) PASS(); else FAIL(msg); } while (0)

static bool run_source(VM &vm, const char *source)
{
    Compiler compiler;
    ObjFunc *fn = compiler.compile(&vm.get_gc(), &vm, source, "<multi_vm>");
    if (!fn)
        return false;
    vm.run(fn);
    return !vm.had_error();
}

/* the first VM: a hot loop, many registers holding lists */
static const char *kFirst =
    "def fill(n):\n"
    "    t = 0\n"
    "    for i in range(n):\n"
    "        a = [i]\n        b = [i, 1]\n        c = [i, 2]\n        d = [i, 3]\n"
    "        e = [i, 4]\n        f = [i, 5]\n        g = [i, 6]\n        h = [i, 7]\n"
    "        t += len(a) + len(b) + len(c) + len(d) + len(e) + len(f) + len(g) + len(h)\n"
    "    return t\n"
    "total = fill(3000)\n"
    "rows = [[k, str(k)] for k in range(300)]\n"
    "w = [rows[0], rows[1], rows[2], rows[3], rows[4], rows[5], rows[6], rows[7], rows[8], rows[9]]\n";

/* the second: collects first (a small threshold), then a wide expression (registers written late) */
static const char *kSecond =
    "junk = [[k, str(k)] for k in range(3000)]\n"
    "def f(*xs):\n"
    "    return len(xs)\n"
    "n = f(1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24)\n";

/* ---- 2: the sentinel ---- */
static const int64_t kSentinel = 0x5EED5EED5EEDLL;
static VM *g_vm = nullptr;
static int g_collections = 0, g_stale = 0;

static void check_registers(GC *, void *)
{
    g_collections++;
    const ObjFiber *fb = g_vm->current_fiber();
    for (const Value *v = fb->stack; v < fb->stack_top; v++)
        if (v->type == VAL_INT && v->as.integer == kSentinel)
            g_stale++;
}

/* ---- bug 177: the same C++ type bound in two live VMs (an editor and a game) ---- */
struct Thing
{
    int hp = 10;
};
static Thing g_host_thing, g_twin;
static int thing_hp(VM *, Thing *t) { return t->hp; }
static int thing_sum(VM *, Thing *a, Thing *b) { return a->hp + b->hp; }
static Thing *thing_twin(VM *, Thing *) { return &g_twin; }
static void bind_thing(VM &vm)
{
    zen::bind::def_class<Thing>(vm, "Thing")
        .ctor<>()
        .dtor()
        .method<&thing_hp>("hp")
        .method<&thing_sum>("sum")
        .method<&thing_twin>("twin")
        .end();
}
static const char *kUseThings =
    "made = [Thing() for i in range(50)]\n"
    "hosted.hp()\n"
    "out = made[0].sum(hosted) + hosted.sum(made[1]) + made[2].twin().hp()\n"
    "class Sub(Thing):\n"
    "    pass\n"
    "out = out + Sub().sum(hosted)\n";

/* a native of one VM that has another VM run a script (an editor driving the game VM) */
static VM *g_other = nullptr;
static const char *g_other_src = "";
static bool g_other_ok = false;
static void run_other(VM *)
{
    if (!g_other) return;
    g_other_ok = run_source(*g_other, g_other_src);
    g_other->clear_error();
}
static void no_op(VM *) {}

#ifdef __linux__
/* the process's open descriptors */
static int count_open_fds()
{
    int n = 0;
    if (DIR *d = opendir("/proc/self/fd"))
    {
        while (dirent *e = readdir(d))
            if (e->d_name[0] != '.') n++;
        closedir(d);
    }
    return n;
}
#endif

int main()
{
    printf("=== Several VMs in one process ===\n");

    TEST("two VMs in a row, the first with a hot loop (x10)");
    bool ok = true;
    for (int round = 0; round < 10 && ok; round++)
    {
        {
            VM first;
            first.open_lib_globals(&zen_lib_base);
            ok = run_source(first, kFirst) && first.get_global("total").type == VAL_INT &&
                 first.get_global("total").as.integer == 3000 * 15;
        }
        if (!ok)
            break;
        VM second;
        second.open_lib_globals(&zen_lib_base);
        second.set_gc_tuning(64 * 1024, 1.5f);
        ok = run_source(second, kSecond) && second.get_global("n").type == VAL_INT &&
             second.get_global("n").as.integer == 24;
    }
    CHECK(ok, "a script failed");

    TEST("no register below stack_top is stale while the script runs");
    {
        VM vm;
        vm.open_lib_globals(&zen_lib_base);
        vm.set_gc_tuning(64 * 1024, 1.5f);
        ObjFiber *fb = vm.current_fiber();
        for (Value *v = fb->stack; v < fb->stack_end; v++)
            *v = val_int(kSentinel);
        g_vm = &vm;
        vm.get_gc().extra_mark = check_registers;
        vm.get_gc().extra_mark_ud = nullptr;
        const bool ran = run_source(vm, kSecond);
        vm.get_gc().extra_mark = nullptr;
        char msg[96];
        snprintf(msg, sizeof msg, "%d stale registers seen in %d collections (ran: %d)", g_stale, g_collections, ran);
        CHECK(ran && g_collections > 0 && g_stale == 0, msg);
    }

    TEST("the same VM run twice: the second run starts from cleared registers");
    {
        VM vm;
        vm.open_lib_globals(&zen_lib_base);
        vm.set_gc_tuning(64 * 1024, 1.5f);
        bool ran = run_source(vm, kFirst);
        ObjFiber *fb = vm.current_fiber();
        for (Value *v = fb->stack; v < fb->stack_end; v++)
            *v = val_int(kSentinel);
        g_vm = &vm;
        g_collections = g_stale = 0;
        vm.get_gc().extra_mark = check_registers;
        ran = run_source(vm, kSecond) && ran;
        vm.get_gc().extra_mark = nullptr;
        char msg[96];
        snprintf(msg, sizeof msg, "%d stale registers seen in %d collections (ran: %d)", g_stale, g_collections, ran);
        CHECK(ran && g_collections > 0 && g_stale == 0, msg);
    }


    TEST("177: the game VM goes; the editor keeps making, passing, returning");
    {
        g_twin.hp = 5;
        VM editor;
        editor.open_lib_globals(&zen_lib_base);
        bind_thing(editor);
        bool fine = true;
        {
            VM game;
            game.open_lib_globals(&zen_lib_base);
            bind_thing(game);
            game.def_global("hosted", zen::bind::wrap(game, &g_host_thing));
            editor.def_global("hosted", zen::bind::wrap(editor, &g_host_thing));
            fine = run_source(game, kUseThings) && run_source(editor, kUseThings);
            game.collect();
        }
        for (int round = 0; round < 3 && fine; round++)
        {
            editor.def_global("hosted", zen::bind::wrap(editor, &g_host_thing));
            fine = run_source(editor, kUseThings) && editor.get_global("out").type == VAL_INT &&
                   editor.get_global("out").as.integer == 20 + 20 + 5 + 20;
            editor.collect();
        }
        CHECK(fine, "the editor failed after the game VM went");
    }

    TEST("177: A binds, B binds after, A wraps: the instance has A's class");
    {
        VM a, b;
        a.open_lib_globals(&zen_lib_base);
        b.open_lib_globals(&zen_lib_base);
        bind_thing(a);
        bind_thing(b);
        Value w = zen::bind::wrap(a, &g_host_thing);
        ObjClass *ka = zen::bind::class_of<Thing>(a), *kb = zen::bind::class_of<Thing>(b);
        const bool right = is_instance(w) && as_instance(w)->klass == ka && ka != kb && ka && kb &&
                           zen::bind::is_a<Thing>(w);
        a.def_global("hosted", w);
        CHECK(right && run_source(a, kUseThings), "the wrapped instance has the other VM's class");
    }

    TEST("177: a VM that did not bind the type: wrap is an error, not a crash");
    {
        VM bound, plain;
        bound.open_lib_globals(&zen_lib_base);
        plain.open_lib_globals(&zen_lib_base);
        bind_thing(bound);
        ZenCallbacks cb = zen_default_callbacks();
        cb.print_err = [](const char *, int, void *) {};
        plain.set_callbacks(cb);
        Value w = zen::bind::wrap(plain, &g_host_thing);
        CHECK(is_nil(w) && plain.had_error(), "wrap in an unbound VM did not fail");
        plain.clear_error();
    }

    /* 179 and 180: a VM run from inside a native of another, as an editor that has the game VM run code */
    TEST("179: A's dict calls A's __eq__ after a native ran B");
    {
        VM a, b;
        a.open_lib_globals(&zen_lib_base);
        b.open_lib_globals(&zen_lib_base);
        ZenCallbacks quiet = zen_default_callbacks();
        quiet.print_err = [](const char *, int, void *) {};
        b.set_callbacks(quiet);
        g_other = &b;
        g_other_src = "z = [i for i in range(3)]\n";
        zen::bind::def_fn<&run_other>(a, "run_other");
        const bool ok = run_source(a, "class K:\n"
                                      "    def __init__(self, v):\n"
                                      "        self.v = v\n"
                                      "    def __hash__(self):\n"
                                      "        return hash(self.v)\n"
                                      "    def __eq__(self, o):\n"
                                      "        return isinstance(o, K) and self.v == o.v\n"
                                      "d = {K(1): 'one', K(2): 'two'}\n"
                                      "run_other()\n"
                                      "assert d[K(2)] == 'two'\n"
                                      "assert K(1) in d\n");
        g_other = nullptr;
        /* without the fix A's __eq__ ran on B: an error in B, d[K(2)] gave None in A */
        CHECK(ok && !b.had_error(), "A's dict lookups went to the VM that ran last");
    }

    TEST("180: B imports a module A is importing: B runs its own copy");
    {
        VM a, b;
        a.open_lib_globals(&zen_lib_base);
        b.open_lib_globals(&zen_lib_base);
        ZenCallbacks quiet = zen_default_callbacks();
        quiet.print_err = [](const char *, int, void *) {};
        b.set_callbacks(quiet);
        const char *mod = "first = 1\nsecond = 2\nWHO = 'mine'\nrun_other()\n";
        a.add_module_source("mvm_bug180_mod", mod);
        b.add_module_source("mvm_bug180_mod", mod);
        g_other = &b;
        g_other_src = "import mvm_bug180_mod\nassert mvm_bug180_mod.WHO == 'mine'\n";
        zen::bind::def_fn<&run_other>(a, "run_other");
        zen::bind::def_fn<&no_op>(b, "run_other");
        const bool ok = run_source(a, "import mvm_bug180_mod\nassert mvm_bug180_mod.WHO == 'mine'\n");
        g_other = nullptr;
        /* without the fix B got a module built from A's import frame: no WHO */
        CHECK(ok && g_other_ok, "B's import was answered from A's import frame");
    }

#if !defined(ZEN_NO_MODULE_NET) && defined(__linux__)
    TEST("net: B cannot use or close A's socket; A's ~VM closes its own");
    {
        VM *pa = new VM();
        VM &a = *pa;
        a.open_lib_globals(&zen_lib_base);
        a.register_lib(&zen_lib_net);
        /* two unbound UDP sockets: no network needed */
        const bool a_ok = run_source(a, "import net\n"
                                        "h1 = net.udp_create()\n"
                                        "h2 = net.udp_create()\n"
                                        "assert net.set_blocking(h1, False) and net.set_blocking(h2, False)\n");
        const int fds_a = count_open_fds();
        bool b_ok = false;
        {
            VM b;
            b.open_lib_globals(&zen_lib_base);
            b.register_lib(&zen_lib_net);
            b.def_global("h1", a.get_global("h1"));
            b.def_global("h2", a.get_global("h2"));
            /* without the fix both calls reach A's socket and the close closes it */
            b_ok = run_source(b, "import net\n"
                                 "assert not net.set_blocking(h1, True)\n"
                                 "assert not net.close(h2)\n");
        }
        const bool a_still = run_source(a, "assert net.set_blocking(h1, True) and net.set_blocking(h2, True)\n");
        const int fds_before_end = count_open_fds();
        delete pa;
        const int fds_after = count_open_fds();
        /* B going closed none of A's; A going closed both */
        CHECK(a_ok && b_ok && a_still && fds_before_end == fds_a && fds_after == fds_a - 2,
              "another VM used or closed A's socket, or A's sockets stayed open");
    }
#endif

    printf("\nResults: %d passed, %d failed\n", g_tests_passed, g_tests_failed);
    return g_tests_failed > 0 ? 1 : 0;
}
