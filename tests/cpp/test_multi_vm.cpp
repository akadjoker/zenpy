/*
** test_multi_vm.cpp — several VMs in one process, one after the other (J40 10g).
**
** VM::run starts the script in the main fiber with stack_top = stack + num_regs, and the GC marks every
** register below stack_top. The registers the script has not written yet held whatever was there: the
** arena's uninitialised memory in a new VM (often a freed block of the VM before it: dangling pointers
** into its objects), or the previous run's values in the same VM (objects swept since). A collection
** before those registers were written marked them: a crash in gc_collect, the first time in
** test_embedding's test_signal_damaged once the allocation pattern changed enough (found on the JIT branch).
**
**   1. Two VMs in a row, the first with a hot loop keeping lists in many registers, the second collecting
**      before its high registers are written; repeated so a freed block gets reused (small: the ASAN build
**      collects at every allocation).
**      Without the fix this crashed in a Release build (not deterministic: it needs the stale bits).
**   2. Deterministic: the main fiber's stack filled with a sentinel before run(); a GC hook checks that no
**      register below stack_top still holds it while the script runs.
*/

#include "vm.h"
#include "compiler.h"
#include "memory.h"
#include "module.h"

#include <cstdio>
#include <cstring>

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

    printf("\nResults: %d passed, %d failed\n", g_tests_passed, g_tests_failed);
    return g_tests_failed > 0 ? 1 : 0;
}
