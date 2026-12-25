 /*
** test_embedding.cpp — Tests C++ <-> Script bidirectional communication.
**
** Tests:
**   1. C++ defines native function, script calls it
**   2. Script defines function, C++ calls it via call_global
**   3. Bidirectional: native calls back into script
**   4. Shared globals between C++ and script
**   5. C++ invokes script method on instance
**   6. Incremental execution (multiple run_source)
**   7. Native struct (C++ pointer in script)
**   8. Script class inherits from C++ class
**   9. StructBuilder — C++ defines record, script uses it
**  10. ClassBuilder with native ctor/dtor + native_data
**  11. ClassBuilder::property (native properties), make_instance_borrowed
*/

#include "vm.h"
#include "compiler.h"
#include "module.h"
#include "memory.h"
#include "bytecode.h"
#include "zen_bind.hpp"
#include "test_platform.h"

#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <utility>
#include <functional>
#include <string>
#include <chrono>
#include <clocale>
#include <thread>
#include <vector>
#if defined(__EMSCRIPTEN__)
#include <emscripten.h>
#endif

using namespace zen;

static int g_tests_passed = 0;
static int g_tests_failed = 0;

#define TEST(name) printf("  %-50s", name)
#define PASS() do { printf("OK\n"); g_tests_passed++; } while(0)
#define FAIL(msg) do { printf("FAIL: %s\n", msg); g_tests_failed++; } while(0)
#define CHECK(cond, msg) do { if (cond) PASS(); else FAIL(msg); } while(0)

/* =========================================================
** Helper: compile + run source in a VM
** ========================================================= */
static bool run_source(VM &vm, const char *source, const char *name = "<test>")
{
    Compiler compiler;
    ObjFunc *fn = compiler.compile(&vm.get_gc(), &vm, source, name);
    if (!fn) return false;
    vm.run(fn);
    return true;
}

/* =========================================================
** TEST 1: C++ defines native, script calls it
** ========================================================= */
static int native_add(VM *vm, Value *args, int nargs)
{
    (void)vm; (void)nargs;
    int64_t a = args[0].as.integer;
    int64_t b = args[1].as.integer;
    args[0] = val_int(a + b);
    return 1;
}

static int native_concat(VM *vm, Value *args, int nargs)
{
    (void)nargs;
    ObjString *a = as_string(args[0]);
    ObjString *b = as_string(args[1]);

    int len = a->length + b->length;
    char *buf = (char *)malloc(len + 1);
    memcpy(buf, a->chars, a->length);
    memcpy(buf + a->length, b->chars, b->length);
    buf[len] = '\0';

    ObjString *result = intern_string(&vm->get_gc(), buf, len, hash_string(buf, len));
    free(buf);
    args[0] = val_obj((Obj *)result);
    return 1;
}

static void test_native_from_script()
{
    printf("\n[Test 1] C++ native called from script\n");

    VM vm;
    vm.open_lib_globals(&zen_lib_base);

    vm.def_native("native_add", native_add, 2);
    vm.def_native("native_concat", native_concat, 2);

    TEST("native_add(10, 20) == 30");
    run_source(vm, "result = native_add(10, 20)");
    Value r = vm.get_global("result");
    CHECK(r.type == VAL_INT && r.as.integer == 30, "expected 30");

    TEST("native_add(100, -50) == 50");
    run_source(vm, "result = native_add(100, -50)");
    r = vm.get_global("result");
    CHECK(r.type == VAL_INT && r.as.integer == 50, "expected 50");

    TEST("native_concat('hello', ' world')");
    run_source(vm, "result = native_concat('hello', ' world')");
    r = vm.get_global("result");
    CHECK(is_string(r) && strcmp(as_string(r)->chars, "hello world") == 0,
          "expected 'hello world'");
}

/* =========================================================
** TEST 1b: C++ -> native boundary hardening
** ========================================================= */
static int native_zero_result(VM *vm, Value *args, int nargs)
{
    (void)vm; (void)nargs;
    args[0] = val_int(42);
    return 1;
}

static int g_native_method_calls = 0;
static int g_cpp_native_was_paused = 0;

static int native_sum_many(VM *vm, Value *args, int nargs)
{
    (void)vm;
    if (!is_instance(args[-1]))
        return -1;
    g_native_method_calls++;
    int64_t total = 0;
    for (int i = 0; i < nargs; i++)
        total += args[i].as.integer;
    args[0] = val_int(total);
    return 1;
}

static int native_gc_safe_probe(VM *vm, Value *args, int nargs)
{
    (void)nargs;
    g_cpp_native_was_paused = vm->get_gc().pause_depth > 0;
    args[0] = val_bool(g_cpp_native_was_paused != 0);
    return 1;
}

static void test_cpp_native_boundary()
{
    printf("\n[Test 1b] C++ -> native call boundary\n");

    VM vm;
    vm.open_lib_globals(&zen_lib_base);
    vm.def_native("zero_result", native_zero_result, 0);
    vm.def_native("gc_safe_probe", native_gc_safe_probe, 0, ZEN_NATIVE_GC_SAFE);

    TEST("zero-arg native returns safely through call_global");
    Value r = vm.call_global("zero_result", nullptr, 0);
    CHECK(!vm.had_error() && is_int(r) && r.as.integer == 42, "expected 42");

    TEST("GC_SAFE native is paused through C++ call_global");
    g_cpp_native_was_paused = 0;
    r = vm.call_global("gc_safe_probe", nullptr, 0);
    CHECK(!vm.had_error() && is_bool(r) && r.as.boolean && g_cpp_native_was_paused,
          "C++ argument storage was not protected from GC");

    ObjClass *klass = vm.def_class("ManyArgs")
        .method("sum_many", native_sum_many, -1)
        .end();
    Value instance = vm.make_instance(klass);
    Value args[20];
    for (int i = 0; i < 20; i++)
        args[i] = val_int(i + 1);

    TEST("native method receives self at args[-1] and all 20 arguments");
    g_native_method_calls = 0;
    r = vm.invoke(instance, "sum_many", args, 20);
    CHECK(!vm.had_error() && is_int(r) && r.as.integer == 210 && g_native_method_calls == 1,
          "receiver convention or arguments beyond 16 were lost");

    TEST("invalid C++ native arguments report an error, not a crash");
    r = vm.invoke(instance, "sum_many", nullptr, 1);
    CHECK(vm.had_error() && is_nil(r) && g_native_method_calls == 1,
          "invalid argument window reached the native");

    TEST("invalid C++ receiver reports an error, not a cast");
    r = vm.invoke(val_int(1), "sum_many", nullptr, 0);
    CHECK(vm.had_error() && is_nil(r), "non-instance receiver was accepted");

    TEST("out-of-range C++ global index reports an error");
    r = vm.call_global(vm.num_globals() + 1, nullptr, 0);
    CHECK(vm.had_error() && is_nil(r), "out-of-range global index was accepted");
}

/* =========================================================
** TEST 2: Script defines function, C++ calls it
** ========================================================= */
static void test_call_script_from_cpp()
{
    printf("\n[Test 2] C++ calls script-defined function\n");

    VM vm;
    vm.open_lib_globals(&zen_lib_base);

    run_source(vm, R"(
def square(x):
    return x * x

def greet(name):
    return "Hi " + name

def fib(n):
    if n < 2:
        return n
    return fib(n - 1) + fib(n - 2)

def first_plus_rest(first, *rest):
    return first + len(rest)
)");

    TEST("call_global('square', 7) == 49");
    Value args[1] = { val_int(7) };
    Value result = vm.call_global("square", args, 1);
    CHECK(result.type == VAL_INT && result.as.integer == 49, "expected 49");

    TEST("call_global('square', 12) == 144");
    args[0] = val_int(12);
    result = vm.call_global("square", args, 1);
    CHECK(result.type == VAL_INT && result.as.integer == 144, "expected 144");

    TEST("call_global('greet', 'Zen')");
    ObjString *name = vm.make_string("Zen");
    args[0] = val_obj((Obj *)name);
    result = vm.call_global("greet", args, 1);
    CHECK(is_string(result) && strcmp(as_string(result)->chars, "Hi Zen") == 0,
          "expected 'Hi Zen'");

    TEST("call_global('fib', 10) == 55");
    args[0] = val_int(10);
    result = vm.call_global("fib", args, 1);
    CHECK(result.type == VAL_INT && result.as.integer == 55, "expected 55");

    TEST("call_global packs *args like a script call");
    Value varargs[4] = { val_int(10), val_int(1), val_int(2), val_int(3) };
    result = vm.call_global("first_plus_rest", varargs, 4);
    CHECK(!vm.had_error() && result.type == VAL_INT && result.as.integer == 13,
          "expected first + 3 packed args");

    TEST("call_global validates script arity before entering the VM");
    result = vm.call_global("square", nullptr, 0);
    CHECK(vm.had_error() && is_nil(result), "wrong arity was accepted");
}

/* =========================================================
** TEST 3: Bidirectional — native calls back into script
** ========================================================= */
static int native_apply_twice(VM *vm, Value *args, int nargs)
{
    (void)nargs;
    /* args[0] = callable, args[1] = value
    ** Returns callable(callable(value)) */
    Value fn = args[0];
    Value val = args[1];

    Value call_args[1] = { val };
    Value r1 = vm->call_fn(fn, call_args, 1);
    call_args[0] = r1;
    Value r2 = vm->call_fn(fn, call_args, 1);
    args[0] = r2;
    return 1;
}

/* A host that swallows a script error inside a native, as a signal emit does with a failing listener: it calls
** back, the callee fails, the host clears the error and returns normally (bug 171). */
static std::string g_swallowed;
static void swallow_err(const char *s, int len, void *) { g_swallowed.append(s, (size_t)len); }
static int native_swallow_call(VM *vm, Value *args, int)
{
    vm->call_fn(args[0], nullptr, 0);
    vm->clear_error();
    args[0] = val_int(1);
    return 1;
}
static int native_swallow_new(VM *vm, Value *args, int)
{
    if (is_class(args[0]))
    {
        Value a[1] = {val_int(7)};
        vm->make_instance(as_class(args[0]), a, 1);
    }
    vm->clear_error();
    args[0] = val_int(2);
    return 1;
}

static void test_host_swallows_callback_error()
{
    printf("\n[Test 3b] A native swallows the error of the script it called back\n");

    VM vm;
    ZenCallbacks cb = zen_default_callbacks();
    cb.print_err = swallow_err;
    vm.set_callbacks(cb);
    vm.open_lib_globals(&zen_lib_base);
    vm.def_native("swallow_call", native_swallow_call, 1);
    vm.def_native("swallow_new", native_swallow_new, 1);

    TEST("after a swallowed call_fn error the caller's calls return right");
    run_source(vm, R"(
def bad():
    return 1 // 0
def five():
    return 5
n = [0]
def tick():
    n[0] += 1
    return n[0]
def run():
    keep = [1, 2, 3]
    a = swallow_call(bad)
    b = five()
    c = [tick(), swallow_call(bad), tick()]
    return [keep, a, b, c, n[0]]
out = str(run())
)");
    Value out = vm.get_global("out");
    CHECK(!vm.had_error() && is_string(out) && strcmp(as_string(out)->chars, "[[1, 2, 3], 1, 5, [1, 1, 2], 2]") == 0,
          is_string(out) ? as_string(out)->chars : "the script stopped");

    TEST("after a swallowed __init__ error the caller goes on");
    run_source(vm, R"(
class Boom:
    def __init__(self, x):
        self.x = x // 0
def mk():
    r = swallow_new(Boom)
    return [r, five(), five() + five()]
made = str(mk())
)");
    Value made = vm.get_global("made");
    CHECK(!vm.had_error() && is_string(made) && strcmp(as_string(made)->chars, "[2, 5, 10]") == 0,
          is_string(made) ? as_string(made)->chars : "the script stopped");

    TEST("a closure made by the failed callee keeps its value");
    run_source(vm, R"(
held = []
def leak():
    v = 41
    held.append(lambda: v + 1)
    return 1 // 0
def use():
    swallow_call(leak)
    junk = [100, 200, 300, 400]
    return held[0]()
got = use()
)");
    Value got = vm.get_global("got");
    CHECK(!vm.had_error() && got.type == VAL_INT && got.as.integer == 42, "expected 42");
}

/* An error is only silent when it reaches an except (bug 172). */
static int native_check_call(VM *vm, Value *args, int)
{
    vm->call_fn(args[0], nullptr, 0);
    if (vm->had_error())
        return -1;
    args[0] = val_int(1);
    return 1;
}
static int native_swallow_str(VM *vm, Value *args, int)
{
    vm->invoke_operator(args[0], VM::SLOT_STR, nullptr, 0);
    vm->clear_error();
    args[0] = val_int(3);
    return 1;
}
static int count_of(const std::string &text, const char *what)
{
    int n = 0;
    for (size_t at = text.find(what); at != std::string::npos; at = text.find(what, at + 1))
        n++;
    return n;
}

static void test_host_clear_error_writes()
{
    printf("\n[Test 3b2] A held error the host clears is written as uncaught\n");

    VM vm;
    ZenCallbacks cb = zen_default_callbacks();
    cb.print_err = swallow_err;
    vm.set_callbacks(cb);
    vm.open_lib_globals(&zen_lib_base);
    vm.def_native("swallow_call", native_swallow_call, 1);
    vm.def_native("check_call", native_check_call, 1);
    vm.def_native("swallow_str", native_swallow_str, 1);

    TEST("try above the native: written once, no except");
    g_swallowed.clear();
    run_source(vm, R"(
def bad():
    return 1 // 0
hit = 0
after = 0
try:
    swallow_call(bad)
    after = 1
except:
    hit = 1
)");
    Value hit = vm.get_global("hit"), after = vm.get_global("after");
    CHECK(!vm.had_error() && hit.as.integer == 0 && after.as.integer == 1 &&
              count_of(g_swallowed, "[zen runtime error]") == 1 && count_of(g_swallowed, "ZeroDivisionError") == 1,
          g_swallowed.c_str());

    TEST("no try: written once, not twice");
    g_swallowed.clear();
    run_source(vm, R"(
after2 = 0
swallow_call(bad)
after2 = 1
)");
    Value after2 = vm.get_global("after2");
    CHECK(!vm.had_error() && after2.as.integer == 1 && count_of(g_swallowed, "[zen runtime error]") == 1,
          g_swallowed.c_str());

    TEST("native passes the error on: except, no text");
    g_swallowed.clear();
    run_source(vm, R"(
caught = ""
try:
    check_call(bad)
    caught = "no"
except ZeroDivisionError:
    caught = "yes"
)");
    Value caught = vm.get_global("caught");
    CHECK(!vm.had_error() && is_string(caught) && strcmp(as_string(caught)->chars, "yes") == 0 && g_swallowed.empty(),
          g_swallowed.empty() ? "the except did not run" : g_swallowed.c_str());

    TEST("sorted key, StopIteration, getattr: quiet");
    g_swallowed.clear();
    run_source(vm, R"(
seen = []
def key(x):
    return 1 // 0
try:
    sorted([3, 1, 2], key=key)
except ZeroDivisionError:
    seen.append("key")
class Count:
    def __init__(self, n):
        self.i = 0
        self.n = n
    def __iter__(self):
        return self
    def __next__(self):
        if self.i >= self.n:
            raise StopIteration
        self.i += 1
        return self.i
total = 0
for v in Count(4):
    total += v
seen.append(total)
seen.append(hasattr(Count(1), "nope"))
seen.append(getattr(Count(1), "nope", "dflt"))
quiet = str(seen)
)");
    Value quiet = vm.get_global("quiet");
    CHECK(!vm.had_error() && is_string(quiet) && strcmp(as_string(quiet)->chars, "['key', 10, False, 'dflt']") == 0 &&
              g_swallowed.empty(),
          is_string(quiet) ? (g_swallowed.empty() ? as_string(quiet)->chars : g_swallowed.c_str()) : "the script stopped");

    TEST("swallowed __str__ error (invoke_operator)");
    g_swallowed.clear();
    run_source(vm, R"(
class Loud:
    def __str__(self):
        return 1 // 0
m = [0]
def step():
    m[0] += 1
    return m[0]
def go():
    keep = [7, 8]
    c = [step(), swallow_str(Loud()), step()]
    return [keep, c, m[0]]
ops = str(go())
)");
    Value ops = vm.get_global("ops");
    CHECK(!vm.had_error() && is_string(ops) && strcmp(as_string(ops)->chars, "[[7, 8], [1, 3, 2], 2]") == 0 &&
              count_of(g_swallowed, "[zen runtime error]") == 1,
          is_string(ops) ? as_string(ops)->chars : "the script stopped");
}

/* The host's entry points clear the callee's registers: the GC scans all of them, and a register a call before left
** (or memory never written) may point at an object that is gone (bug 174). The registers above the stack are filled
** with a marker; a call whose locals stay unwritten must not find it there. */
static int marked_left(VM &vm, Value fn, int nargs, std::function<void()> call)
{
    const Value marker = val_int(0x5EED);
    ObjFiber *fiber = vm.current_fiber();
    Value *base = fiber->stack_top;
    int regs = 0;
    if (is_bound_method(fn) && is_closure(as_bound_method(fn)->method))
        regs = as_closure(as_bound_method(fn)->method)->func->num_regs;
    for (int i = 0; i < regs + 4; i++)
        base[i] = marker;
    call();
    int left = 0;
    for (int i = 1 + nargs; i < regs; i++)
        if (base[i].type == VAL_INT && base[i].as.integer == 0x5EED)
            left++;
    return regs > 1 + nargs ? left : -1;
}

static void test_host_call_clears_registers()
{
    printf("\n[Test 3b3] A host call clears the callee's registers\n");

    VM vm;
    vm.open_lib_globals(&zen_lib_base);
    run_source(vm, R"(
class Quiet:
    def __init__(self, a):
        if a > 100:
            x = [a]
            y = [x, a]
            z = [y, x]
        self.a = a
    def calm(self, a):
        if a > 100:
            x = [a]
            y = [x, a]
            z = [y, x]
        return a
q = Quiet(1)
)");
    Value q = vm.get_global("q");
    ObjClass *klass = as_class(vm.get_global("Quiet"));
    Value calm = val_nil(), init = val_nil();
    vm.instance_attr(q, intern_string(&vm.get_gc(), "calm", 4), &calm);
    vm.instance_attr(q, intern_string(&vm.get_gc(), "__init__", 8), &init);
    Value one[1] = {val_int(1)};

    TEST("invoke by slot");
    const int sel = vm.intern_selector("calm", 4);
    int left = marked_left(vm, calm, 1, [&] { vm.invoke(q, sel, one, 1); });
    CHECK(left == 0, left < 0 ? "no locals to look at" : "registers left from before");

    TEST("invoke by name");
    left = marked_left(vm, calm, 1, [&] { vm.invoke(q, "calm", one, 1); });
    CHECK(left == 0, left < 0 ? "no locals to look at" : "registers left from before");

    TEST("make_instance with __init__");
    Value made = val_nil();
    left = marked_left(vm, init, 1, [&] { made = vm.make_instance(klass, one, 1); });
    CHECK(left == 0, left < 0 ? "no locals to look at" : "registers left from before");

    TEST("make_instance(klass, args) runs __init__");
    Value fa = val_nil();
    const int r = vm.instance_attr(made, intern_string(&vm.get_gc(), "a", 1), &fa);
    CHECK(!vm.had_error() && r == 1 && fa.type == VAL_INT && fa.as.integer == 1, "__init__ did not run (bug 175)");
}

/* A native method that reports an error with runtime_error() and returns normally (void, or a count) has failed:
** the script must stop there, or go to its except, not run on with the error set (bug 173). */
struct Gadget
{
    int n = 0;
};
static void gadget_fails(VM *vm, Gadget *) { vm->runtime_error("ValueError: gadget_fails"); }
static int gadget_level(VM *vm, Gadget *) { vm->runtime_error("ValueError: gadget_level"); return 3; }
static int raw_method_fails(VM *vm, Value *args, int)
{
    vm->runtime_error("ValueError: raw_method_fails");
    args[0] = val_int(9);
    return 1;
}

static void test_native_raises_and_returns()
{
    printf("\n[Test 3c] A native method raises and still returns a count\n");

    VM vm;
    ZenCallbacks cb = zen_default_callbacks();
    cb.print_err = swallow_err;
    vm.set_callbacks(cb);
    vm.open_lib_globals(&zen_lib_base);
    zen::bind::def_class<Gadget>(vm, "Gadget")
        .ctor<>()
        .dtor()
        .method<&gadget_fails>("fails")
        .getter<&gadget_level>("level")
        .end();
    vm.def_class("RawThing").method("fails", raw_method_fails, 0).end();

    TEST("zen_bind method: the except runs, the rest of the try does not");
    run_source(vm, R"(
log = []
g = Gadget()
try:
    log.append("before")
    log.append(g.fails())
    log.append("after")
except ValueError as e:
    log.append("caught " + str(e))
a = str(log)
)");
    Value a = vm.get_global("a");
    CHECK(!vm.had_error() && is_string(a) && strcmp(as_string(a)->chars, "['before', 'caught gadget_fails']") == 0,
          is_string(a) ? as_string(a)->chars : "the script stopped");

    TEST("ClassBuilder method and property getter go to the except too");
    run_source(vm, R"(
seen = []
r = RawThing()
try:
    seen.append(r.fails())
except ValueError as e:
    seen.append(str(e))
try:
    seen.append(Gadget().level)
except ValueError as e:
    seen.append(str(e))
class Sub(Gadget):
    def fails(self):
        return super().fails()
try:
    seen.append(Sub().fails())
except ValueError as e:
    seen.append("super " + str(e))
b = str(seen)
)");
    Value b = vm.get_global("b");
    CHECK(!vm.had_error() && is_string(b) &&
              strcmp(as_string(b)->chars, "['raw_method_fails', 'gadget_level', 'super gadget_fails']") == 0,
          is_string(b) ? as_string(b)->chars : "the script stopped");

    TEST("uncaught: the script stops at the failing method");
    vm.set_global("after_fail", val_nil());
    run_source(vm, "g = Gadget()\ng.fails()\nafter_fail = 1\n");
    CHECK(vm.had_error() && is_nil(vm.get_global("after_fail")), "the line after the failing call ran");
    vm.clear_error();
}

static void test_bidirectional_callback()
{
    printf("\n[Test 3] Bidirectional: native calls back into script\n");

    VM vm;
    vm.open_lib_globals(&zen_lib_base);
    vm.def_native("apply_twice", native_apply_twice, 2);

    TEST("apply_twice(double, 3) == 12");
    run_source(vm, R"(
def double(x):
    return x * 2

result = apply_twice(double, 3)
)");
    Value r = vm.get_global("result");
    CHECK(r.type == VAL_INT && r.as.integer == 12, "expected 12");

    TEST("apply_twice(inc, 10) == 12");
    run_source(vm, R"(
def inc(x):
    return x + 1

result = apply_twice(inc, 10)
)");
    r = vm.get_global("result");
    CHECK(r.type == VAL_INT && r.as.integer == 12, "expected 12");

    TEST("C++ -> native -> Zen callback has no synthetic caller frame");
    Value callback_args[2] = { vm.get_global("double"), val_int(5) };
    r = vm.call_global("apply_twice", callback_args, 2);
    CHECK(!vm.had_error() && r.type == VAL_INT && r.as.integer == 20,
          "direct native callback did not return 20");
}

/* =========================================================
** TEST 4: Shared globals between C++ and script
** ========================================================= */
static void test_shared_globals()
{
    printf("\n[Test 4] Shared globals between C++ and script\n");

    VM vm;
    vm.open_lib_globals(&zen_lib_base);

    /* C++ sets globals */
    vm.def_global("width", val_int(800));
    vm.def_global("height", val_int(600));
    ObjString *title = vm.make_string("My Game");
    vm.def_global("title", val_obj((Obj *)title));

    TEST("Script reads C++ globals (area)");
    run_source(vm, "area = width * height");
    Value area = vm.get_global("area");
    CHECK(area.type == VAL_INT && area.as.integer == 480000, "expected 480000");

    TEST("Script reads C++ string global");
    run_source(vm, "result = title");
    Value t = vm.get_global("result");
    CHECK(is_string(t) && strcmp(as_string(t)->chars, "My Game") == 0,
          "expected 'My Game'");

    TEST("Script modifies C++ global");
    run_source(vm, "width = 1920");
    Value w = vm.get_global("width");
    CHECK(w.type == VAL_INT && w.as.integer == 1920, "expected 1920");
}

/* =========================================================
** TEST 5: C++ invokes script method on instance
** ========================================================= */
static void test_invoke_method()
{
    printf("\n[Test 5] C++ invokes script method on instance\n");

    VM vm;
    vm.open_lib_globals(&zen_lib_base);

    run_source(vm, R"(
class Counter:
    def __init__(self, start=0):
        self.value = start

    def increment(self):
        self.value = self.value + 1
        return self.value

    def add(self, n):
        self.value = self.value + n
        return self.value

c = Counter(10)
)");

    TEST("invoke(c, 'increment') == 11");
    Value c = vm.get_global("c");
    Value result = vm.invoke(c, "increment", nullptr, 0);
    CHECK(result.type == VAL_INT && result.as.integer == 11, "expected 11");

    TEST("invoke(c, 'add', 5) == 16");
    Value add_args[1] = { val_int(5) };
    result = vm.invoke(c, "add", add_args, 1);
    CHECK(result.type == VAL_INT && result.as.integer == 16, "expected 16");

    TEST("invoke(c, 'increment') == 17 (state persists)");
    result = vm.invoke(c, "increment", nullptr, 0);
    CHECK(result.type == VAL_INT && result.as.integer == 17, "expected 17");
}

/* =========================================================
** TEST 6: Multiple run_source calls share state
** ========================================================= */
static void test_incremental_execution()
{
    printf("\n[Test 6] Incremental execution (multiple run_source)\n");

    VM vm;
    vm.open_lib_globals(&zen_lib_base);

    TEST("Sequential scripts share globals");
    run_source(vm, "x = 100");
    run_source(vm, "y = x * 2");
    run_source(vm, "z = x + y");
    Value z = vm.get_global("z");
    CHECK(z.type == VAL_INT && z.as.integer == 300, "expected 300");

    TEST("Class defined in one run, used in another");
    run_source(vm, R"(
class Vec2:
    def __init__(self, x, y):
        self.x = x
        self.y = y
    def length_sq(self):
        return self.x * self.x + self.y * self.y
)");
    run_source(vm, "v = Vec2(3, 4)");
    run_source(vm, "result = v.length_sq()");
    Value r = vm.get_global("result");
    CHECK(r.type == VAL_INT && r.as.integer == 25, "expected 25");
}

/* =========================================================
** TEST 7: Native struct (C++ pointer in script)
** ========================================================= */
struct Vec3 {
    float x, y, z;
};

static int vec3_new(VM *vm, Value *args, int nargs)
{
    (void)vm; (void)nargs;
    Vec3 *v = (Vec3 *)malloc(sizeof(Vec3));
    v->x = (float)args[0].as.integer;
    v->y = (float)args[1].as.integer;
    v->z = (float)args[2].as.integer;
    args[0] = val_ptr(v);
    return 1;
}

static int vec3_dot(VM *vm, Value *args, int nargs)
{
    (void)vm; (void)nargs;
    Vec3 *a = (Vec3 *)as_ptr(args[0]);
    Vec3 *b = (Vec3 *)as_ptr(args[1]);
    float dot = a->x * b->x + a->y * b->y + a->z * b->z;
    args[0] = val_float((double)dot);
    return 1;
}

static int vec3_free_fn(VM *vm, Value *args, int nargs)
{
    (void)vm; (void)nargs;
    free(as_ptr(args[0]));
    return 0;
}

static void test_native_struct()
{
    printf("\n[Test 7] Native struct (C++ data in script)\n");

    VM vm;
    vm.open_lib_globals(&zen_lib_base);

    vm.def_native("vec3_new", vec3_new, 3);
    vm.def_native("vec3_dot", vec3_dot, 2);
    vm.def_native("vec3_free", vec3_free_fn, 1);

    TEST("vec3 dot product from script");
    run_source(vm, R"(
a = vec3_new(1, 2, 3)
b = vec3_new(4, 5, 6)
result = vec3_dot(a, b)
vec3_free(a)
vec3_free(b)
)");
    Value r = vm.get_global("result");
    /* 1*4 + 2*5 + 3*6 = 4+10+18 = 32 */
    CHECK(r.type == VAL_FLOAT && (int)r.as.number == 32, "expected 32.0");
}

/* =========================================================
** TEST 8: Script class inherits from C++ class
** ========================================================= */

/* Native "Entity" base class:
**   - fields: x, y
**   - methods: move(dx, dy), pos_str()
*/
static int entity_init(VM *vm, Value *args, int nargs)
{
    (void)vm;
    /* ClassBuilder convention: args[-1]=self, args[0..n-1]=arguments */
    ObjInstance *self = as_instance(args[-1]);
    self->fields[0] = (nargs > 0) ? args[0] : val_int(0); /* x */
    self->fields[1] = (nargs > 1) ? args[1] : val_int(0); /* y */
    return 0;
}

static int entity_move(VM *vm, Value *args, int nargs)
{
    (void)vm; (void)nargs;
    /* ClassBuilder convention: args[-1]=self, args[0..n-1]=arguments */
    ObjInstance *self = as_instance(args[-1]);
    self->fields[0] = val_int(self->fields[0].as.integer + args[0].as.integer);
    self->fields[1] = val_int(self->fields[1].as.integer + args[1].as.integer);
    return 0;
}

static int entity_pos_str(VM *vm, Value *args, int nargs)
{
    (void)nargs;
    /* ClassBuilder convention: args[-1]=self */
    ObjInstance *self = as_instance(args[-1]);
    char buf[64];
    snprintf(buf, sizeof(buf), "(%ld, %ld)",
             (long)self->fields[0].as.integer,
             (long)self->fields[1].as.integer);
    ObjString *s = intern_string(&vm->get_gc(), buf, (int)strlen(buf),
                                 hash_string(buf, (int)strlen(buf)));
    args[0] = val_obj((Obj *)s);
    return 1;
}

static void test_script_inherits_cpp_class()
{
    printf("\n[Test 8] Script class inherits from C++ class\n");

    VM vm;
    vm.open_lib_globals(&zen_lib_base);

    /* Define C++ base class "Entity" */
    vm.def_class("Entity")
        .field("x")
        .field("y")
        .method("__init__", entity_init, 3)
        .method("move", entity_move, 3)
        .method("pos_str", entity_pos_str, 1)
        .end();

    /* Script defines a class that inherits Entity */
    TEST("Script child uses C++ parent method");
    run_source(vm, R"(
class Player(Entity):
    def __init__(self, x, y, name):
        super().__init__(x, y)
        self.name = name

    def greet(self):
        return "I am " + self.name + " at " + self.pos_str()

p = Player(10, 20, "Hero")
result = p.greet()
)");
    Value r = vm.get_global("result");
    CHECK(is_string(r) && strcmp(as_string(r)->chars, "I am Hero at (10, 20)") == 0,
          "expected 'I am Hero at (10, 20)'");

    TEST("Script child calls C++ parent move()");
    run_source(vm, R"(
p.move(5, -3)
result = p.pos_str()
)");
    r = vm.get_global("result");
    CHECK(is_string(r) && strcmp(as_string(r)->chars, "(15, 17)") == 0,
          "expected '(15, 17)'");

    TEST("Script overrides C++ parent method");
    run_source(vm, R"(
class Enemy(Entity):
    def __init__(self, x, y, hp):
        super().__init__(x, y)
        self.hp = hp

    def pos_str(self):
        return "Enemy[hp=" + str(self.hp) + "]"

e = Enemy(0, 0, 100)
result = e.pos_str()
)");
    r = vm.get_global("result");
    CHECK(is_string(r) && strcmp(as_string(r)->chars, "Enemy[hp=100]") == 0,
          "expected 'Enemy[hp=100]'");

    TEST("C++ parent move() still works on overridden child");
    run_source(vm, R"(
e.move(1, 2)
e.move(3, 4)
result_x = e.x
result_y = e.y
)");
    Value rx = vm.get_global("result_x");
    Value ry = vm.get_global("result_y");
    CHECK(rx.type == VAL_INT && rx.as.integer == 4 &&
          ry.type == VAL_INT && ry.as.integer == 6,
          "expected x=4, y=6");

    TEST("Multiple inheritance levels (C++ -> Script -> Script)");
    run_source(vm, R"(
class Boss(Enemy):
    def __init__(self, x, y, hp, phase):
        super().__init__(x, y, hp)
        self.phase = phase

    def info(self):
        return "Boss phase=" + str(self.phase) + " hp=" + str(self.hp)

b = Boss(0, 0, 999, 2)
b.move(50, 50)
result = b.info()
result_pos = str(b.x) + "," + str(b.y)
)");
    r = vm.get_global("result");
    CHECK(is_string(r) && strcmp(as_string(r)->chars, "Boss phase=2 hp=999") == 0,
          "expected 'Boss phase=2 hp=999'");
    Value rp = vm.get_global("result_pos");
    CHECK(is_string(rp) && strcmp(as_string(rp)->chars, "50,50") == 0,
          "expected '50,50'");
}

/* =========================================================
** TEST 9: NativeStructBuilder — zero-copy C++ struct binding
** ========================================================= */

struct HostVec2f {
    float x, y;
};

struct Color4 {
    uint8_t r, g, b, a;
};

static void vec2f_ctor(VM *vm, void *buffer, int argc, Value *args)
{
    (void)vm;
    HostVec2f *v = (HostVec2f *)buffer;
    v->x = (argc > 0) ? (float)(args[0].type == VAL_FLOAT ? args[0].as.number : (double)args[0].as.integer) : 0.0f;
    v->y = (argc > 1) ? (float)(args[1].type == VAL_FLOAT ? args[1].as.number : (double)args[1].as.integer) : 0.0f;
}

static void color4_ctor(VM *vm, void *buffer, int argc, Value *args)
{
    (void)vm;
    Color4 *c = (Color4 *)buffer;
    c->r = (argc > 0) ? (uint8_t)args[0].as.integer : 0;
    c->g = (argc > 1) ? (uint8_t)args[1].as.integer : 0;
    c->b = (argc > 2) ? (uint8_t)args[2].as.integer : 0;
    c->a = (argc > 3) ? (uint8_t)args[3].as.integer : 255;
}

static void test_native_struct_builder()
{
    printf("\n[Test 9] NativeStructBuilder (zero-copy C++ struct binding)\n");

    VM vm;
    vm.open_lib_globals(&zen_lib_base);

    /* Register HostVec2f — maps directly to C++ struct with float x, y */
    vm.register_native_struct("Vec2", sizeof(HostVec2f), vec2f_ctor)
        .f32("x", offsetof(HostVec2f, x))
        .f32("y", offsetof(HostVec2f, y))
        .end();

    /* Register Color4 — maps to C++ struct with uint8 r,g,b,a */
    vm.register_native_struct("Color", sizeof(Color4), color4_ctor)
        .byte("r", offsetof(Color4, r))
        .byte("g", offsetof(Color4, g))
        .byte("b", offsetof(Color4, b))
        .byte("a", offsetof(Color4, a))
        .end();

    TEST("Script creates native struct, reads C++ fields");
    run_source(vm, R"(
v = Vec2(10.5, 20.3)
rx = v.x
ry = v.y
)");
    Value rx = vm.get_global("rx");
    Value ry = vm.get_global("ry");
    CHECK(rx.type == VAL_FLOAT && rx.as.number > 10.4 && rx.as.number < 10.6 &&
          ry.type == VAL_FLOAT && ry.as.number > 20.2 && ry.as.number < 20.4,
          "expected x~10.5, y~20.3");

    TEST("Script modifies native struct fields");
    run_source(vm, R"(
v.x = 100.0
v.y = 200.0
rx = v.x
ry = v.y
)");
    rx = vm.get_global("rx");
    ry = vm.get_global("ry");
    CHECK(rx.type == VAL_FLOAT && (int)rx.as.number == 100 &&
          ry.type == VAL_FLOAT && (int)ry.as.number == 200,
          "expected x=100, y=200");

    TEST("Color struct with byte fields");
    run_source(vm, R"(
c = Color(255, 128, 0, 200)
cr = c.r
cg = c.g
cb = c.b
ca = c.a
)");
    CHECK(vm.get_global("cr").as.integer == 255, "r=255");
    CHECK(vm.get_global("cg").as.integer == 128, "g=128");
    CHECK(vm.get_global("cb").as.integer == 0,   "b=0");
    CHECK(vm.get_global("ca").as.integer == 200, "a=200");

    TEST("Multiple native structs coexist");
    run_source(vm, R"(
p1 = Vec2(1.0, 2.0)
p2 = Vec2(3.0, 4.0)
c = Color(0, 0, 0, 255)
result = p1.x + p2.y + c.a
)");
    Value r = vm.get_global("result");
    /* 1.0 + 4.0 + 255 = 260.0 (float because Vec2 fields are float) */
    CHECK(r.type == VAL_FLOAT && (int)r.as.number == 260,
          "expected 1+4+255=260");

    TEST("Native struct passed as function argument");
    run_source(vm, R"(
def vec2_length_sq(v):
    return v.x * v.x + v.y * v.y

result = vec2_length_sq(Vec2(3.0, 4.0))
)");
    r = vm.get_global("result");
    CHECK(r.type == VAL_FLOAT && (int)r.as.number == 25, "expected 25");

    TEST("C++ creates native struct via make_native_struct");
    {
        /* Find the NativeStructDef by global name */
        Value def_val = vm.get_global("Vec2");
        NativeStructDef *def = as_native_struct_def(def_val);
        Value args[2] = { val_float(7.0), val_float(8.0) };
        Value ns_val = vm.make_native_struct(def, args, 2);
        vm.def_global("cpp_vec", ns_val);
        run_source(vm, R"(
result = cpp_vec.x + cpp_vec.y
)");
        r = vm.get_global("result");
        CHECK(r.type == VAL_FLOAT && (int)r.as.number == 15, "expected 7+8=15");
    }
}

/* =========================================================
** TEST 10: ClassBuilder with native ctor/dtor + native_data
** ========================================================= */
struct SpriteData {
    float x, y;
    int width, height;
    bool visible;
};

static int g_sprites_alive = 0;

static void *sprite_ctor(VM *vm, int argc, Value *args)
{
    (void)vm;
    SpriteData *s = (SpriteData *)malloc(sizeof(SpriteData));
    s->x = (argc > 0) ? (float)args[0].as.number : 0.0f;
    s->y = (argc > 1) ? (float)args[1].as.number : 0.0f;
    s->width = (argc > 2) ? (int)args[2].as.integer : 32;
    s->height = (argc > 3) ? (int)args[3].as.integer : 32;
    s->visible = true;
    g_sprites_alive++;
    return s;
}

static void sprite_dtor(VM *vm, void *data)
{
    (void)vm;
    free(data);
    g_sprites_alive--;
}

static int sprite_move(VM *vm, Value *args, int nargs)
{
    (void)vm; (void)nargs;
    SpriteData *s = zen_instance_data<SpriteData>(args[-1]);
    s->x += (float)args[0].as.number;
    s->y += (float)args[1].as.number;
    return 0;
}

static int sprite_get_x(VM *vm, Value *args, int nargs)
{
    (void)vm; (void)nargs;
    SpriteData *s = zen_instance_data<SpriteData>(args[-1]);
    args[0] = val_float((double)s->x);
    return 1;
}

static int sprite_get_y(VM *vm, Value *args, int nargs)
{
    (void)vm; (void)nargs;
    SpriteData *s = zen_instance_data<SpriteData>(args[-1]);
    args[0] = val_float((double)s->y);
    return 1;
}

static int sprite_set_visible(VM *vm, Value *args, int nargs)
{
    (void)vm; (void)nargs;
    SpriteData *s = zen_instance_data<SpriteData>(args[-1]);
    s->visible = is_truthy(args[0]);
    return 0;
}

static int sprite_is_visible(VM *vm, Value *args, int nargs)
{
    (void)vm; (void)nargs;
    SpriteData *s = zen_instance_data<SpriteData>(args[-1]);
    args[0] = val_bool(s->visible);
    return 1;
}

static int sprite_info(VM *vm, Value *args, int nargs)
{
    (void)nargs;
    SpriteData *s = zen_instance_data<SpriteData>(args[-1]);
    char buf[128];
    snprintf(buf, sizeof(buf), "Sprite(%.0f,%.0f,%dx%d,%s)",
             s->x, s->y, s->width, s->height,
             s->visible ? "visible" : "hidden");
    ObjString *str = intern_string(&vm->get_gc(), buf, (int)strlen(buf),
                                   hash_string(buf, (int)strlen(buf)));
    args[0] = val_obj((Obj *)str);
    return 1;
}

static void test_class_builder_native_data()
{
    printf("\n[Test 10] ClassBuilder with native ctor/dtor + native_data\n");

    g_sprites_alive = 0;

    {
        VM vm;
        vm.open_lib_globals(&zen_lib_base);

        vm.def_class("Sprite")
            .ctor(sprite_ctor)
            .dtor(sprite_dtor)
            .method("move", sprite_move, 3)
            .method("get_x", sprite_get_x, 1)
            .method("get_y", sprite_get_y, 1)
            .method("set_visible", sprite_set_visible, 2)
            .method("is_visible", sprite_is_visible, 1)
            .method("info", sprite_info, 1)
            .end();

        TEST("Native ctor allocates data");
        run_source(vm, R"(
s = Sprite(10.0, 20.0, 64, 64)
result = s.info()
)");
        Value r = vm.get_global("result");
        CHECK(is_string(r) && strcmp(as_string(r)->chars, "Sprite(10,20,64x64,visible)") == 0,
              "expected 'Sprite(10,20,64x64,visible)'");

        TEST("Native methods modify C++ data");
        run_source(vm, R"(
s.move(5.0, -3.0)
rx = s.get_x()
ry = s.get_y()
)");
        Value rxv = vm.get_global("rx");
        Value ryv = vm.get_global("ry");
        CHECK(rxv.type == VAL_FLOAT && (int)rxv.as.number == 15 &&
              ryv.type == VAL_FLOAT && (int)ryv.as.number == 17,
              "expected x=15, y=17");

        TEST("Boolean round-trip through native data");
        run_source(vm, R"(
s.set_visible(False)
vis1 = s.is_visible()
s.set_visible(True)
vis2 = s.is_visible()
)");
        Value v1 = vm.get_global("vis1");
        Value v2 = vm.get_global("vis2");
        CHECK(v1.type == VAL_BOOL && !v1.as.boolean &&
              v2.type == VAL_BOOL && v2.as.boolean,
              "expected false then true");

        TEST("Script subclass: super().__init__ runs the native constructor with its own arguments");
        run_source(vm, R"(
class Hero(Sprite):
    def __init__(self, name):
        super().__init__(7.0, 8.0)
        self.name = name

class Plain(Sprite):
    def __init__(self, a, b, c, d, e):
        self.n = a + b + c + d + e

hero = Hero("h")
hero_info = hero.info()
plain = Plain(1.0, 2.0, 3, 4, 5)
plain_info = plain.info()
)");
        Value hi = vm.get_global("hero_info");
        Value pi = vm.get_global("plain_info");
        CHECK(!vm.had_error() && is_string(hi) && strcmp(as_string(hi)->chars, "Sprite(7,8,32x32,visible)") == 0,
              "expected 'Sprite(7,8,32x32,visible)'");
        TEST("Script subclass without super().__init__ keeps the early native constructor");
        CHECK(is_string(pi) && strcmp(as_string(pi)->chars, "Sprite(1,2,3x4,visible)") == 0,
              "expected 'Sprite(1,2,3x4,visible)'");

        TEST("Sprites alive during VM lifetime");
        CHECK(g_sprites_alive == 3, "expected 3 sprites alive");

    } /* VM destructor runs, GC frees all instances → dtor called */

    TEST("Native dtor called on GC cleanup");
    CHECK(g_sprites_alive == 0, "expected 0 sprites after VM destroyed");
}

/* =========================================================
** TEST 11: run() from inside a running script
**
** What an instantiate(prefab) does: a native compiles and runs a script of
** its own while the caller's script is still on the stack. run() used to
** rewind the main fiber unconditionally, which threw away the caller's
** frames and left its registers pointing at reused stack.
** ========================================================= */
static int native_spawn(VM *vm, Value *args, int nargs)
{
    if (nargs < 1 || !is_string(args[0]))
    {
        args[0] = val_bool(false);
        return 1;
    }

    const char *source = safe_string_chars(args[0]);
    Compiler compiler;
    ObjFunc *fn = compiler.compile(&vm->get_gc(), vm, source, "<spawned>");
    if (!fn)
    {
        args[0] = val_bool(false);
        return 1;
    }
    vm->run(fn);
    args[0] = val_bool(true);
    return 1;
}

/* run() a module from inside a native, then call one of its globals. */
static int native_spawn_and_call(VM *vm, Value *args, int nargs)
{
    if (nargs < 1 || !is_string(args[0]))
    {
        args[0] = val_bool(false);
        return 1;
    }
    Compiler compiler;
    ObjFunc *fn = compiler.compile(&vm->get_gc(), vm, safe_string_chars(args[0]), "<spawned>");
    if (!fn)
    {
        args[0] = val_bool(false);
        return 1;
    }
    vm->run(fn);
    args[0] = vm->call_global("answer", nullptr, 0);
    return 1;
}

static void test_run_from_inside_script()
{
    printf("\n[Test 11] run() from inside a running script\n");

    VM vm;
    vm.open_lib_globals(&zen_lib_base);
    vm.def_native("spawn", native_spawn, 1);

    /* The locals must be live across the native call, and the call has to
    ** happen from inside a function so there are frames to lose. */
    const bool ok = run_source(vm,
        "def outer(x, y):\n"
        "    p = x + y\n"
        "    q = p * 2\n"
        "    done = spawn(\"spawned_value = 99\\n\")\n"
        "    return q + p + x + y\n"
        "result = outer(10, 20)\n"
        "spawned_ok = spawn(\"top_level_value = 7\\n\")\n");

    TEST("outer() compiled and ran");
    CHECK(ok && !vm.had_error(), "outer() did not run cleanly");

    TEST("caller's locals survive the nested run");
    Value r = vm.get_global("result");
    CHECK(r.type == VAL_INT && r.as.integer == 120, "expected 120 (60+30+10+20)");

    TEST("the native's return value reaches the caller");
    Value done = vm.get_global("spawned_ok");
    CHECK(done.type == VAL_BOOL && done.as.boolean, "expected spawn() to report true");

    TEST("the spawned script ran");
    Value spawned = vm.get_global("spawned_value");
    CHECK(spawned.type == VAL_INT && spawned.as.integer == 99, "expected spawned_value == 99");

    /* Twice over, and nested one level deeper: the spawned script spawns. */
    TEST("nested spawn, two levels deep");
    const bool deep = run_source(vm,
        "def middle(n):\n"
        "    a = n * 3\n"
        "    spawn(\"def inner(k):\\n    return k + 1\\ninner_value = inner(41)\\n\")\n"
        "    return a + 1\n"
        "deep_result = middle(7)\n");
    Value d = vm.get_global("deep_result");
    Value inner = vm.get_global("inner_value");
    CHECK(deep && !vm.had_error() && d.type == VAL_INT && d.as.integer == 22 &&
          inner.type == VAL_INT && inner.as.integer == 42,
          "expected deep_result == 22 and inner_value == 42");

    /* The outer script call started from C++ with invoke(), not run(): a
    ** host dispatching an event handler. The native then run()s a module
    ** and call_global()s one of its functions. Both used to restart frame
    ** 0 of the main fiber and wipe the handler's registers (its self). */
    TEST("run() and call_global() nested under invoke()");
    vm.def_native("spawn_and_call", native_spawn_and_call, 1);
    const bool defined = run_source(vm,
        "class Handler:\n"
        "    def __init__(self):\n"
        "        self.hits = 0\n"
        "    def on_click(self, sender):\n"
        "        self.hits = self.hits + 1\n"
        "        got = spawn_and_call(\"def answer():\\n    return 42\\n\")\n"
        "        return self.hits * 100 + got\n"
        "handler = Handler()\n");
    Value handler = vm.get_global("handler");
    Value sender = val_nil();
    Value hit = vm.invoke(handler, "on_click", &sender, 1);
    CHECK(defined && !vm.had_error() && hit.type == VAL_INT && hit.as.integer == 142,
          "expected 142: self survived the nested run() and call_global()");
}

/* =========================================================
** TEST 12: VM::resume_fiber() — the embedding API a host uses to drive a
** fiber directly (a coroutine stepped once per frame, say), as opposed to
** the in-script `for`/`await` paths which already checked this.
** ========================================================= */
static void test_resume_fiber_error_handling()
{
    printf("\n[Test 12] resume_fiber() reports fiber errors instead of swallowing them\n");

    VM vm;
    vm.open_lib_globals(&zen_lib_base);

    const bool compiled = run_source(vm,
        "def gen():\n"
        "    yield 1\n"
        "    error(\"boom\")\n"
        "    yield 2\n"
        "g = gen()\n");

    TEST("generator call produced a suspended fiber");
    Value gv = vm.get_global("g");
    CHECK(compiled && !vm.had_error() && is_fiber(gv), "expected g to be a fiber");

    ObjFiber *fiber = as_fiber(gv);
    ObjFiber *caller_before = vm.current_fiber();

    TEST("first resume yields 1 with no error");
    Value r1 = vm.resume_fiber(fiber, val_nil());
    CHECK(!vm.had_error() && r1.type == VAL_INT && r1.as.integer == 1,
          "expected 1 with had_error() == false");

    TEST("resume_fiber() restores the caller as current_fiber() afterwards");
    CHECK(vm.current_fiber() == caller_before,
          "current_fiber() was left pointing at the target fiber");

    TEST("second resume hits error() inside the fiber");
    Value r2 = vm.resume_fiber(fiber, val_nil());
    CHECK(vm.had_error(), "expected had_error() == true, error() did not propagate");

    TEST("a fiber error does not hand back a stale transfer_value");
    CHECK(is_nil(r2), "expected nil, not the previous yield's stale value");

    TEST("current_fiber() is still restored after an erroring resume");
    CHECK(vm.current_fiber() == caller_before,
          "current_fiber() was left pointing at the errored fiber");

    TEST("the VM keeps working for a fresh run after an errored fiber");
    const bool ran_after = run_source(vm, "post_check = 123\n");
    Value pc = vm.get_global("post_check");
    CHECK(ran_after && !vm.had_error() && pc.type == VAL_INT && pc.as.integer == 123,
          "expected the VM to run cleanly after an errored fiber");
}

/* =========================================================
** TEST 13: ClassBuilder::generic_method() — native reified generics
**
** The motivating use case: entity.get_component<Transform>(), where
** Entity/Transform are native C++ classes (ClassBuilder), not script
** classes. Container stores at most one component per native_data slot
** keyed by ObjClass* (a tiny fixed table is enough for the test); the
** generic method reads its single type argument to pick which slot.
** ========================================================= */
static const int kMaxComponentSlots = 4;
struct ContainerData {
    ObjClass *slot_class[kMaxComponentSlots];
    Value slot_value[kMaxComponentSlots];
    int count;
};

static void *container_ctor(VM *vm, int argc, Value *args)
{
    (void)vm; (void)argc; (void)args;
    ContainerData *c = (ContainerData *)malloc(sizeof(ContainerData));
    c->count = 0;
    return c;
}

static void container_dtor(VM *vm, void *data)
{
    (void)vm;
    free(data);
}

/* container.add_component(instance) — files it under instance's own class. */
static int container_add_component(VM *vm, Value *args, int nargs)
{
    (void)vm; (void)nargs;
    ContainerData *c = zen_instance_data<ContainerData>(args[-1]);
    Value comp = args[0];
    if (!is_instance(comp) || c->count >= kMaxComponentSlots)
    {
        return 0;
    }
    ObjClass *klass = as_instance(comp)->klass;
    for (int i = 0; i < c->count; i++)
    {
        if (c->slot_class[i] == klass)
        {
            c->slot_value[i] = comp; /* replace */
            return 0;
        }
    }
    c->slot_class[c->count] = klass;
    c->slot_value[c->count] = comp;
    c->count++;
    return 0;
}

/* container.get_component<T>() — the reified-generics native entry point. */
static int container_get_component(VM *vm, Value receiver, Value *type_args, int ntype_args,
                                    Value *args, int nargs)
{
    (void)vm; (void)args; (void)nargs;
    if (ntype_args != 1 || !is_class(type_args[0]))
        return 0; /* the VM already validates this before calling us — belt and suspenders */
    ObjClass *wanted = as_class(type_args[0]);
    ContainerData *c = zen_instance_data<ContainerData>(receiver);
    for (int i = 0; i < c->count; i++)
    {
        if (c->slot_class[i] == wanted)
        {
            args[0] = c->slot_value[i];
            return 1;
        }
    }
    args[0] = val_nil();
    return 1;
}

/* Regression: a GenericNativeFn signaling failure (nret < 0, same
** convention as plain NativeFn) must surface as a runtime error, not be
** silently swallowed into a nil result. */
static int container_always_fails(VM *vm, Value receiver, Value *type_args, int ntype_args,
                                   Value *args, int nargs)
{
    (void)vm; (void)receiver; (void)type_args; (void)ntype_args; (void)args; (void)nargs;
    return -1;
}

static void test_generic_native_method()
{
    printf("\n[Test 13] ClassBuilder::generic_method() — entity.get_component<T>()\n");

    VM vm;
    vm.open_lib_globals(&zen_lib_base);

    vm.def_class("Container")
        .ctor(container_ctor)
        .dtor(container_dtor)
        .method("add_component", container_add_component, 1)
        .generic_method("get_component", container_get_component, /*generic_arity=*/1, /*arity=*/0)
        .generic_method("always_fails", container_always_fails, /*generic_arity=*/1, /*arity=*/0)
        .end();

    /* Note: `c: Container = Container()` — the explicit class annotation is
    ** what lets the compiler know `c`'s static type at a call site with no
    ** other source of type information (Container is a native class, so
    ** there's no script `def` for the pre-scan to have seen). Without the
    ** annotation, obj.method<T>(...) can never be told apart from chained
    ** comparisons written without spaces — see generic_call_ahead(). */
    TEST("Two different components on the same container round-trip by type");
    run_source(vm, R"(
class Transform:
    def __init__(self, x, y):
        self.x = x
        self.y = y

class Sprite:
    def __init__(self, path):
        self.path = path

c: Container = Container()
# Container keeps its components in plain C++ memory, which the collector
# cannot see: keep them reachable from script globals too, or a collection
# (now possible on any call or loop iteration) frees them under the native.
keep_t = Transform(1, 2)
keep_s = Sprite("hero.png")
c.add_component(keep_t)
c.add_component(keep_s)

t = c.get_component<Transform>()
s = c.get_component<Sprite>()
)");
    Value tv = vm.get_global("t");
    Value sv = vm.get_global("s");
    CHECK(!vm.had_error() && is_instance(tv) && is_instance(sv) && tv.as.obj != sv.as.obj,
          "expected two distinct component instances, no error");

    /* Note: a class-type annotation (`c: Container`) is tracked per
    ** Compiler instance, not persisted anywhere — each run_source() call
    ** here uses a fresh Compiler, so `c`'s annotation from the previous
    ** run_source() call above is gone. Re-annotating in the same script as
    ** the call is the documented way to use this across a fresh
    ** compilation (matches how any other compile-time-only fact in this
    ** compiler works: signatures, class field tables, etc. are also
    ** per-compilation, not persisted across separate compile() calls). */
    TEST("get_component<T>() with no matching component returns nil");
    run_source(vm, R"(
class Nothing:
    pass
c: Container = c
missing = c.get_component<Nothing>()
)");
    Value mv = vm.get_global("missing");
    CHECK(!vm.had_error() && is_nil(mv), "expected nil for a component that was never added");

    TEST("get_component<T>() called with wrong generic arity is a compile error");
    bool bad_arity_compiled = run_source(vm, "bad = c.get_component<Transform, Sprite>()\n");
    CHECK(!bad_arity_compiled || vm.had_error(), "expected a compile/runtime error, not silent success");

    TEST("add_component (plain native method) is unaffected by generics support");
    run_source(vm, R"(
c2: Container = Container()
keep_t2 = Transform(9, 9)
c2.add_component(keep_t2)
t2 = c2.get_component<Transform>()
)");
    Value t2v = vm.get_global("t2");
    CHECK(!vm.had_error() && is_instance(t2v), "expected plain native method + generic method to coexist");

    /* An engine script reaches its components through a field the host set
    ** (`self.node`), which no annotation types. The glued `<T>(` form on a
    ** receiver with no static class is still a generic call when a native
    ** class registered that name as a generic method. */
    TEST("get_component<T>() on a receiver with no static class (host-set field)");
    run_source(vm, R"(
class Holder:
    def __init__(self, c):
        self.c = c
h = Holder(c2)
t3 = h.c.get_component<Transform>()
)");
    Value t3v = vm.get_global("t3");
    CHECK(!vm.had_error() && is_instance(t3v), "expected the generic call to resolve without a type annotation");

    TEST("`a.x<b>(c)` stays two comparisons when no native class has a generic `x`");
    run_source(vm, R"(
class Pair:
    def __init__(self):
        self.width = 1
p = Pair()
cmp = p.width<2>(0)
)");
    Value cmpv = vm.get_global("cmp");
    CHECK(!vm.had_error() && is_bool(cmpv), "expected a comparison result, not a generic call");

    /* Regression: a GenericNativeFn returning -1 (the established
    ** error-signal convention) must raise a runtime error, not be silently
    ** swallowed into a nil result — see OP_INVOKE_GENERIC's native branch. */
    TEST("A generic native method returning -1 raises a runtime error, not nil");
    run_source(vm, R"(
c3: Container = Container()
oops = c3.always_fails<Transform>()
)");
    CHECK(vm.had_error(), "expected had_error() == true when the native signals failure");

    /* Regression: receiver_static_class() must not misattribute a closure's
    ** captured UPVALUE to an unrelated GLOBAL of the same name that happens
    ** to carry its own class annotation. Container is a native class, so
    ** this can only be exercised through a native generic method — a
    ** script-only equivalent doesn't reach the code path being tested
    ** (method_signature() already resolves script classes without falling
    ** back to the global-hint table at all). */
    TEST("A closure's captured local isn't misattributed to an unrelated global's type hint");
    run_source(vm, R"(
def outer():
    c: Container = Container()
    keep = Transform(1, 2)  # the container's C++ slots are not GC roots
    c.add_component(keep)
    def inner():
        return c.get_component<Transform>()
    return inner()

class Sprite:
    pass
c: Sprite = None

upvalue_result = outer()
)");
    Value uv = vm.get_global("upvalue_result");
    CHECK(!vm.had_error() && is_instance(uv), "expected the captured Container's component, not misresolution via the unrelated global 'c: Sprite'");
}

/* =========================================================
** TEST 14: Script classes are closed after their declaration
** ========================================================= */
static void test_closed_script_class()
{
    printf("\n[Test 14] Closed script classes\n");

    VM vm;
    vm.open_lib_globals(&zen_lib_base);

    TEST("runtime method replacement is rejected after class declaration");
    bool compiled = run_source(vm, R"(
class Locked:
    def value(self):
        return 1

def replacement(x):
    return 2

Locked.value = replacement
)");
    CHECK(compiled && vm.had_error(), "expected a closed-class runtime error");
}

/* =========================================================
** TEST 15: Native classes get the typed fast paths
** ========================================================= */
static int ent_init(VM *vm, Value *args, int nargs)
{
    (void)vm; (void)nargs;
    ObjInstance *self = as_instance(args[-1]);
    self->fields[0] = val_int(0);
    self->fields[1] = val_int(0);
    return 0;
}

static int ent_move(VM *vm, Value *args, int nargs)
{
    (void)vm; (void)nargs;
    ObjInstance *self = as_instance(args[-1]);
    self->fields[0] = val_int(self->fields[0].as.integer + args[0].as.integer);
    self->fields[1] = val_int(self->fields[1].as.integer + args[1].as.integer);
    return 0;
}

static void test_native_class_inference()
{
    printf("\n[Test 15] Native class inference (IDXC / INVOKE_VT)\n");

    VM vm;
    vm.open_lib_globals(&zen_lib_base);
    vm.def_class("Ent")
        .field("x")
        .field("y")
        .method("__init__", ent_init, 0)
        .method("move", ent_move, 2)
        .end();

    auto geti = [&](const char *name) -> long {
        Value v = vm.get_global(vm.find_global(name));
        return is_int(v) ? (long)v.as.integer : -1;
    };

    TEST("untyped local and module-level native instances");
    run_source(vm, R"(
def f():
    e = Ent()
    e.move(3, 4)
    return e.x + e.y

r1 = f()
g = Ent()
g.move(3, 4)
r1g = g.x + g.y
)");
    CHECK(!vm.had_error() && geti("r1") == 7 && geti("r1g") == 7, "expected 7 and 7");

    TEST("annotated local native instance");
    run_source(vm, R"(
def h():
    e2: Ent = Ent()
    e2.move(1, 2)
    return e2.x * 10 + e2.y

r2 = h()
)");
    CHECK(!vm.had_error() && geti("r2") == 12, "expected 12");

    TEST("script subclass of a native class keeps inherited fields");
    run_source(vm, R"(
class Sub(Ent):
    def extra(self):
        return self.x + 100

s = Sub()
s.move(5, 0)
r3 = s.extra() + s.y
)");
    CHECK(!vm.had_error() && geti("r3") == 105, "expected 105");

    TEST("field write through a typed native receiver");
    run_source(vm, R"(
def w():
    e = Ent()
    e.x = 9
    return e.x

r5 = w()
)");
    CHECK(!vm.had_error() && geti("r5") == 9, "expected 9");

    TEST("global rebound after compile still reads the right field");
    run_source(vm, R"(
class Other:
    def __init__(self):
        self.y = 1
        self.x = 2

def f4():
    e = Ent()
    return e.x

Ent = Other
r4 = f4()
)");
    CHECK(!vm.had_error() && geti("r4") == 2, "expected 2 (by-name fallback)");
}

/* =========================================================
** TEST 16: a native constructor that fails stops the construction
** ========================================================= */
static int g_bad_ctor_calls = 0;
static bool g_bad_ctor_paused = false;

static void *bad_ctor(VM *vm, int, Value *)
{
    g_bad_ctor_calls++;
    g_bad_ctor_paused = vm->get_gc().pause_depth > 0;
    vm->runtime_error("ctor failed");
    return nullptr;
}

static void test_failing_native_ctor()
{
    printf("\n[Test 16] failing native ctor is checked (script and C++)\n");

    {
        VM vm;
        vm.open_lib_globals(&zen_lib_base);
        vm.def_class("Bad").ctor(bad_ctor).end();

        TEST("script Bad(1): error reported, execution stops");
        g_bad_ctor_calls = 0;
        run_source(vm, "x = Bad(1)\nafter = 1\n");
        CHECK(vm.had_error() && g_bad_ctor_calls == 1 && is_nil(vm.get_global("after")) &&
                  is_nil(vm.get_global("x")),
              "VM continued after a failed native ctor");
        TEST("native ctor ran with the GC paused");
        CHECK(g_bad_ctor_paused, "GC was not paused around native_ctor");
    }

    {
        VM vm;
        vm.open_lib_globals(&zen_lib_base);
        vm.def_class("Bad").ctor(bad_ctor).end();
        run_source(vm, "class Sub(Bad):\n    def __init__(self, a):\n"
                       "        self.a = a\n"
                       "s = Sub(1)\nafter = 1\n");
        TEST("script subclass of Bad: error, no instance");
        CHECK(vm.had_error() && is_nil(vm.get_global("after")) && is_nil(vm.get_global("s")),
              "subclass construction continued after a failed native ctor");
    }

    {
        VM vm;
        vm.open_lib_globals(&zen_lib_base);
        ObjClass *bad = vm.def_class("Bad").ctor(bad_ctor).end();
        Value arg = val_int(1);

        TEST("make_instance(klass, args, n) reports the error, returns nil");
        g_bad_ctor_calls = 0;
        Value r = vm.make_instance(bad, &arg, 1);
        CHECK(vm.had_error() && is_nil(r) && g_bad_ctor_calls == 1,
              "make_instance ignored a failed native ctor");
    }

    {
        VM vm;
        vm.open_lib_globals(&zen_lib_base);
        ObjClass *bad = vm.def_class("Bad").ctor(bad_ctor).end();

        TEST("make_instance(klass) reports the error, returns nil");
        Value r = vm.make_instance(bad);
        CHECK(vm.had_error() && is_nil(r), "make_instance(klass) ignored a failed native ctor");
        TEST("GC is resumed after the failure");
        CHECK(vm.get_gc().pause_depth == 0, "gc_pause leaked on the error path");
    }
}

/* =========================================================
** TEST 17: bytecode round trip into a fresh VM
**
** Selector slots are baked into OP_INVOKE* operands and class vtables. The
** loader used to run every registered lib's init_fn (which interns native
** method names such as File.seek) BEFORE reading the file's selector table,
** so the first user method name landed on a slot the lib had already taken
** and the load failed with "selector mismatch at slot 87". Any script that
** called a method on a user class, and every script with an import, hit it.
** ========================================================= */
static void test_compiled_function_stays_alive()
{
    printf("\n[Test] a compiled function survives collections until the VM dies\n");
    VM vm;
    vm.open_lib_globals(&zen_lib_base);
    Compiler c1, c2;
    ObjFunc *a = c1.compile(&vm.get_gc(), &vm, "i = 0\nwhile i < 200000:\n    t = [i, i]\n    i += 1\n", "<a>");
    ObjFunc *b = c2.compile(&vm.get_gc(), &vm, "def answer():\n    return 'forty' + 'one'\n", "<b>");
    TEST("compile two scripts");
    CHECK(a && b, "compile failed");
    if (!a || !b)
        return;

    auto listed = [&vm](const void *p) {
        struct Find { const void *p; bool found; } f = {p, false};
        gc_for_each_obj(&vm.get_gc(), [](Obj *o, void *ud) {
            Find *f = (Find *)ud;
            if (o == f->p)
                f->found = true;
        }, &f);
        return f.found;
    };
    gc_collect(&vm);
    vm.run(a);
    gc_collect(&vm);
    TEST("the one not run yet survives running the other");
    CHECK(listed(a) && listed(b), "a compiled function was swept");
    if (!listed(a) || !listed(b))
        return;
    vm.run(b);
    gc_collect(&vm);
    TEST("and it can be run again after another collection");
    vm.run(b);
    Value out = vm.call_global("answer", nullptr, 0);
    CHECK(!vm.had_error() && is_string(out), "second run failed");

    /* eval compiles internally: those functions must not pile up */
    ObjFunc *e = c1.compile(&vm.get_gc(), &vm,
                            "def spin():\n    for i in range(2000):\n        eval('x = ' + str(i))\n", "<e>");
    vm.run(e);
    vm.call_global("spin", nullptr, 0);
    gc_collect(&vm);
    const size_t before = vm.get_gc().bytes_allocated;
    vm.call_global("spin", nullptr, 0);
    gc_collect(&vm);
    TEST("eval does not keep what it compiles");
    CHECK(!vm.had_error() && vm.get_gc().bytes_allocated < before + 64 * 1024, "eval functions pile up");
}

static void test_release_function()
{
    printf("\n[Test] a host that recompiles releases the old versions\n");
    VM vm;
    vm.open_lib_globals(&zen_lib_base);
    const char *source = "def helper(a):\n    return [a, str(a)]\n"
                         "total = 0\nfor i in range(3):\n    total += helper(i)[0]\n";
    auto cycle = [&vm, source]() -> bool {
        Compiler compiler;
        ObjFunc *fn = compiler.compile(&vm.get_gc(), &vm, source, "<reload>");
        if (!fn)
            return false;
        vm.run(fn);
        vm.release_function(fn);
        return !vm.had_error();
    };
    bool ok = true;
    for (int i = 0; i < 10; i++)
        ok = cycle() && ok;
    gc_collect(&vm);
    const int kept_before = vm.kept_function_count();
    const size_t bytes_before = vm.get_gc().bytes_allocated;
    for (int i = 0; i < 10000; i++)
        ok = cycle() && ok;
    gc_collect(&vm);
    TEST("10000 compile/run/release: the kept list stays flat");
    CHECK(ok && kept_before == 0 && vm.kept_function_count() == 0, "kept functions pile up");
    TEST("and so does the heap");
    CHECK(vm.get_gc().bytes_allocated < bytes_before + 16 * 1024, "old versions pile up");

    TEST("what the released script defined can still be called");
    Value arg = val_int(7);
    Value out = vm.call_global("helper", &arg, 1);
    CHECK(!vm.had_error() && is_array(out), "helper is gone");

    Compiler compiler;
    ObjFunc *fn = compiler.compile(&vm.get_gc(), &vm, "total = 41\n", "<twice>");
    TEST("releasing drops one keep, and one that is not kept does nothing");
    if (!fn)
    {
        FAIL("compile failed");
        return;
    }
    vm.keep_function(fn);
    vm.release_function(fn);
    gc_collect(&vm);
    vm.run(fn);
    const bool alive = !vm.had_error() && vm.kept_function_count() == 1;
    vm.release_function(fn);
    vm.release_function(fn);
    vm.release_function(nullptr);
    CHECK(alive && vm.kept_function_count() == 0, "wrong keep count");
}

static void register_roundtrip_libs(VM &vm)
{
    vm.open_lib_globals(&zen_lib_base);
    vm.register_lib(&zen_lib_math);
    vm.register_lib(&zen_lib_time);
    vm.register_lib(&zen_lib_io);
    vm.register_lib(&zen_lib_json);
}

static void test_bytecode_roundtrip_fresh_vm()
{
    printf("\n[Test 17] bytecode round trip into a fresh VM (imports, builtin + user methods)\n");

    const char *path = "test_embedding_roundtrip.zbc";
    const char *source =
        "import math\n"
        "r = math.sqrt(16.0)\n"
        "xs = [3, 1, 2]\n"
        "xs.sort()\n"
        "t = xs[0]\n"
        "parts = \"a,b\".split(\",\")\n"
        "n = len(parts)\n"
        "class Counter:\n"
        "    def __init__(self):\n"
        "        self.v = 1\n"
        "    def bump(self, d):\n"
        "        self.v += d\n"
        "        return self.v\n"
        "c = Counter()\n"
        "u = c.bump(2)\n";

    char err[256] = {0};
    bool dumped = false;
    {
        VM vm;
        register_roundtrip_libs(vm);
        Compiler compiler;
        ObjFunc *fn = compiler.compile(&vm.get_gc(), &vm, source, "<dump>");
        dumped = fn && dump_bytecode_file(&vm, fn, path, false, err, sizeof(err));
    }
    TEST("compile + dump");
    CHECK(dumped, err[0] ? err : "dump failed");
    if (!dumped)
        return;

    std::vector<uint8_t> bytes;
    if (FILE *f = fopen(path, "rb"))
    {
        uint8_t buf[4096];
        size_t got;
        while ((got = fread(buf, 1, sizeof(buf), f)) > 0)
            bytes.insert(bytes.end(), buf, buf + got);
        fclose(f);
    }
    remove(path);

    VM vm;
    register_roundtrip_libs(vm);
    err[0] = '\0';
    ObjFunc *fn = load_bytecode_buffer(&vm, bytes.data(), bytes.size(), err, sizeof(err));
    TEST("load into a fresh VM");
    CHECK(fn != nullptr, err[0] ? err : "load failed");
    if (!fn)
        return;

    vm.run(fn);
    TEST("loaded script ran without error");
    CHECK(!vm.had_error(), "runtime error after load");

    Value r = vm.get_global("r");
    TEST("math.sqrt(16.0) == 4.0 (import resolved)");
    CHECK(is_float(r) && r.as.number == 4.0, "expected 4.0");

    Value t = vm.get_global("t");
    TEST("xs.sort(); xs[0] == 1 (builtin method)");
    CHECK(is_int(t) && t.as.integer == 1, "expected 1");

    Value n = vm.get_global("n");
    TEST("\"a,b\".split(\",\") has 2 parts");
    CHECK(is_int(n) && n.as.integer == 2, "expected 2");

    Value u = vm.get_global("u");
    TEST("user class method c.bump(2) == 3");
    CHECK(is_int(u) && u.as.integer == 3, "expected 3");
}

/* =========================================================
** TEST 17b: bytecode with more than 256 selectors
**
** An engine that binds a few hundred native methods interns that many
** selectors before any script is compiled, and the dump writes the whole
** table. The loader used to refuse any table above 256 entries, so no
** bytecode produced by such a host could ever be loaded back.
** ========================================================= */
static void intern_host_selectors(VM &vm, int count)
{
    char name[32];
    for (int i = 0; i < count; i++)
    {
        int len = snprintf(name, sizeof(name), "host_method_%d", i);
        vm.intern_selector(name, len);
    }
}

static void test_bytecode_many_selectors()
{
    printf("\n[Test 17b] bytecode round trip with more than 256 selectors\n");

    const char *path = "test_embedding_selectors.zbc";
    const char *source =
        "class Counter:\n"
        "    def __init__(self):\n"
        "        self.v = 1\n"
        "    def bump(self, d):\n"
        "        self.v += d\n"
        "        return self.v\n"
        "c = Counter()\n"
        "u = c.bump(2)\n";
    const int host_selectors = 300;

    char err[256] = {0};
    bool dumped = false;
    {
        VM vm;
        register_roundtrip_libs(vm);
        intern_host_selectors(vm, host_selectors);
        Compiler compiler;
        ObjFunc *fn = compiler.compile(&vm.get_gc(), &vm, source, "<dump>");
        dumped = fn && dump_bytecode_file(&vm, fn, path, false, err, sizeof(err));
    }
    TEST("compile + dump with a large selector table");
    CHECK(dumped, err[0] ? err : "dump failed");
    if (!dumped)
        return;

    std::vector<uint8_t> bytes;
    if (FILE *f = fopen(path, "rb"))
    {
        uint8_t buf[4096];
        size_t got;
        while ((got = fread(buf, 1, sizeof(buf), f)) > 0)
            bytes.insert(bytes.end(), buf, buf + got);
        fclose(f);
    }
    remove(path);

    VM vm;
    register_roundtrip_libs(vm);
    intern_host_selectors(vm, host_selectors);
    TEST("host interned more than 256 selectors");
    CHECK(vm.num_selectors() > 256, "test setup: selector table too small");
    err[0] = '\0';
    ObjFunc *fn = load_bytecode_buffer(&vm, bytes.data(), bytes.size(), err, sizeof(err));
    TEST("load with more than 256 selectors");
    CHECK(fn != nullptr, err[0] ? err : "load failed");
    if (!fn)
        return;

    vm.run(fn);
    Value u = vm.get_global("u");
    TEST("user class method c.bump(2) == 3 after load");
    CHECK(!vm.had_error() && is_int(u) && u.as.integer == 3, "expected 3");
}

/* =========================================================
** TEST 18: subscripts beyond 32 bits are out of range, not wrapped
**
** (int32_t)key.as.integer turned xs[4294967296] into xs[0] and
** xs[-4294967297] into xs[-1]. The language has no try/except, so the
** error cases are asserted here through vm.had_error().
** ========================================================= */
static bool script_errors(const char *source)
{
    VM vm;
    vm.open_lib_globals(&zen_lib_base);
    run_source(vm, source);
    return vm.had_error();
}

static void test_index_beyond_32_bits()
{
    printf("\n[Test 18] indices beyond 32 bits raise instead of wrapping\n");

    struct Case { const char *what; const char *src; bool expect_error; };
    static const Case cases[] = {
        /* Reads */
        {"xs[4294967296] (reads xs[0] if wrapped)",    "xs = [1, 2, 3]\nv = xs[4294967296]\n", true},
        {"xs[-4294967297] (reads xs[-1] if wrapped)",  "xs = [1, 2, 3]\nv = xs[-4294967297]\n", true},
        {"xs[4294967297] (reads xs[1] if wrapped)",    "xs = [1, 2, 3]\nv = xs[4294967297]\n", true},
        {"xs[9223372036854775807]",                    "xs = [1, 2, 3]\nv = xs[9223372036854775807]\n", true},
        {"xs[-9223372036854775807]",                   "xs = [1, 2, 3]\nv = xs[-9223372036854775807]\n", true},
        {"\"abc\"[4294967296]",                        "s = \"abc\"\nv = s[4294967296]\n", true},
        {"\"abc\"[-4294967297]",                       "s = \"abc\"\nv = s[-4294967297]\n", true},
        {"Uint32Array read [4294967296]",              "b = Uint32Array(4)\nv = b[4294967296]\n", true},
        {"Uint32Array read [-4294967297]",             "b = Uint32Array(4)\nv = b[-4294967297]\n", true},
        /* Writes and deletes */
        {"xs[4294967296] = 1",                         "xs = [1, 2, 3]\nxs[4294967296] = 1\n", true},
        {"xs[-4294967297] = 1",                        "xs = [1, 2, 3]\nxs[-4294967297] = 1\n", true},
        {"Uint32Array write [4294967296]",             "b = Uint32Array(4)\nb[4294967296] = 1\n", true},
        {"del xs[4294967296]",                         "xs = [1, 2, 3]\ndel xs[4294967296]\n", true},
        {"del xs[-4294967297]",                        "xs = [1, 2, 3]\ndel xs[-4294967297]\n", true},
        {"xs.pop(4294967296)",                         "xs = [1, 2, 3]\nxs.pop(4294967296)\n", true},
        {"xs.remove(4294967296)",                      "xs = [1, 2, 3]\nxs.remove(4294967296)\n", true},
        {"Uint8Array(4294967296) size",                "b = Uint8Array(4294967296)\n", true},
        /* Valid uses and controls: still fine */
        {"xs[2], xs[-3], s[-1] still work",            "xs = [1, 2, 3]\na = xs[2]\nb = xs[-3]\ns = \"abc\"\nc = s[-1]\n", false},
        {"slice bounds beyond 32 bits clamp",          "xs = [1, 2, 3]\na = xs[:4294967296]\nb = xs[4294967296:]\nc = \"abc\"[:4294967296]\n", false},
        {"slice step zero still errors",               "xs = [1, 2, 3]\na = xs[::0]\n", true},
    };

    for (const Case &c : cases)
    {
        TEST(c.what);
        bool errored = script_errors(c.src);
        CHECK(errored == c.expect_error,
              c.expect_error ? "no error raised (index wrapped?)" : "unexpected error");
    }

    /* insert clamps the index as Python does: far past the end is the end, far before the start is the start. */
    {
        VM vm;
        vm.open_lib_globals(&zen_lib_base);
        run_source(vm, "xs = [1, 2, 3]\nxs.insert(4294967296, 9)\nxs.insert(-4294967297, 7)\nfirst = xs[0]\nlast = xs[-1]\n");
        Value first = vm.get_global("first");
        Value last = vm.get_global("last");
        TEST("xs.insert(+-2**32, v) clamps to the end / the start");
        CHECK(!vm.had_error() && is_int(first) && first.as.integer == 7 && is_int(last) && last.as.integer == 9,
              "insert wrapped the index or raised");
    }

    /* Wrapped value must not leak through: the failed read leaves v unset. */
    {
        VM vm;
        vm.open_lib_globals(&zen_lib_base);
        run_source(vm, "xs = [11, 22, 33]\nv = 0\nv = xs[4294967296]\n");
        Value v = vm.get_global("v");
        TEST("failed xs[2**32] does not yield xs[0]");
        CHECK(vm.had_error() && !(is_int(v) && v.as.integer == 11), "wrapped read returned xs[0]");
    }

    /* char_at / byte_at report out-of-range as nil / 0, never as byte 0. */
    {
        VM vm;
        vm.open_lib_globals(&zen_lib_base);
        run_source(vm, "s = \"abc\"\nc = s.char_at(4294967296)\nb = s.byte_at(4294967296)\n");
        Value c = vm.get_global("c");
        Value b = vm.get_global("b");
        TEST("char_at/byte_at(2**32) are out of range, not index 0");
        CHECK(!vm.had_error() && is_nil(c) && is_int(b) && b.as.integer == 0,
              "wrapped to index 0");
    }
}

/* =========================================================
** MAIN
** ========================================================= */

/* =========================================================
** TEST 16: keyword arguments reach a native through vm->kwargs()
** (compiler packs name=value into a trailing map, flag 0x40 in nargs).
** ========================================================= */
static int native_config(VM *vm, Value *args, int nargs)
{
    /* config(base, scale=2, name="x") -> base * scale, and records the name */
    int64_t base = nargs > 0 && is_int(args[0]) ? args[0].as.integer : 0;
    int64_t scale = 1;
    ObjMap *kw = vm->kwargs();
    if (kw)
    {
        bool found = false;
        Value v = map_get(kw, val_obj((Obj *)vm->make_string("scale")), &found);
        if (found && is_int(v))
            scale = v.as.integer;
        v = map_get(kw, val_obj((Obj *)vm->make_string("name")), &found);
        if (found && is_string(v))
            vm->set_global("seen_name", v);
    }
    args[0] = val_int(base * scale);
    return 1;
}

static void test_native_keyword_arguments()
{
    printf("\n[Test 19] keyword arguments to natives (vm->kwargs)\n");
    VM vm;
    vm.open_lib_globals(&zen_lib_base);
    vm.def_native("config", native_config, -1);
    vm.def_global("seen_name", val_nil());

    TEST("Positional only: kwargs() is null");
    run_source(vm, "r1 = config(21)\n");
    Value r1 = vm.get_global("r1");
    CHECK(is_int(r1) && r1.as.integer == 21, "expected 21");

    TEST("name=value pairs arrive in the map");
    run_source(vm, "r2 = config(21, scale=2, name=\"tex\")\n");
    Value r2 = vm.get_global("r2");
    Value nm = vm.get_global("seen_name");
    CHECK(is_int(r2) && r2.as.integer == 42 && is_string(nm) && strcmp(as_string(nm)->chars, "tex") == 0,
          "expected 42 and seen_name == 'tex'");

    TEST("kwargs() is cleared after the call");
    CHECK(vm.kwargs() == nullptr, "kwargs_ must be null outside a native call");

    TEST("Builtin sorted(key=, reverse=) through the same channel");
    run_source(vm, "r3 = sorted([3, 1, 2], reverse=True)\nr4 = sorted([\"bb\", \"a\", \"ccc\"], key=len)\n");
    Value r3 = vm.get_global("r3"), r4 = vm.get_global("r4");
    CHECK(is_array(r3) && as_array(r3)->data[0].as.integer == 3 &&
          is_array(r4) && strcmp(as_string(as_array(r4)->data[0])->chars, "a") == 0,
          "expected [3,2,1] and ['a','bb','ccc']");
}

/* =========================================================
** TEST 17: ClassBuilder::method flags — a GC_SAFE method runs with the
** collector live, is called straight from the vtable slot (INVOKE_VT on a
** typed receiver), and native_data survives heavy allocation in the script.
** ========================================================= */
static int g_counter_alive = 0;
struct CounterData { int64_t n; };
static void *counter_ctor(VM *, int, Value *) { CounterData *c = (CounterData *)malloc(sizeof(CounterData)); c->n = 0; g_counter_alive++; return c; }
static void counter_dtor(VM *, void *d) { free(d); g_counter_alive--; }
static int counter_tick(VM *, Value *args, int) { CounterData *c = zen_instance_data<CounterData>(args[-1]); c->n++; args[0] = val_int(c->n); return 1; }
static int counter_value(VM *, Value *args, int) { args[0] = val_int(zen_instance_data<CounterData>(args[-1])->n); return 1; }

static void test_method_flags_and_gc()
{
    printf("\n[Test 20] ClassBuilder method flags (GC_SAFE) under allocation pressure\n");
    g_counter_alive = 0;
    {
        VM vm;
        vm.open_lib_globals(&zen_lib_base);
        vm.def_class("Counter")
            .ctor(counter_ctor)
            .dtor(counter_dtor)
            .method("tick", counter_tick, 0, ZEN_NATIVE_GC_SAFE)
            .method("value", counter_value, 0, ZEN_NATIVE_GC_SAFE)
            .end();

        TEST("GC_SAFE methods on a typed receiver, 200k calls with garbage in between");
        run_source(vm, R"(
c: Counter = Counter()
junk = []
i = 0
while i < 200000:
    c.tick()
    junk.append([i, str(i)])
    if len(junk) > 1000:
        junk = []
    i += 1
v = c.value()
)");
        Value v = vm.get_global("v");
        CHECK(is_int(v) && v.as.integer == 200000, "expected value() == 200000");

        TEST("Untyped receiver goes through INVOKE and reaches the same native");
        run_source(vm, "d = Counter()\nd.tick()\nd.tick()\nw = d.value()\n");
        Value w = vm.get_global("w");
        CHECK(is_int(w) && w.as.integer == 2, "expected 2");

        TEST("Two instances alive");
        CHECK(g_counter_alive == 2, "expected 2 counters alive");
    }
    TEST("Destructors ran when the VM died");
    CHECK(g_counter_alive == 0, "expected 0 counters alive");
}

/* =========================================================
** TEST 18: zen_bind.hpp — thunks generated from C++ signatures: every
** argument/result conversion, VM* injection, arity and type errors with
** the argument index, native classes with ctor<A...>/ctor<&factory>/dtor.
** ========================================================= */
static double b_avg(double a, double b) { return (a + b) / 2; }
static int64_t b_twice(int64_t x) { return x * 2; }
static int b_small(int x, unsigned y) { return x + (int)y; }
static float b_half(float x) { return x / 2; }
static bool b_both(bool a, bool b) { return a && b; }
static const char *b_greet(const char *n) { static char buf[64]; snprintf(buf, sizeof buf, "hi %s", n); return buf; }
static Value b_len(VM *vm, Value v) { (void)vm; return val_int(is_string(v) ? (int64_t)as_string(v)->length : -1); }
static void b_noop(int64_t) {}
static int g_bind_alive = 0;
struct BindCounter
{
    int64_t n;
    explicit BindCounter(int64_t start) : n(start) { g_bind_alive++; }
    ~BindCounter() { g_bind_alive--; }
    void tick(int64_t k) { n += k; }
    int64_t value() const { return n; }
    const char *label(VM *, const char *p) { static char b[64]; snprintf(b, sizeof b, "%s%lld", p, (long long)n); return b; }
};
struct BindGauge { double level; };
static BindGauge *gauge_make(VM *vm, double level)
{
    if (level < 0) { vm->runtime_error("Gauge: level must be >= 0"); return nullptr; }
    BindGauge *g = new BindGauge; g->level = level; return g;
}
static double gauge_level(BindGauge &g) { return g.level; }
static int64_t b_sum(BindCounter *a, BindCounter &b) { return a->n + b.n; }
struct BindPlain { int64_t a = 7; int64_t get() const { return a; } };
static int64_t b_many(int64_t a, int64_t b, int64_t c, double d, bool e, const char *f)
{ return a + b + c + (int64_t)d + (e ? 1 : 0) + (int64_t)f[0]; }
static void b_touch(VM *vm) { vm->set_global("touched", val_int(1)); }

static void test_zen_bind()
{
    printf("\n[Test 21] zen_bind.hpp typed bindings\n");
    g_bind_alive = 0;
    {
        VM vm;
        vm.open_lib_globals(&zen_lib_base);
        bind::def_fn<&b_avg>(vm, "avg");
        bind::def_fn<&b_twice>(vm, "twice");
        bind::def_fn<&b_small>(vm, "small");
        bind::def_fn<&b_half>(vm, "half");
        bind::def_fn<&b_both>(vm, "both");
        bind::def_fn<&b_greet>(vm, "greet");
        bind::def_fn<&b_len>(vm, "vlen");
        bind::def_fn<&b_noop>(vm, "noop");
        bind::def_fn<&b_sum>(vm, "csum");
        bind::def_class<BindCounter>(vm, "Counter")
            .ctor<int64_t>()
            .dtor()
            .method<&BindCounter::tick>("tick", ZEN_NATIVE_GC_SAFE)
            .method<&BindCounter::value>("value", ZEN_NATIVE_GC_SAFE)
            .method<&BindCounter::label>("label")
            .end();
        bind::def_class<BindGauge>(vm, "Gauge")
            .ctor<&gauge_make>()
            .dtor()
            .method<&gauge_level>("level")
            .end();

        TEST("Scalar conversions: double, int64, int/unsigned, float, bool, const char*, Value, void");
        run_source(vm, R"(
r_avg = avg(1, 2)
r_twice = twice(21)
r_small = small(3, 4)
r_half = half(5)
r_both = both(True, 0)
r_greet = greet("zen")
r_len = vlen("abcd")
r_len2 = vlen(7)
r_noop = noop(1)
)");
        Value r;
        r = vm.get_global("r_avg");   CHECK(is_float(r) && r.as.number == 1.5, "avg(1,2) == 1.5 (ints accepted as double)");
        r = vm.get_global("r_twice"); CHECK(is_int(r) && r.as.integer == 42, "twice(21) == 42");
        r = vm.get_global("r_small"); CHECK(is_int(r) && r.as.integer == 7, "small(3,4) == 7");
        r = vm.get_global("r_half");  CHECK(is_float(r) && r.as.number == 2.5, "half(5) == 2.5");
        r = vm.get_global("r_both");  CHECK(is_bool(r) && r.as.boolean == false, "both(True, 0) == False (truthiness)");
        r = vm.get_global("r_greet"); CHECK(is_string(r) && strcmp(as_string(r)->chars, "hi zen") == 0, "greet('zen') == 'hi zen'");
        r = vm.get_global("r_len");   CHECK(is_int(r) && r.as.integer == 4, "VM* injected, Value passthrough");
        r = vm.get_global("r_len2");  CHECK(is_int(r) && r.as.integer == -1, "Value accepts anything");
        r = vm.get_global("r_noop");  CHECK(is_nil(r), "void result is nil");

        TEST("Native class: ctor<int64_t>, methods, VM* + const char* method, T*/T& parameters");
        run_source(vm, R"(
c = Counter(5)
c.tick(3)
d: Counter = Counter(10)
d.tick(1)
r_val = c.value()
r_lab = c.label("n=")
r_sum = csum(c, d)
)");
        r = vm.get_global("r_val"); CHECK(is_int(r) && r.as.integer == 8, "value() == 8");
        r = vm.get_global("r_lab"); CHECK(is_string(r) && strcmp(as_string(r)->chars, "n=8") == 0, "label('n=') == 'n=8'");
        r = vm.get_global("r_sum"); CHECK(is_int(r) && r.as.integer == 19, "csum(c, d) == 19");
        CHECK(g_bind_alive == 2, "two counters alive");

        TEST("Factory ctor with VM*, free function taking T& as a method");
        run_source(vm, "g = Gauge(0.75)\nr_lvl = g.level()\n");
        r = vm.get_global("r_lvl"); CHECK(is_float(r) && r.as.number == 0.75, "level() == 0.75");

        TEST("Type error names the function and the argument index");
        run_source(vm, "e1 = 0\ne1 = twice(\"x\")\n");
        CHECK(vm.had_error(), "twice('x') must fail");
        run_source(vm, "e2 = avg(1, None)\n");
        CHECK(vm.had_error(), "avg(1, None) must fail on argument 2");
        run_source(vm, "e3 = csum(c, 3)\n");
        CHECK(vm.had_error(), "csum(c, 3) must fail: argument 2 not a native object");

        TEST("Arity error and factory returning nullptr after runtime_error");
        run_source(vm, "e4 = small(1)\n");
        CHECK(vm.had_error(), "small(1) must fail: expected 2 arguments");
        run_source(vm, "e5 = Gauge(-1)\n");
        CHECK(vm.had_error(), "Gauge(-1) must fail via the factory");

        TEST("Zero-argument ctor, six-argument function, VM-only function");
        bind::def_class<BindPlain>(vm, "Plain").ctor<>().dtor().method<&BindPlain::get>("get").end();
        bind::def_fn<&b_many>(vm, "many");
        bind::def_fn<&b_touch>(vm, "touch");
        vm.def_global("touched", val_int(0));
        run_source(vm, "p = Plain()\nr_p = p.get()\nr_many = many(1, 2, 3, 4.9, True, \"Z\")\ntouch()\n");
        r = vm.get_global("r_p");    CHECK(is_int(r) && r.as.integer == 7, "Plain().get() == 7");
        r = vm.get_global("r_many"); CHECK(is_int(r) && r.as.integer == 101, "many(...) == 101");
        r = vm.get_global("touched");CHECK(is_int(r) && r.as.integer == 1, "VM-only function ran");

        TEST("GC_SAFE typed method under allocation pressure");
        run_source(vm, R"(
k: Counter = Counter(0)
junk = []
i = 0
while i < 100000:
    k.tick(1)
    junk.append([i, str(i)])
    if len(junk) > 1000:
        junk = []
    i += 1
r_k = k.value()
)");
        r = vm.get_global("r_k"); CHECK(is_int(r) && r.as.integer == 100000, "value() == 100000");
    }
    TEST("dtor() ran for every instance when the VM died");
    CHECK(g_bind_alive == 0, "expected 0 counters alive");
}

/* =========================================================
** TEST 22: Vec2 / Vec3 value types
**
** The language has no try/except, so every runtime error is asserted here
** through vm.had_error(). Also: natives taking and returning vectors,
** vectors through vm.call_global, and the BC_VEC2 / BC_VEC3 bytecode tags.
** ========================================================= */
static int native_vec3_scale(VM *vm, Value *args, int nargs)
{
    if (nargs != 2 || !is_vec3(args[0]) || !(is_float(args[1]) || is_int(args[1])))
    {
        vm->runtime_error("vec3_scale(Vec3, number) expected");
        return -1;
    }
    Vec3f v = as_vec3(args[0]);
    float k = (float)to_number(args[1]);
    args[0] = val_vec3(Vec3f{v.x * k, v.y * k, v.z * k});
    return 1;
}

static int native_vec_kind(VM *vm, Value *args, int nargs)
{
    (void)vm; (void)nargs;
    args[0] = val_int(is_vec3(args[0]) ? 3 : is_vec2(args[0]) ? 2 : 0);
    return 1;
}

static void test_vec_values()
{
    printf("\n[Test 22] Vec2 / Vec3 value types\n");

    static_assert(sizeof(Value) == 16, "Value must stay 16 bytes");

    struct Case { const char *what; const char *src; bool expect_error; };
    static const Case cases[] = {
        {"Vec2 + Vec3",              "x = Vec2(1, 2) + Vec3(1, 2, 3)\n", true},
        {"Vec3 - Vec2",              "x = Vec3(1, 2, 3) - Vec2(1, 2)\n", true},
        {"Vec2 * Vec3",              "x = Vec2(1, 2) * Vec3(1, 2, 3)\n", true},
        {"Vec2 < Vec2",              "x = Vec2(1, 2) < Vec2(3, 4)\n", true},
        {"Vec2 <= Vec2",             "x = Vec2(1, 2) <= Vec2(3, 4)\n", true},
        {"Vec2 > Vec2",              "x = Vec2(1, 2) > Vec2(3, 4)\n", true},
        {"Vec2 >= Vec2",             "x = Vec2(1, 2) >= Vec2(3, 4)\n", true},
        {"Vec2 < 3",                 "x = Vec2(1, 2) < 3\n", true},
        {"3 < Vec2",                 "x = 3 < Vec2(1, 2)\n", true},
        {"if a < b (fused jump)",    "a = Vec2(1, 2)\nb = Vec2(3, 4)\nif a < b:\n    x = 1\n", true},
        {"while a <= b (fused jump)","a = Vec2(1, 2)\nb = Vec2(3, 4)\nwhile a <= b:\n    x = 1\n", true},
        {"if v < 3 (immediate jump)","v = Vec3(1, 2, 3)\nif v < 3:\n    x = 1\n", true},
        {"Vec2 + 1",                 "x = Vec2(1, 2) + 1\n", true},
        {"Vec2 - 1",                 "x = Vec2(1, 2) - 1\n", true},
        {"1 + Vec2",                 "x = 1 + Vec2(1, 2)\n", true},
        {"Vec2 / Vec2",              "x = Vec2(1, 2) / Vec2(1, 1)\n", true},
        {"Vec2 / 0",                 "x = Vec2(1, 2) / 0\n", true},
        {"2 / Vec2",                 "x = 2 / Vec2(1, 2)\n", true},
        {"Vec2 // 2",                "x = Vec2(1, 2) // 2\n", true},
        {"Vec2 % 2",                 "x = Vec2(1, 2) % 2\n", true},
        {"Vec2 ** 2",                "x = Vec2(1, 2) ** 2\n", true},
        {"int(Vec2)",                "x = int(Vec2(1, 2))\n", true},
        {"float(Vec3)",              "x = float(Vec3(1, 2, 3))\n", true},
        {"abs(Vec2)",                "x = abs(Vec2(1, 2))\n", true},
        {"round(Vec2)",              "x = round(Vec2(1, 2))\n", true},
        {"Vec2.z",                   "x = Vec2(1, 2).z\n", true},
        {"Vec2.w",                   "x = Vec3(1, 2, 3).w\n", true},
        {"Vec2.foo",                 "x = Vec2(1, 2).foo\n", true},
        {"Vec2.z = 1",               "def f():\n    v = Vec2(1, 2)\n    v.z = 1\nf()\n", true},
        {"Vec2.x = 'a'",             "def f():\n    v = Vec2(1, 2)\n    v.x = 'a'\nf()\n", true},
        {"Vec2(\"a\", 1)",           "x = Vec2(\"a\", 1)\n", true},
        {"Vec2(1)",                  "x = Vec2(1)\n", true},
        {"Vec3(1, 2)",               "x = Vec3(1, 2)\n", true},
        {"Vec3(1, 2, 3, 4)",         "x = Vec3(1, 2, 3, 4)\n", true},
        {"Vec2(None, 1)",            "x = Vec2(None, 1)\n", true},
        {"unknown method",           "x = Vec2(1, 2).nope()\n", true},
        {"dot with wrong kind",      "x = Vec2(1, 2).dot(Vec3(1, 2, 3))\n", true},
        {"dot with a number",        "x = Vec2(1, 2).dot(3)\n", true},
        {"Vec2.cross(Vec3)",         "x = Vec2(1, 2).cross(Vec3(1, 2, 3))\n", true},
        {"lerp with a vector t",     "x = Vec2(1, 2).lerp(Vec2(3, 4), Vec2(1, 1))\n", true},
        {"with_z on Vec2",           "x = Vec2(1, 2).with_z(3)\n", true},
        {"length with an argument",  "x = Vec2(1, 2).length(1)\n", true},
        {"len(Vec2)",                "x = len(Vec2(1, 2))\n", true},
        {"Vec2[0]",                  "x = Vec2(1, 2)[0]\n", true},
        {"for c in Vec2",            "for c in Vec2(1, 2):\n    pass\n", true},
        {"sorted of vectors",        "x = sorted([Vec2(1, 2), Vec2(0, 1)])\n", true},
        {"max of vectors",           "x = max(Vec2(1, 2), Vec2(0, 1))\n", true},
        /* Controls: all of these are fine */
        {"construction, arithmetic, fields, methods",
         "a = Vec3(1, 2, 3)\nb = a + a * 2 - a\nc = a.x + a.y + a.z\nd = a.cross(b).length()\n"
         "e = Vec2() == Vec2(0, 0)\nf = a != Vec3(0, 0, 0)\nif a:\n    g = 1\n", false},
        {"== and != never error",    "x = Vec2(1, 2) == Vec3(1, 2, 0)\ny = Vec2(1, 2) != 5\nz = Vec2(1, 2) == None\n", false},
        {"local field write",        "def f():\n    v = Vec3(1, 2, 3)\n    v.x = 5\n    v.y += 1\n    return v\nx = f()\n", false},
    };
    for (const Case &c : cases)
    {
        TEST(c.what);
        bool errored = script_errors(c.src);
        CHECK(errored == c.expect_error,
              c.expect_error ? "no error raised" : "unexpected error");
    }

    VM vm;
    vm.open_lib_globals(&zen_lib_base);
    vm.def_native("vec3_scale", native_vec3_scale, 2);
    vm.def_native("vec_kind", native_vec_kind, 1);
    Value r;

    TEST("native receives a Vec3 (is_vec3 / as_vec3) and returns val_vec3");
    run_source(vm, "r_scaled = vec3_scale(Vec3(1, 2, 3), 2)\nr_k3 = vec_kind(Vec3())\nr_k2 = vec_kind(Vec2())\nr_k0 = vec_kind(3)\n");
    CHECK(!vm.had_error(), "script errored");
    r = vm.get_global("r_scaled");
    CHECK(is_vec3(r) && r.vx == 2.0f && vec_y(r) == 4.0f && vec_z(r) == 6.0f, "vec3_scale(Vec3(1,2,3), 2) == Vec3(2,4,6)");
    Vec3f sv = as_vec3(r);
    CHECK(sv.x == 2.0f && sv.y == 4.0f && sv.z == 6.0f, "as_vec3 reads the components back");
    r = vm.get_global("r_k3"); CHECK(is_int(r) && r.as.integer == 3, "is_vec3 sees a Vec3");
    r = vm.get_global("r_k2"); CHECK(is_int(r) && r.as.integer == 2, "is_vec2 sees a Vec2");
    r = vm.get_global("r_k0"); CHECK(is_int(r) && r.as.integer == 0, "neither for an int");

    TEST("math.sqrt(Vec2) is an error, math.sqrt(4) is not");
    {
        VM mvm;
        register_roundtrip_libs(mvm);
        run_source(mvm, "import math\nx = math.sqrt(4)\n");
        CHECK(!mvm.had_error(), "math.sqrt(4) must work");
        VM mvm2;
        register_roundtrip_libs(mvm2);
        run_source(mvm2, "import math\nx = math.sqrt(Vec2(1, 2))\n");
        CHECK(mvm2.had_error(), "math.sqrt(Vec2) must fail");
    }

    TEST("a native given a Vec2 where it wants a Vec3 reports an error");
    run_source(vm, "bad = vec3_scale(Vec2(1, 2), 2)\n");
    CHECK(vm.had_error(), "vec3_scale(Vec2, 2) must fail");

    TEST("Vec3 values survive vm.call_global argument passing and return");
    {
        VM vm2;
        vm2.open_lib_globals(&zen_lib_base);
        run_source(vm2, "def length_of(v):\n    return v.length()\n"
                        "def echo(v):\n    return v\n"
                        "def add(a, b):\n    return a + b\n"
                        "def offset(p, d):\n    p.x = p.x + d\n    return p\n");
        Value a3[1] = {val_vec3(2.0f, 3.0f, 6.0f)};
        Value out = vm2.call_global("length_of", a3, 1);
        CHECK(is_float(out) && out.as.number == 7.0, "length_of(Vec3(2,3,6)) == 7.0");
        Value a4[1] = {val_vec3(Vec3f{1.5f, -2.0f, 0.25f})};
        out = vm2.call_global("echo", a4, 1);
        CHECK(is_vec3(out) && out.vx == 1.5f && vec_y(out) == -2.0f && vec_z(out) == 0.25f, "echo returns the same Vec3");
        Value a5[2] = {val_vec2(1.0f, 2.0f), val_vec2(10.0f, 20.0f)};
        out = vm2.call_global("add", a5, 2);
        CHECK(is_vec2(out) && out.vx == 11.0f && vec_y(out) == 22.0f, "add(Vec2, Vec2) == Vec2(11, 22)");
        Value a6[2] = {val_vec3(1.0f, 1.0f, 1.0f), val_int(4)};
        out = vm2.call_global("offset", a6, 2);
        CHECK(is_vec3(out) && out.vx == 5.0f, "field write on a parameter register");
        CHECK(a6[0].vx == 1.0f, "the caller's Value is a copy, untouched");
        CHECK(!vm2.had_error(), "no error after the calls");
    }

    TEST("Value layout: vx in the former padding, payload at offset 8");
    CHECK(offsetof(Value, vx) == 4 && offsetof(Value, as) == 8 && sizeof(Value) == 16, "layout");
    Value z2 = val_vec2(7.0f, 8.0f);
    CHECK(vec_z(z2) == 0.0f, "val_vec2 zeroes the unused z");

    TEST("BC_VEC2 / BC_VEC3 constants round-trip through the bytecode writer and reader");
    {
        const char *path = "test_embedding_vec.zbc";
        char err[256] = {0};
        bool dumped = false;
        {
            VM dvm;
            register_roundtrip_libs(dvm);
            Compiler compiler;
            ObjFunc *fn = compiler.compile(&dvm.get_gc(), &dvm, "x = 1\n", "<dump>");
            if (fn)
            {
                /* Append two vector constants to the main function. */
                int32_t n = fn->const_count;
                Value *grown = (Value *)zen_alloc(&dvm.get_gc(), sizeof(Value) * (size_t)(n + 2));
                for (int32_t k = 0; k < n; k++)
                    grown[k] = fn->constants[k];
                grown[n] = val_vec2(0.1f, -2.5f);
                grown[n + 1] = val_vec3(1.0f, 2.0f, 3.5f);
                fn->constants = grown;
                fn->const_count = n + 2;
                fn->const_capacity = n + 2;
                dumped = dump_bytecode_file(&dvm, fn, path, false, err, sizeof(err));
            }
        }
        CHECK(dumped, err[0] ? err : "dump failed");
        if (dumped)
        {
            std::vector<uint8_t> bytes;
            if (FILE *f = fopen(path, "rb"))
            {
                uint8_t buf[4096];
                size_t got;
                while ((got = fread(buf, 1, sizeof(buf), f)) > 0)
                    bytes.insert(bytes.end(), buf, buf + got);
                fclose(f);
            }
            VM lvm;
            register_roundtrip_libs(lvm);
            err[0] = '\0';
            ObjFunc *fn = load_bytecode_buffer(&lvm, bytes.data(), bytes.size(), err, sizeof(err));
            CHECK(fn != nullptr, err[0] ? err : "load failed");
            if (fn)
            {
                Value c2 = fn->constants[fn->const_count - 2];
                Value c3 = fn->constants[fn->const_count - 1];
                CHECK(is_vec2(c2) && c2.vx == 0.1f && vec_y(c2) == -2.5f, "Vec2 constant round-trips bit for bit");
                CHECK(is_vec3(c3) && c3.vx == 1.0f && vec_y(c3) == 2.0f && vec_z(c3) == 3.5f, "Vec3 constant round-trips bit for bit");
            }
        }
        remove(path);
    }
}

/* =========================================================
** TEST 24: host references (vm.ref / zen::Ref) and bound methods as values
**
** A native stores a callback it was handed. Nothing in the script keeps it
** alive any more, so only the host reference does -- the script then
** generates enough garbage to force several collections, after which C++
** calls it through call_fn.
** ========================================================= */
static int g_cb_handle = -1;
static Ref g_cb_ref;

static int native_on_click(VM *vm, Value *args, int nargs)
{
    (void)nargs;
    g_cb_handle = vm->ref(args[0]);
    return 0;
}

static int native_on_click_ref(VM *vm, Value *args, int nargs)
{
    (void)nargs;
    g_cb_ref = Ref(*vm, args[0]);
    return 0;
}

static const char *kRefGarbageLoop = R"(
junk = None
for i in range(60000):
    junk = [i, str(i), {"k": i}]
collect()
)";

static void test_host_refs_and_bound_methods()
{
    printf("\n[Test 24] host references (vm.ref / zen::Ref) and bound methods\n");

    VM vm;
    vm.open_lib_globals(&zen_lib_base);
    vm.def_native("on_click", native_on_click, 1);
    vm.def_native("on_click_ref", native_on_click_ref, 1);

    const int base_refs = vm.ref_count();

    /* A bound method of a script instance: neither the instance nor the
    ** bound method is reachable from any script variable once the
    ** statement ends. */
    run_source(vm, R"(
class Button:
    def __init__(self, k):
        self.k = k
    def fire(self, x, y=0):
        return x * self.k + y

on_click(Button(3).fire)
)");
    int h = g_cb_handle;

    TEST("vm.ref() returns a handle and bumps ref_count()");
    CHECK(h >= 0 && vm.ref_count() == base_refs + 1, "expected one live reference");

    run_source(vm, kRefGarbageLoop);
    vm.collect();

    TEST("referenced bound method survives collections and is callable from C++");
    Value args[1] = { val_int(14) };
    Value r = vm.call_fn(vm.deref(h), args, 1);
    CHECK(!vm.had_error() && is_int(r) && r.as.integer == 42, "expected fire(14) == 42");

    TEST("bound method call from C++ applies the default argument");
    Value args2[2] = { val_int(2), val_int(100) };
    r = vm.call_fn(vm.deref(h), args2, 2);
    CHECK(!vm.had_error() && is_int(r) && r.as.integer == 106, "expected fire(2, 100) == 106");

    TEST("bound method called with too many arguments reports an error");
    Value args3[3] = { val_int(1), val_int(2), val_int(3) };
    r = vm.call_fn(vm.deref(h), args3, 3);
    CHECK(vm.had_error() && is_nil(r), "expected an arity error");

    TEST("unref() returns ref_count() to its previous value");
    vm.unref(h);
    CHECK(vm.ref_count() == base_refs, "expected the reference to be released");

    TEST("deref() of a released handle is nil");
    CHECK(is_nil(vm.deref(h)) && is_nil(vm.deref(-1)) && is_nil(vm.deref(100000)),
          "expected nil for released / invalid handles");

    /* A plain closure (with an upvalue) held only by zen::Ref. */
    run_source(vm, R"(
def make_adder(k):
    def add(x):
        return x + k
    return add

on_click_ref(make_adder(1000))
)");
    TEST("zen::Ref holds a closure across collections");
    run_source(vm, kRefGarbageLoop);
    Value a1[1] = { val_int(5) };
    r = vm.call_fn(g_cb_ref.get(), a1, 1);
    CHECK(g_cb_ref && !vm.had_error() && is_int(r) && r.as.integer == 1005, "expected add(5) == 1005");

    TEST("moving a Ref keeps the value alive and releases once");
    {
        const int before = vm.ref_count();
        Ref moved(std::move(g_cb_ref));
        Ref again;
        again = std::move(moved);
        run_source(vm, kRefGarbageLoop);
        Value a2[1] = { val_int(1) };
        Value rr = vm.call_fn(again.get(), a2, 1);
        bool ok = !g_cb_ref && !moved && again && vm.ref_count() == before &&
                  is_int(rr) && rr.as.integer == 1001;
        again.reset();
        ok = ok && vm.ref_count() == before - 1 && !again;
        CHECK(ok, "expected one live reference through both moves, released once");
    }

    TEST("double unref does not corrupt the free list");
    {
        const int before = vm.ref_count();
        int h1 = vm.ref(val_int(1));
        int h2 = vm.ref(val_int(2));
        vm.unref(h1);
        vm.unref(h1);               /* second release: ignored */
        int n1 = vm.ref(val_int(10));
        int n2 = vm.ref(val_int(20));
        bool ok = n1 != n2 && n1 != h2 && n2 != h2;
        ok = ok && vm.deref(n1).as.integer == 10 && vm.deref(n2).as.integer == 20 &&
             vm.deref(h2).as.integer == 2 && vm.ref_count() == before + 3;
        vm.unref(n1);
        vm.unref(n2);
        vm.unref(h2);
        ok = ok && vm.ref_count() == before;
        CHECK(ok, "expected distinct handles and a consistent count");
    }

    TEST("bound method of a native-class method is callable from C++");
    run_source(vm, R"(
sig = Signal()
nat_count = sig.count
)");
    Value nb = vm.get_global("nat_count");
    r = vm.call_fn(nb, nullptr, 0);
    CHECK(!vm.had_error() && is_bound_method(nb) && is_int(r) && r.as.integer == 0,
          "expected a bound native method returning 0");

    g_cb_ref.reset();
}

/* =========================================================
** TEST: GC tuning (set_gc_tuning / gc_tuning / paused tuning)
** ========================================================= */
static void test_gc_tuning()
{
    printf("\n--- GC tuning ---\n");
    VM vm;
    vm.open_lib_globals(&zen_lib_base);
    GC &gc = vm.get_gc();
    size_t mn = 0;
    float fac = 0.0f;

    TEST("defaults are 512 KB / 2.0 and the first cycle waits for 512 KB");
    vm.gc_tuning(&mn, &fac);
    CHECK(mn == kGCDefaultMinThreshold && mn == 512u * 1024 && fac == 2.0f &&
          gc.next_gc == mn,
          "unexpected defaults");

    TEST("set_gc_tuning / gc_tuning round trip");
    vm.set_gc_tuning(2 * 1024 * 1024, 3.5f);
    vm.gc_tuning(&mn, &fac);
    CHECK(mn == 2u * 1024 * 1024 && fac == 3.5f, "tuning not stored");

    TEST("values are clamped, not rejected");
    vm.set_gc_tuning(1, 0.25f);
    vm.gc_tuning(&mn, &fac);
    bool ok = mn == 64u * 1024 && fac == 1.0f;
    vm.set_gc_tuning(100 * 1024, -3.0f);
    vm.gc_tuning(&mn, &fac);
    ok = ok && mn == 100u * 1024 && fac == 1.0f;
    vm.gc_tuning(nullptr, nullptr); /* null outputs are allowed */
    CHECK(ok, "expected clamping to 64 KB / 1.0");

    TEST("raising the minimum raises next_gc immediately");
    vm.set_gc_tuning(1024 * 1024, 2.0f);
    vm.collect(); /* next_gc = max(live * 2, 1 MB) = 1 MB for this tiny heap */
    size_t before = gc.next_gc;
    vm.set_gc_tuning(16 * 1024 * 1024, 2.0f);
    bool raised = before < 16u * 1024 * 1024 && gc.next_gc == 16u * 1024 * 1024;
    /* lowering the minimum never moves a pending threshold */
    vm.set_gc_tuning(1024 * 1024, 2.0f);
    CHECK(raised && gc.next_gc == 16u * 1024 * 1024,
          "expected next_gc = 16 MB after raising, unchanged after lowering");

    TEST("a collection reschedules from the new tuning");
    vm.set_gc_tuning(4 * 1024 * 1024, 2.0f);
    vm.collect();
    CHECK(gc.next_gc == 4u * 1024 * 1024, "expected next_gc = 4 MB after a cycle");

    TEST("tuning while paused updates the saved threshold");
    vm.set_gc_tuning(1024 * 1024, 2.0f);
    vm.collect();
    gc_pause(&gc);
    bool sentinel = gc.next_gc == (size_t)-1;
    vm.set_gc_tuning(32 * 1024 * 1024, 2.0f);
    bool still_paused = gc.next_gc == (size_t)-1 && gc.pause_saved_next_gc == 32u * 1024 * 1024;
    gc_resume(&gc);
    CHECK(sentinel && still_paused && gc.next_gc == 32u * 1024 * 1024,
          "expected live threshold untouched while paused, 32 MB after resume");

    TEST("gc_stats()/gc_tune() from script see the host tuning");
    vm.set_gc_tuning(5 * 1024 * 1024, 2.0f);
    ok = run_source(vm, R"(
s0 = gc_stats()
gc_tune(6 * 1024 * 1024, 3.0)
s1 = gc_stats()
)");
    vm.gc_tuning(&mn, &fac);
    Value s0 = vm.get_global("s0");
    ok = ok && !vm.had_error() && is_map(s0) && mn == 6u * 1024 * 1024 && fac == 3.0f;
    CHECK(ok, "expected script gc_tune to reach the VM");
}

/* =========================================================
** Native properties (ClassBuilder::property) and borrowed instances
** ========================================================= */
struct PropThing
{
    double hp = 100;
    double armor = 7;
    double secret = 0;
};
static int g_thing_ctors = 0, g_thing_dtors = 0;

static void *thing_ctor(VM *, int, Value *)
{
    g_thing_ctors++;
    return new PropThing();
}
static void thing_dtor(VM *, void *d)
{
    g_thing_dtors++;
    delete (PropThing *)d;
}
/* property natives follow the method convention: self at args[-1] */
static int thing_get_hp(VM *vm, Value *args, int)
{
    PropThing *t = zen_instance_data<PropThing>(args[-1]);
    if (!t) { vm->runtime_error("hp: receiver is not a Thing"); return -1; }
    args[0] = val_float(t->hp);
    return 1;
}
static int thing_set_hp(VM *vm, Value *args, int)
{
    PropThing *t = zen_instance_data<PropThing>(args[-1]);
    if (!t) { vm->runtime_error("hp: receiver is not a Thing"); return -1; }
    if (!is_numeric_like(args[0])) { vm->runtime_error("hp must be a number"); return -1; }
    t->hp = to_number(args[0]);
    return 0;
}
static int thing_get_armor(VM *, Value *args, int)
{
    args[0] = val_float(zen_instance_data<PropThing>(args[-1])->armor);
    return 1;
}
static int thing_set_secret(VM *, Value *args, int)
{
    zen_instance_data<PropThing>(args[-1])->secret = to_number(args[0]);
    return 0;
}
static int thing_get_name(VM *vm, Value *args, int)
{
    args[0] = val_obj((Obj *)vm->make_string("thing-name", 10)); /* allocates: GC must be paused */
    return 1;
}
static int thing_get_boom(VM *vm, Value *, int)
{
    vm->runtime_error("boom from getter");
    return -1;
}
static int thing_method_armor(VM *, Value *args, int)
{
    args[0] = val_int(1234); /* the METHOD armor(): same name as the property */
    return 1;
}

static ObjClass *build_thing(VM &vm)
{
    return vm.def_class("Thing")
        .ctor(thing_ctor)
        .dtor(thing_dtor)
        .property("hp", thing_get_hp, thing_set_hp)
        .property("armor", thing_get_armor) /* read-only */
        .property("secret", nullptr, thing_set_secret) /* write-only */
        .property("name", thing_get_name)
        .property("boom", thing_get_boom)
        .method("armor", thing_method_armor, 0)
        .end();
}

static void test_native_properties()
{
    printf("\n--- native properties / borrowed instances ---\n");
    ObjClass *thing = nullptr;
    {
        VM vm;
        vm.open_lib_globals(&zen_lib_base);
        thing = build_thing(vm);
        TEST("get / set / augmented set from script reach the native code");
        bool ok = run_source(vm, "t = Thing()\nr0 = t.hp\nt.hp = 40\nt.hp += 2\nt.hp -= 1\nr1 = t.hp\n");
        PropThing *host = zen_instance_data<PropThing>(vm.get_global("t"));
        Value r0 = vm.get_global("r0"), r1 = vm.get_global("r1");
        CHECK(ok && !vm.had_error() && host && host->hp == 41 && is_float(r0) && r0.as.number == 100 && is_float(r1) &&
                  r1.as.number == 41,
              "hp get/set wrong");

        TEST("the property never became a script field of the class");
        bool shadow = false;
        for (int i = 0; i < thing->num_fields; i++)
            shadow |= thing->field_names[i] && (strcmp(thing->field_names[i]->chars, "hp") == 0 ||
                                                strcmp(thing->field_names[i]->chars, "armor") == 0);
        CHECK(!shadow && thing->num_props == 5, "field registered / wrong property count");

        TEST("allocating getter (GC paused for the call) and repeated access across collections");
        ok = run_source(vm, "s = t.name\nn = 0\nfor i in range(2000):\n    if t.name == s:\n        n += 1\n");
        vm.collect();
        vm.collect();
        ok = ok && run_source(vm, "s2 = t.name\nr_hp = t.hp\n");
        Value s2 = vm.get_global("s2");
        CHECK(ok && vm.get_global("n").as.integer == 2000 && is_string(s2) && strcmp(as_string(s2)->chars, "thing-name") == 0 &&
                  vm.get_global("r_hp").as.number == 41,
              "getter result / property table lost across a collection");

        TEST("read-only property: assignment is a runtime error, value unchanged");
        run_source(vm, "t.armor = 99\n");
        CHECK(vm.had_error() && host->armor == 7, "write to a read-only property accepted");
        run_source(vm, "ro_ok = t.armor\n"); /* run() clears the error on entry */
        CHECK(!vm.had_error() && vm.get_global("ro_ok").as.number == 7, "read of a read-only property failed");

        TEST("write-only property: write works, read is a runtime error");
        run_source(vm, "t.secret = 3.5\n");
        bool wrote = !vm.had_error() && host->secret == 3.5;
        run_source(vm, "x = t.secret\n");
        CHECK(wrote && vm.had_error(), "write-only property wrong");

        TEST("an error inside the setter / getter surfaces as a script error");
        run_source(vm, "t.hp = \"high\"\n");
        bool e1 = vm.had_error() && host->hp == 41;
        run_source(vm, "y = t.boom\n");
        CHECK(e1 && vm.had_error(), "native errors lost");

        TEST("a property and a method of the same name: attribute -> property, call -> method");
        run_source(vm, "a1 = t.armor\na2 = t.armor()\n");
        Value a1 = vm.get_global("a1"), a2 = vm.get_global("a2");
        CHECK(!vm.had_error() && is_float(a1) && a1.as.number == 7 && is_int(a2) && a2.as.integer == 1234,
              "property/method precedence wrong");

        TEST("a script field wins over a property (field -> property -> method)");
        ok = run_source(vm, "class Wide(Thing):\n    hp = 5.0\n    def get(self):\n        return self.hp\n\nw = Wide()\nr_w = w.get()\n");
        PropThing *wh = zen_instance_data<PropThing>(vm.get_global("w"));
        CHECK(ok && !vm.had_error() && vm.get_global("r_w").as.number == 5.0 && wh && wh->hp == 100,
              "the class-body field did not shadow the property");

        TEST("inherited by a script subclass (and a sub-subclass), self.hp += ... reaches the native side");
        ok = run_source(vm,
            "class Orc(Thing):\n"
            "    def hit(self, d):\n"
            "        self.hp -= d\n"
            "        return self.hp\n"
            "\n"
            "class Chief(Orc):\n"
            "    def rally(self):\n"
            "        self.hp = self.hp * 2\n"
            "\n"
            "o = Orc()\n"
            "r_o = o.hit(30)\n"
            "c = Chief()\n"
            "c.hit(50)\n"
            "c.rally()\n"
            "o.hp = 1\n");
        PropThing *oh = zen_instance_data<PropThing>(vm.get_global("o"));
        PropThing *ch = zen_instance_data<PropThing>(vm.get_global("c"));
        bool nophantom = true;
        for (const char *nm : {"Orc", "Chief"})
        {
            ObjClass *k = as_class(vm.get_global(nm));
            for (int i = 0; i < k->num_fields; i++)
                nophantom &= strcmp(k->field_names[i]->chars, "hp") != 0;
        }
        CHECK(ok && !vm.had_error() && oh && ch && vm.get_global("r_o").as.number == 70 && oh->hp == 1 && ch->hp == 100 &&
                  nophantom,
              "subclass property access wrong");

        TEST("class_find_property walks the parent chain");
        ObjClass *orc = as_class(vm.get_global("Orc"));
        ObjString *hp_name = intern_string(&vm.get_gc(), "hp", 2, hash_string("hp", 2));
        CHECK(orc->num_props == 0 && class_find_property(orc, hp_name) == class_find_property(thing, hp_name) &&
                  class_find_property(orc, hp_name) != nullptr,
              "inherited lookup failed");
    }
    {
        TEST("registering the same property name twice completes it (getter then setter)");
        VM vm;
        vm.open_lib_globals(&zen_lib_base);
        vm.def_class("Half")
            .ctor(thing_ctor)
            .dtor(thing_dtor)
            .property("hp", thing_get_hp)
            .property("hp", nullptr, thing_set_hp)
            .end();
        bool ok = run_source(vm, "h = Half()\nh.hp = 12\nr = h.hp\n");
        ObjClass *half = as_class(vm.get_global("Half"));
        CHECK(ok && !vm.had_error() && half->num_props == 1 && vm.get_global("r").as.number == 12, "merge failed");
    }
    {
        VM vm;
        vm.open_lib_globals(&zen_lib_base);
        thing = build_thing(vm);
        run_source(vm, "class Orc(Thing):\n    def hit(self, d):\n        self.hp -= d\n        return self.hp\n");
        ObjClass *orc = as_class(vm.get_global("Orc"));

        TEST("make_instance_borrowed: no native ctor, borrowed flag, native_data set");
        PropThing mine;
        mine.hp = 9;
        int c0 = g_thing_ctors, d0 = g_thing_dtors;
        Value b = vm.make_instance_borrowed(orc, &mine);
        CHECK(is_instance(b) && g_thing_ctors == c0 && as_instance(b)->native_data == &mine && as_instance(b)->borrowed &&
                  as_instance(b)->klass == orc,
              "borrowed instance not set up");
        TEST("a borrowed instance works through properties and methods");
        vm.def_global("bb", b);
        run_source(vm, "rb = bb.hit(4)\nbb.hp += 100\n");
        CHECK(!vm.had_error() && vm.get_global("rb").as.number == 5 && mine.hp == 105, "borrowed instance not usable");
        TEST("the dtor is never called for a borrowed instance (GC, twice)");
        vm.set_global("bb", val_nil());
        b = val_nil();
        vm.collect();
        vm.collect();
        CHECK(g_thing_dtors == d0, "dtor ran on host memory");

        TEST("an owned instance (make_instance) runs the ctor and, once collected, the dtor");
        {
            Value o = vm.make_instance(orc);
            CHECK(is_instance(o) && g_thing_ctors == c0 + 1 && !as_instance(o)->borrowed && as_instance(o)->native_data != nullptr,
                  "owned instance wrong");
        }
        vm.collect();
        vm.collect();
        TEST("   ... and its dtor ran exactly once");
        CHECK(g_thing_dtors == d0 + 1, "owned dtor count wrong");

        TEST("destroy_instance on a borrowed (persistent) instance does not call the dtor");
        VM vm2;
        vm2.open_lib_globals(&zen_lib_base);
        vm2.def_class("PThing").ctor(thing_ctor).dtor(thing_dtor).persistent(true).end();
        PropThing mine2;
        int d1 = g_thing_dtors;
        Value pb = vm2.make_instance_borrowed(as_class(vm2.get_global("PThing")), &mine2);
        bool flagged = as_instance(pb)->borrowed;
        vm2.destroy_instance(pb);
        Value po = vm2.make_instance(as_class(vm2.get_global("PThing")));
        vm2.destroy_instance(po);
        CHECK(flagged && g_thing_dtors == d1 + 1, "destroy_instance: borrowed must skip the dtor, owned must run it");

        TEST("what a new persistent instance holds survives the first collection");
        VM vm3;
        vm3.open_lib_globals(&zen_lib_base);
        vm3.def_class("PBag").field("items").persistent(true).end();
        run_source(vm3, R"(
bag = None
def fill():
    bag.items = ["kept " + str(41 + 1)]
def check():
    junk = []
    for i in range(2000):
        junk.append(["junk " + str(i)])
    return bag.items[0] == "kept 42"
)");
        Value bag = vm3.make_instance(as_class(vm3.get_global("PBag")));
        vm3.set_global("bag", bag);
        vm3.call_global("fill", nullptr, 0);
        vm3.collect();
        Value kept = vm3.call_global("check", nullptr, 0);
        CHECK(!vm3.had_error() && is_bool(kept) && kept.as.boolean, "the field's list was freed");
        vm3.set_global("bag", val_nil());
        vm3.destroy_instance(bag);
    }
}

/* =========================================================
** A function's source name lives as long as the function: a runtime error
** after collections still names the script in its trace (the collector did
** not mark ObjFunc::source, and the trace read a freed string).
** ========================================================= */
static void capture_err(const char *str, int len, void *userdata)
{
    static_cast<std::string *>(userdata)->append(str, (size_t)len);
}

static void test_trace_source_survives_gc()
{
    printf("\n--- runtime error trace after collections ---\n");

    VM vm;
    vm.open_lib_globals(&zen_lib_base);
    std::string err;
    ZenCallbacks cb = vm.callbacks();
    cb.print_err = capture_err;
    cb.userdata = &err;
    vm.set_callbacks(cb);

    run_source(vm, R"(
def boom():
    x = None
    return x.missing
)", "traced_module_name.py");
    vm.collect();
    run_source(vm, kRefGarbageLoop);
    vm.collect();

    vm.call_global("boom", nullptr, 0);
    TEST("the trace still names the function's script");
    CHECK(vm.had_error() && err.find("File \"traced_module_name.py\"") != std::string::npos,
          "expected the script name in the trace");
}

/* =========================================================
** Debug hook: zen_static has none (see test_debug_hook for zen_debug)
** ========================================================= */
static void no_hook(VM *, void *) {}

static void test_no_debug_hook()
{
    printf("\n--- Debug hook ---\n");
    VM vm;
    TEST("zen_static refuses a debug hook");
    CHECK(!vm.set_debug_hook(&no_hook, nullptr) && !vm.debugging(), "a hook in the plain dispatch");
}

/* =========================================================
** Private globals: each file's top-level variables its own
** ========================================================= */
static std::vector<std::pair<std::string, long long>> g_put;

static int native_put(VM *vm, Value *args, int nargs)
{
    (void)vm;
    if (nargs >= 2 && is_string(args[0]))
        g_put.push_back({as_string(args[0])->chars, is_int(args[1]) ? args[1].as.integer : -999});
    return 0;
}

static long long got(const char *key)
{
    for (auto it = g_put.rbegin(); it != g_put.rend(); ++it)
        if (it->first == key)
            return it->second;
    return -1;
}

static bool run_file(VM &vm, const char *source, const char *file, bool isolated = true)
{
    Compiler compiler;
    compiler.set_private_globals(isolated);
    ObjFunc *fn = compiler.compile(&vm.get_gc(), &vm, source, file);
    if (!fn) return false;
    vm.run(fn);
    return true;
}

static void test_private_globals()
{
    printf("\n--- Private globals ---\n");
    g_put.clear();
    VM vm;
    vm.def_native("put", native_put, 2);
    vm.def_global("HOST_VALUE", val_int(77));

    const char *a = "def early():\n"            /* reads count before it is assigned below */
                    "    return count\n"
                    "count = 1\n"
                    "count += 10\n"
                    "x, y = 2, 3\n"
                    "if True:\n"
                    "    nested = 4\n"
                    "if True: inline = 5\n"
                    "for i in [6]:\n"
                    "    looped = i\n"
                    "def setup():\n"
                    "    global speed\n"
                    "    speed = 8\n"
                    "setup()\n"
                    "def helper():\n"
                    "    return 99\n"
                    "class Shared:\n"
                    "    count = 500\n"
                    "    def value(self):\n"
                    "        return count\n"
                    "def report():\n"
                    "    put(\"a.early\", early())\n"
                    "    put(\"a.count\", count)\n"
                    "    put(\"a.xy\", x * 10 + y)\n"
                    "    put(\"a.nested\", nested)\n"
                    "    put(\"a.inline\", inline)\n"
                    "    put(\"a.looped\", looped)\n"
                    "    put(\"a.speed\", speed)\n"
                    "    put(\"a.method\", Shared().value())\n"
                    "    put(\"a.host\", HOST_VALUE)\n"
                    "    put(\"a.class_attr\", Shared().count)\n";
    const char *b = "count = 2\n"
                    "x, y = 20, 30\n"
                    "nested = 40\n"
                    "inline = 50\n"
                    "looped = 60\n"
                    "speed = 80\n"
                    "def report_b():\n"
                    "    put(\"b.count\", count)\n"
                    "    put(\"b.xy\", x * 10 + y)\n"
                    "    put(\"b.nested\", nested)\n"
                    "    put(\"b.inline\", inline)\n"
                    "    put(\"b.looped\", looped)\n"
                    "    put(\"b.speed\", speed)\n"
                    "    put(\"b.helper\", helper())\n"
                    "    put(\"b.shared_class\", Shared().value())\n"
                    "    put(\"b.host\", HOST_VALUE)\n";
    const bool compiled = run_file(vm, a, "a.zen") && run_file(vm, b, "b.zen") &&
                          run_file(vm, "report()\nreport_b()\n", "main.zen");

    TEST("both files compile and run");
    CHECK(compiled, "compile or run failed");

    TEST("each file keeps its own count (and +=)");
    CHECK(got("a.count") == 11 && got("b.count") == 2, "count shared");

    TEST("a function above the assignment reads its file's");
    CHECK(got("a.early") == 11, "early() read another count");

    TEST("tuple targets, if bodies, one-line if, a for's body");
    CHECK(got("a.xy") == 23 && got("b.xy") == 230 && got("a.nested") == 4 && got("b.nested") == 40 &&
              got("a.inline") == 5 && got("b.inline") == 50 && got("a.looped") == 6 && got("b.looped") == 60,
          "a binding leaked across files");

    TEST("global in a function is the file's");
    CHECK(got("a.speed") == 8 && got("b.speed") == 80, "speed shared");

    TEST("methods read the file's variable, class attrs stay apart");
    CHECK(got("a.method") == 11 && got("b.shared_class") == 11 && got("a.class_attr") == 500,
          "method or class attribute");

    TEST("def and class stay shared across files");
    CHECK(got("b.helper") == 99, "helper() not shared");

    TEST("names a file does not assign stay the host's");
    CHECK(got("a.host") == 77 && got("b.host") == 77, "host global hidden");

    TEST("the globals carry the file in their name");
    CHECK(vm.find_global("a.zen:count") >= 0 && vm.find_global("b.zen:count") >= 0 &&
              vm.find_global("helper") >= 0 && vm.find_global("a.zen:helper") < 0,
          "names in the global table");

    TEST("compiling the file again keeps its variable");
    g_put.clear();
    CHECK(run_file(vm, "count = 5\ndef report_again():\n    put(\"a2.count\", count)\nreport_again()\n", "a.zen") &&
              got("a2.count") == 5 && vm.get_global(vm.find_global("a.zen:count")).as.integer == 5,
          "reload");

    TEST("off by default: one namespace as before");
    VM plain;
    plain.def_native("put", native_put, 2);
    g_put.clear();
    CHECK(run_file(plain, "count = 1\n", "a.zen", false) &&
              run_file(plain, "count = 2\nput(\"plain\", count)\n", "b.zen", false) &&
              run_file(plain, "put(\"plain.a\", count)\n", "c.zen", false) && got("plain.a") == 2 &&
              plain.find_global("a.zen:count") < 0,
          "isolated without asking");

    TEST("const, annotations and chained targets are the file's");
    VM more;
    more.def_native("put", native_put, 2);
    g_put.clear();
    CHECK(run_file(more, "const LIMIT = 3\nrate: int = 4\nlo = hi = 5\ndef r1():\n    put(\"m1\", LIMIT * 100 + rate * 10 + lo + hi)\n", "m1.zen") &&
              run_file(more, "LIMIT = 9\nrate = 9\nlo = 9\nhi = 9\nr1()\n", "m2.zen") && got("m1") == 350 &&
              more.find_global("m1.zen:rate") >= 0 && more.find_global("m1.zen:hi") >= 0,
          "const, annotation or chain");

    TEST("bytecode keeps the private names");
    {
        VM source;
        source.def_native("put", native_put, 2);
        Compiler compiler;
        compiler.set_private_globals(true);
        ObjFunc *fn = compiler.compile(&source.get_gc(), &source, "count = 41\ncount += 1\nput(\"zbc\", count)\n", "z.zen");
        const char *path = "private_globals_test.zbc";
        char err[256] = "";
        bool ok = fn && dump_bytecode_file(&source, fn, path, false, err, sizeof err);
        std::vector<uint8_t> bytes;
        if (FILE *f = fopen(path, "rb"))
        {
            uint8_t buf[4096];
            size_t n;
            while ((n = fread(buf, 1, sizeof(buf), f)) > 0)
                bytes.insert(bytes.end(), buf, buf + n);
            fclose(f);
        }
        remove(path);
        VM loaded;
        loaded.def_native("put", native_put, 2);
        g_put.clear();
        ObjFunc *back = ok ? load_bytecode_buffer(&loaded, bytes.data(), bytes.size(), err, sizeof err) : nullptr;
        if (back)
            loaded.run(back);
        CHECK(back && got("zbc") == 42 && loaded.find_global("z.zen:count") >= 0 && loaded.find_global("count") < 0,
              err[0] ? err : "bytecode");
    }

    TEST("keyword args and attribute writes bind nothing");
    VM kw;
    kw.def_native("put", native_put, 2);
    g_put.clear();
    CHECK(run_file(kw, "class Box:\n    pass\nbox = Box()\nbox.count = 3\nput(key=\"k\", value=1)\n", "k.zen") &&
              kw.find_global("k.zen:count") < 0 && kw.find_global("k.zen:key") < 0 && kw.find_global("k.zen:box") >= 0,
          "a non-binding name was made private");
}

/* =========================================================
** A host that keeps one VM across runs: `import` caches a .py module as a global, so a changed file was
** not read again until the VM died. forget_script_modules() drops those caches (native libs stay).
** ========================================================= */
static bool write_text(const std::string &path, const char *text)
{
    FILE *f = fopen(path.c_str(), "wb");
    if (!f) return false;
    fputs(text, f);
    fclose(f);
    return true;
}

static int64_t global_int(VM &vm, const char *name)
{
    const Value v = vm.get_global(name);
    return is_int(v) ? v.as.integer : -1;
}

static void test_forget_script_modules()
{
    printf("\n--- Reloading imported .py modules ---\n");
    const std::string dir = test_make_dir("zen_reload");
    if (dir.empty())
    {
        TEST("temporary directory");
        FAIL("could not make a folder");
        return;
    }
    const std::string mod = dir + "/zreload_mod.py";
    const std::string mainp = dir + "/main.py";
    const char *main_src = "import zreload_mod\n"
                           "import math\n"
                           "v = zreload_mod.ANKLE\n"
                           "w = zreload_mod.twice()\n"
                           "m = math.floor(2.5)\n";
    VM vm;
    vm.register_lib(&zen_lib_math);
    write_text(mod, "ANKLE = 3\ndef twice():\n    return ANKLE * 2\n");
    TEST("first run reads the module");
    run_source(vm, main_src, mainp.c_str());
    CHECK(!vm.had_error() && global_int(vm, "v") == 3 && global_int(vm, "w") == 6, "expected 3 and 6");

    write_text(mod, "ANKLE = 5\ndef twice():\n    return ANKLE * 2\n");
    TEST("without forgetting, the cache is kept");
    run_source(vm, main_src, mainp.c_str());
    CHECK(!vm.had_error() && global_int(vm, "v") == 3, "expected the cached 3");

    TEST("forget_script_modules drops only the .py module");
    const int n = vm.forget_script_modules();
    CHECK(n == 1, "expected 1 forgotten (math is native)");

    TEST("the next run reads the changed file");
    run_source(vm, main_src, mainp.c_str());
    CHECK(!vm.had_error() && global_int(vm, "v") == 5 && global_int(vm, "w") == 10 && global_int(vm, "m") == 2,
          "expected 5, 10 and math still working");

    TEST("nothing to forget twice");
    vm.forget_script_modules();
    CHECK(vm.forget_script_modules() == 0, "expected 0");
    remove(mod.c_str());
    test_remove_dir(dir);
}

static std::string g_mem_err;
static void mem_err_cb(const char *str, int len, void *)
{
    g_mem_err.append(str, (size_t)len);
}

static void test_source_with_length()
{
    printf("\n--- Source given with its length ---\n");
    {
        VM vm;
        Compiler compiler;
        const char src[] = "x = 1\n\0x = 2\n";
        TEST("a NUL byte inside the buffer is a compile error");
        ObjFunc *fn = compiler.compile(&vm.get_gc(), &vm, src, sizeof(src) - 1, "nul.py");
        CHECK(fn == nullptr && compiler.had_error(), "expected no function");

        TEST("a buffer with no terminator compiles up to its length");
        const std::string text = "v = 41 + 1\n)))";
        char *exact = (char *)malloc(11);
        memcpy(exact, text.data(), 11);
        fn = compiler.compile(&vm.get_gc(), &vm, exact, 11, "exact.py");
        free(exact);
        if (fn)
        {
            vm.run(fn);
            vm.release_function(fn);
        }
        CHECK(fn && !vm.had_error() && global_int(vm, "v") == 42, "expected 42");
    }
    {
        VM vm;
        const char src[] = "VAL = 1\n\0VAL = 2\n";
        vm.add_module_source("zmem_nul", src, sizeof(src) - 1);
        TEST("a module in memory with a NUL byte does not import");
        run_source(vm, "import zmem_nul\n", "main.py");
        CHECK(vm.had_error(), "expected an ImportError");
    }
}

static void test_add_module_source()
{
    printf("\n--- Modules kept in memory ---\n");
    const std::string dir = test_make_dir("zen_mem");
    if (dir.empty())
    {
        TEST("temporary directory");
        FAIL("could not make a folder");
        return;
    }
    const std::string mainp = dir + "/main.py";

    {
        VM vm;
        vm.add_module_source("zmem_a", "VAL = 7\ndef twice():\n    return VAL * 2\n");
        TEST("import finds the module in memory");
        run_source(vm, "import zmem_a\nv = zmem_a.VAL\nw = zmem_a.twice()\n", mainp.c_str());
        CHECK(!vm.had_error() && global_int(vm, "v") == 7 && global_int(vm, "w") == 14, "expected 7 and 14");
    }
    {
        VM vm;
        vm.add_search_path(dir.c_str());
        vm.add_module_source("zmem_b", "VAL = 1\n");
        TEST("without a file, memory is used");
        run_source(vm, "import zmem_b\nv = zmem_b.VAL\n", mainp.c_str());
        CHECK(!vm.had_error() && global_int(vm, "v") == 1, "expected 1");
    }
    {
        const std::string file = dir + "/zmem_c.py";
        write_text(file, "VAL = 2\n");
        VM vm;
        vm.add_search_path(dir.c_str());
        vm.add_module_source("zmem_c", "VAL = 1\n");
        TEST("a file in a folder wins over memory");
        run_source(vm, "import zmem_c\nv = zmem_c.VAL\n", mainp.c_str());
        CHECK(!vm.had_error() && global_int(vm, "v") == 2, "expected the file's 2");
        remove(file.c_str());
    }
    {
        VM vm;
        vm.set_import_sandbox(true);
        vm.add_module_source("zmem_d", "VAL = 4\n");
        TEST("works with the import sandbox");
        run_source(vm, "import zmem_d\nv = zmem_d.VAL\n", mainp.c_str());
        CHECK(!vm.had_error() && global_int(vm, "v") == 4, "expected 4");
    }
    for (int sandboxed = 0; sandboxed < 2; sandboxed++)
    {
        const std::string file = dir + "/zmem_g.py";
        write_text(file, "VAL = 6\n");
        VM vm;
        vm.open_lib_globals(&zen_lib_base);
        vm.register_lib(&zen_lib_sys);
        vm.set_import_sandbox(sandboxed != 0);
        TEST(sandboxed ? "sys.path opens no folder in an import sandbox" : "sys.path adds a folder");
        run_source(vm, ("import sys\nsys.path.append(r'" + dir + "')\nsys.path.insert(0, r'" + dir + "/.')\nn = len(sys.path)\nv = 0\n"
                        "try:\n    import zmem_g\n    v = zmem_g.VAL\nexcept ImportError:\n    v = -1\n").c_str(), "elsewhere.py");
        CHECK(!vm.had_error() && global_int(vm, "v") == (sandboxed ? -1 : 6) && global_int(vm, "n") == 3, "wrong folders");
        remove(file.c_str());
    }
    {
        VM vm;
        vm.add_module_source("zmem_e", "VAL = 1\n");
        const char *src = "import zmem_e\nv = zmem_e.VAL\n";
        run_source(vm, src, mainp.c_str());
        vm.add_module_source("zmem_e", "VAL = 9\n");
        run_source(vm, src, mainp.c_str());
        TEST("cached until forget_script_modules");
        CHECK(global_int(vm, "v") == 1, "expected the cached 1");
        vm.forget_script_modules();
        run_source(vm, src, mainp.c_str());
        TEST("after forget, the next import runs the text again");
        CHECK(!vm.had_error() && global_int(vm, "v") == 9, "expected 9");
    }
    {
        /* compile errors go to the host's error stream (stderr here), as a file module's do */
        VM vm;
        vm.add_module_source("zmem_f", "x = 1\ny = (\n");
        std::string text;
#if defined(__EMSCRIPTEN__) /* there the error stream is console.error, not a file */
        EM_ASM({
            globalThis.zenConsoleError = console.error;
            globalThis.zenErrors = "";
            console.error = function(s) { globalThis.zenErrors += s; };
        });
        run_source(vm, "import zmem_f\n", mainp.c_str());
        text.resize(4096);
        EM_ASM({
            console.error = globalThis.zenConsoleError;
            const bytes = new TextEncoder().encode(globalThis.zenErrors).subarray(0, $1 - 1);
            for (let i = 0; i < bytes.length; i++)
                HEAPU8[$0 + i] = bytes[i];
        }, &text[0], (int)text.size());
        text.resize(strlen(text.c_str()));
#else
        const std::string errfile = dir + "/err.txt";
        fflush(stderr);
        const int saved = test_dup(2);
        FILE *ef = fopen(errfile.c_str(), "w");
        test_dup2(test_fileno(ef), 2);
        fclose(ef);
        run_source(vm, "import zmem_f\n", mainp.c_str());
        fflush(stderr);
        test_dup2(saved, 2);
        test_close(saved);
        FILE *rf = fopen(errfile.c_str(), "r");
        char buf[512];
        size_t got;
        while (rf && (got = fread(buf, 1, sizeof(buf), rf)) > 0)
            text.append(buf, got);
        if (rf)
            fclose(rf);
        remove(errfile.c_str());
#endif
        TEST("a compile error says zmem_f.py, line 3");
        CHECK(text.find("zmem_f.py\", line 3") != std::string::npos, text.c_str());
    }
    {
        VM vm;
        ZenCallbacks cb = vm.callbacks();
        cb.print_err = mem_err_cb;
        vm.set_callbacks(cb);
        vm.add_module_source("zmem_g", "x = 1\ny = 2\nz = 1 / 0\n");
        g_mem_err.clear();
        run_source(vm, "import zmem_g\n", mainp.c_str());
        TEST("a runtime error says zmem_g.py, line 3");
        CHECK(g_mem_err.find("zmem_g.py\", line 3") != std::string::npos, g_mem_err.c_str());
    }
    {
        const char text[] = "VAL = 5\ndef twice():\n    return VAL * 2\ndef bad():\n    return 1 / 0\n(((";
        const ScriptLib table[] = {
            {"zlib_a", text, sizeof text - 4}, /* the text ends before the "(((" */
            {"zlib_out", nullptr, 0},
            {nullptr, nullptr, 0},
        };
        VM vm;
        vm.set_script_libs(table);
        TEST("import finds a module of the host's ScriptLib table");
        run_source(vm, "import zlib_a\nv = zlib_a.VAL\nw = zlib_a.twice()\n", mainp.c_str());
        CHECK(!vm.had_error() && global_int(vm, "v") == 5 && global_int(vm, "w") == 10, "expected 5 and 10");

        ZenCallbacks cb = vm.callbacks();
        cb.print_err = mem_err_cb;
        vm.set_callbacks(cb);
        g_mem_err.clear();
        run_source(vm, "zlib_a.bad()\n", mainp.c_str());
        TEST("an error in it says <zen>/zlib_a.py, line 5");
        CHECK(g_mem_err.find("<zen>/zlib_a.py\", line 5") != std::string::npos, g_mem_err.c_str());
        vm.clear_error();

        g_mem_err.clear();
        run_source(vm, "import zlib_out\n", mainp.c_str());
        TEST("a module left out of the build says so");
        CHECK(g_mem_err.find("No module named 'zlib_out' (left out of this build)") != std::string::npos, g_mem_err.c_str());
        vm.clear_error();

        const std::string file = dir + "/zlib_a.py";
        write_text(file, "VAL = 6\n");
        VM other;
        other.set_script_libs(table);
        TEST("a file beside the program wins over the table");
        run_source(other, "import zlib_a\nv = zlib_a.VAL\n", mainp.c_str());
        CHECK(!other.had_error() && global_int(other, "v") == 6, "expected the file's 6");
        remove(file.c_str());
    }
    {
        VM vm;
        vm.open_lib_globals(&zen_lib_base);
        vm.set_script_libs(zen_script_libs);
        const ScriptLib *lib = vm.find_script_lib("functools");
        if (lib && lib->source)
        {
            TEST("zen_script_libs: functools with no file on disk");
            run_source(vm, "from functools import reduce\nv = reduce(lambda a, b: a + b, [1, 2, 3])\n", mainp.c_str());
            CHECK(!vm.had_error() && global_int(vm, "v") == 6, "expected 6");
        }
        /* The packed text cut short at every size, and with each byte changed: an ImportError or a compile error, never a
        ** read outside (the sanitizers look at this one), and the same VM goes on. */
        lib = vm.find_script_lib("bisect");
        if (lib && lib->packed)
        {
            ZenCallbacks cb = vm.callbacks();
            cb.print_err = mem_err_cb;
            vm.set_callbacks(cb);
            size_t told = 0;
            for (size_t n = 1; n < lib->packed; n++)
            {
                const std::string cut(lib->source, n); /* a block of its own size */
                const ScriptLib table[] = {{"zcut", cut.data(), lib->length, n}, {nullptr, nullptr, 0}};
                vm.set_script_libs(table);
                g_mem_err.clear();
                run_source(vm, "import zcut\n", mainp.c_str());
                told += g_mem_err.find("ImportError: the text of module 'zcut' is damaged") != std::string::npos;
                vm.clear_error();
            }
            TEST("a packed module that is cut short is an ImportError");
            CHECK(told == lib->packed - 1, std::to_string(told).c_str());
            for (size_t i = 0; i < lib->packed; i++)
            {
                std::string bad(lib->source, lib->packed);
                bad[i] = (char)(bad[i] ^ (1 << i % 8));
                const ScriptLib table[] = {{"zbad", bad.data(), lib->length, lib->packed}, {nullptr, nullptr, 0}};
                VM other;
                other.set_callbacks(cb);
                other.open_lib_globals(&zen_lib_base);
                other.set_script_libs(table);
                run_source(other, "import zbad\n", mainp.c_str());
            }
            vm.set_script_libs(zen_script_libs);
            run_source(vm, "import bisect\nw = bisect.bisect_left([1, 2, 3], 3)\n", mainp.c_str());
            TEST("and the good one still imports");
            CHECK(!vm.had_error() && global_int(vm, "w") == 2, "expected 2");
        }
    }
    test_remove_dir(dir);
}

/* ---- set_strict: the silent mistakes become errors, no name is taken away ---- */
static std::string global_text(VM &vm, const char *name)
{
    const Value v = vm.get_global(name);
    return is_string(v) ? std::string(as_string(v)->chars) : std::string("<not a string>");
}

/* Runs `body` in a try, leaves the exception's text in the global `msg` ("" when nothing was raised). */
static std::string strict_probe(VM &vm, const char *body)
{
    std::string src = "msg = ''\ntry:\n";
    src += body;
    src += "\nexcept Exception as e:\n    msg = str(e)\n";
    run_source(vm, src.c_str(), "<strict>");
    return global_text(vm, "msg");
}

struct TypedHost
{
    int32_t i;
    float f;
    bool b;
    uint32_t u;
    double d;
    uint8_t c;
    void *p;
};

static void typed_host_ctor(VM *vm, void *buffer, int argc, Value *args)
{
    (void)vm;
    (void)argc;
    (void)args;
    TypedHost *t = (TypedHost *)buffer;
    t->i = 0;
    t->f = 0.0f;
    t->b = false;
    t->u = 0;
    t->d = 0.0;
    t->c = 0;
    t->p = nullptr;
}

static void test_native_struct_field_types()
{
    printf("\n--- Native struct fields check the type of what is written ---\n");
    VM vm;
    vm.open_lib_globals(&zen_lib_base);
    vm.register_native_struct("Typed", sizeof(TypedHost), typed_host_ctor)
        .i32("i", offsetof(TypedHost, i))
        .f32("f", offsetof(TypedHost, f))
        .boolean("b", offsetof(TypedHost, b))
        .u32("u", offsetof(TypedHost, u))
        .f64("d", offsetof(TypedHost, d))
        .byte("c", offsetof(TypedHost, c))
        .ptr("p", offsetof(TypedHost, p))
        .end();
    TEST("an integer field takes an int and a bool, and refuses a float, a string and None");
    std::string m = strict_probe(vm, "    t = Typed()\n    t.i = 7\n    t.i = t.i + True\n    assert t.i == 8");
    CHECK(m.empty(), m.c_str());
    m = strict_probe(vm, "    t = Typed()\n    t.i = 2.7");
    CHECK(m.find("cannot take a float") != std::string::npos, m.c_str());
    m = strict_probe(vm, "    t = Typed()\n    t.c = 'abc'");
    CHECK(m.find("cannot take a") != std::string::npos, m.c_str());
    m = strict_probe(vm, "    t = Typed()\n    t.u = None");
    CHECK(m.find("cannot take a") != std::string::npos, m.c_str());
    TEST("a float field takes an int and a float, and refuses a string");
    m = strict_probe(vm, "    t = Typed()\n    t.f = 3\n    t.d = 2.5\n    assert t.f == 3.0 and t.d == 2.5");
    CHECK(m.empty(), m.c_str());
    m = strict_probe(vm, "    t = Typed()\n    t.d = 'x'");
    CHECK(m.find("cannot take a") != std::string::npos, m.c_str());
    TEST("a bool field stores a valid bool and refuses a string");
    m = strict_probe(vm, "    t = Typed()\n    t.b = 5\n    assert t.b == True\n    t.b = 0\n    assert t.b == False");
    CHECK(m.empty(), m.c_str());
    m = strict_probe(vm, "    t = Typed()\n    t.b = 'yes'");
    CHECK(m.find("cannot take a") != std::string::npos, m.c_str());
    TEST("a pointer field takes None and refuses a number");
    m = strict_probe(vm, "    t = Typed()\n    t.p = None");
    CHECK(m.empty(), m.c_str());
    m = strict_probe(vm, "    t = Typed()\n    t.p = 5");
    CHECK(m.find("cannot take a") != std::string::npos, m.c_str());
}

static void test_signal_damaged()
{
    printf("\n--- Signal with a missing or replaced listeners list ---\n");
    VM vm;
    vm.open_lib_globals(&zen_lib_base);
    TEST("a subclass that skips Signal.__init__ raises, no crash");
    std::string m = strict_probe(vm, "    class A(Signal):\n        def __init__(self):\n            pass\n    A().count()");
    CHECK(m.find("listeners") != std::string::npos, m.c_str());
    TEST("s._listeners = 5 then count() raises, no crash");
    m = strict_probe(vm, "    s = Signal()\n    s._listeners = 5\n    s.count()");
    CHECK(m.find("listeners") != std::string::npos, m.c_str());
    TEST("a replaced list on connect and emit raises, no crash");
    m = strict_probe(vm, "    s = Signal()\n    s._listeners = 'abc'\n    s.connect(print)");
    CHECK(m.find("listeners") != std::string::npos, m.c_str());
    m = strict_probe(vm, "    s = Signal()\n    s._listeners = 'abc'\n    s.emit()");
    CHECK(m.find("listeners") != std::string::npos, m.c_str());
    TEST("a listener that disconnects itself during emit");
    run_source(vm, R"(
calls = []
sig2 = Signal()
def once():
    calls.append(1)
    sig2.disconnect(once)
def other():
    calls.append(2)
sig2.connect(once)
sig2.connect(other)
sig2.emit()
sig2.emit()
)");
    Value calls = vm.get_global("calls");
    CHECK(is_array(calls) && arr_count(as_array(calls)) == 3, "expected the three calls 1, 2, 2");
}

static void test_strict_mode()
{
    printf("\n--- set_strict: errors instead of silent mistakes ---\n");
    {
        VM vm;
        vm.open_lib_globals(&zen_lib_base);
        TEST("without set_strict an undefined name is a NameError too");
        const std::string undefined_msg = strict_probe(vm, "    x1 = nao_existe");
        CHECK(undefined_msg.find("name 'nao_existe' is not defined") != std::string::npos, undefined_msg.c_str());
        TEST("without set_strict 1 + 'a' is a TypeError too");
        const std::string sum_msg = strict_probe(vm, "    x1 = 1 + 'a'");
        CHECK(sum_msg.find("unsupported operand type(s) for +: 'int' and 'str'") != std::string::npos, sum_msg.c_str());
    }
    {
        VM vm;
        vm.open_lib_globals(&zen_lib_base);
        vm.set_strict(true);
        TEST("set_strict keeps open() (no name is taken away)");
        run_source(vm, "has_open = callable(open)");
        CHECK(vm.get_global("has_open").type == VAL_BOOL && vm.get_global("has_open").as.boolean, "open must stay");
        TEST("set_strict: an undefined global is a NameError");
        std::string m = strict_probe(vm, "    x1 = nao_existe");
        CHECK(m.find("name 'nao_existe' is not defined") != std::string::npos, m.c_str());
        TEST("set_strict: d[k] of a missing key is a KeyError");
        m = strict_probe(vm, "    d = {'a': 1}\n    x1 = d['b']");
        CHECK(m == "'b'", m.c_str());
        TEST("set_strict: the KeyError of a missing int key has no quotes, and args[0] is the key");
        m = strict_probe(vm, "    d = {'a': 1}\n    x1 = d[5]");
        CHECK(m == "5", m.c_str());
        m = strict_probe(vm, "    d = {'a': 1}\n    try:\n        x1 = d['b']\n    except KeyError as k:\n        assert k.args[0] == 'b' and len(k.args) == 1");
        CHECK(m.empty(), m.c_str());
        TEST("a None from dict.get is not taken for an undefined global (the payload of val_nil)");
        run_source(vm, "tr = {'idle': {0: 0, None: 0, 'rest': 0}, 0: 0}\nst = 'idle'\nfor step in range(40):\n"
                       "    nx = tr[st].get('')\n    if nx is None:\n        continue\n    assert False\n");
        CHECK(!vm.had_error(), "None was read back as an undefined name");
        vm.clear_error();
        TEST("set_strict: d.get(k) still gives nil");
        m = strict_probe(vm, "    d = {'a': 1}\n    x1 = d.get('b')");
        CHECK(m.empty(), m.c_str());
        TEST("set_strict: a, b = [1, 2, 3] is a ValueError");
        m = strict_probe(vm, "    a, b = [1, 2, 3]");
        CHECK(m.find("too many values to unpack") != std::string::npos, m.c_str());
        TEST("set_strict: 1 + 'a' is a TypeError");
        m = strict_probe(vm, "    x1 = 1 + 'a'");
        CHECK(m.find("unsupported operand type(s) for +: 'int' and 'str'") != std::string::npos, m.c_str());
        TEST("set_strict: 'a' + 1 is a TypeError");
        m = strict_probe(vm, "    k = 1\n    x1 = 'a' + k");
        CHECK(m.find("can only concatenate str (not \"int\") to str") != std::string::npos, m.c_str());
        TEST("set_strict: 'a' + 1 with a literal (the ADDI form) is a TypeError");
        m = strict_probe(vm, "    s = 'a'\n    x1 = s + 1");
        CHECK(m.find("can only concatenate str") != std::string::npos, m.c_str());
        TEST("set_strict: a string + a string still works");
        m = strict_probe(vm, "    x1 = 'a' + 'b'\n    s = 'x'\n    s += 'y'\n    f = f'{1}{s}'");
        CHECK(m.empty(), m.c_str());
        TEST("set_strict: the name inside dir() is checked");
        m = strict_probe(vm, "    x1 = dir(math_nao)");
        CHECK(m.find("name 'math_nao' is not defined") != std::string::npos, m.c_str());
    }
    {
        VM vm;
        vm.open_lib_globals(&zen_lib_base);
        vm.set_sandbox(true);
        TEST("set_sandbox(true) still turns on the NameError");
        std::string m = strict_probe(vm, "    x1 = nao_existe");
        CHECK(m.find("name 'nao_existe' is not defined") != std::string::npos, m.c_str());
        TEST("set_sandbox(true) still turns on the KeyError");
        m = strict_probe(vm, "    d = {'a': 1}\n    x1 = d['b']");
        CHECK(m.find("'b'") != std::string::npos, m.c_str());
        TEST("set_sandbox(true) still takes open away");
        CHECK(!run_source(vm, "t = open('x')\n", "<sb>"), "the compiler must refuse open in a sandbox");
    }
}

/* ---- A host that takes the user's locale: numbers keep their '.' ---- */
static void test_host_locale()
{
    printf("\n--- Numbers in a host with a decimal comma ---\n");
    const char *found = nullptr;
    char comma[16];
    for (const char *name : {"pt_PT.UTF-8", "pt_PT.utf8", "de_DE.UTF-8", "fr_FR.UTF-8", "pt-PT", "German"})
        if (!found && setlocale(LC_NUMERIC, name))
        {
            snprintf(comma, sizeof comma, "%.1f", 1.5); /* musl takes any name and keeps the '.' */
            found = strcmp(comma, "1,5") == 0 ? name : nullptr;
        }
    if (!found)
    {
        setlocale(LC_NUMERIC, "C");
        printf("  (no locale with a decimal comma here: not tested)\n");
        return;
    }
    VM vm;
    vm.open_lib_globals(&zen_lib_base);
    vm.register_lib(&zen_lib_json);
    run_source(vm, "import json\n"
                   "x = 3.14\n"
                   "text = str(x) + ' ' + repr(1e300) + ' ' + str(0.1 + 0.2) + f' {x:.1f} {x:g} {2.5e-7}'\n"
                   "text += ' ' + '%.2f' % 2.675 + ' ' + json.dumps([1.5, -0.25])\n"
                   "back = float('2.5') + float(' -1.25e1 ') + json.loads('[0.5]')[0] + round(2.675, 2)\n"
                   "bad = 0\n"
                   "try:\n    float('3,14')\nexcept ValueError:\n    bad = 1\n");
    TEST("literals, str, format, json and round write and read '.'");
    CHECK(!vm.had_error() && global_text(vm, "text") == "3.14 1e+300 0.30000000000000004 3.1 3.14 2.5e-07 2.67 [1.5, -0.25]",
          global_text(vm, "text").c_str());
    TEST("float() reads them back, and '3,14' is not a number");
    const Value back = vm.get_global("back");
    CHECK(back.type == VAL_FLOAT && back.as.number == 2.5 - 12.5 + 0.5 + 2.67 && global_int(vm, "bad") == 1,
          "expected -6.83 and a ValueError");
    setlocale(LC_NUMERIC, "C");
}

/* ---- time.sleep wakes up when the host asks to stop ---- */
static void test_sleep_stop()
{
    printf("\n--- time.sleep and request_stop ---\n");
    using Clock = std::chrono::steady_clock;
#if !defined(__EMSCRIPTEN__) || defined(__EMSCRIPTEN_PTHREADS__) /* std::thread aborts in a wasm build without threads */
    {
        VM vm;
        vm.open_lib_globals(&zen_lib_base);
        vm.register_lib(&zen_lib_time);
        vm.enable_stop_requests();
        std::thread host([&vm]() {
            std::this_thread::sleep_for(std::chrono::milliseconds(150));
            vm.request_stop();
        });
        const Clock::time_point t0 = Clock::now();
        run_source(vm, "import time\nslept = 0\ntime.sleep(5)\nslept = 1\n", "<sleep>");
        const double secs = std::chrono::duration<double>(Clock::now() - t0).count();
        host.join();
        TEST("request_stop ends a time.sleep(5) in well under a second");
        CHECK(secs < 1.5, "the sleep ran on");
        TEST("the script stopped with an error, the line after the sleep did not run");
        CHECK(vm.had_error() && global_int(vm, "slept") == 0, "expected the stop error");
        vm.clear_error();
        TEST("after clear_error the VM sleeps and runs again");
        const Clock::time_point t1 = Clock::now();
        run_source(vm, "import time\ntime.sleep(0.05)\nslept = 2\n", "<sleep2>");
        const double again = std::chrono::duration<double>(Clock::now() - t1).count();
        CHECK(!vm.had_error() && global_int(vm, "slept") == 2 && again >= 0.045, "expected a normal 50 ms sleep");
    }
#endif
    {
        VM vm; /* no stop requests enabled: the sleep is the whole time */
        vm.open_lib_globals(&zen_lib_base);
        vm.register_lib(&zen_lib_time);
        const Clock::time_point t0 = Clock::now();
        run_source(vm, "import time\ntime.sleep(0.12)\nslept = 3\n", "<sleep3>");
        const double secs = std::chrono::duration<double>(Clock::now() - t0).count();
        TEST("without stop requests time.sleep sleeps the whole time");
        CHECK(!vm.had_error() && global_int(vm, "slept") == 3 && secs >= 0.115, "expected the full 120 ms");
    }
}

/* =========================================================
** Host misuse: what a host gets wrong must give an error or nil, never a crash or a wrong value.
** ========================================================= */
static int g_misuse_dtor_calls = 0;
static Value g_misuse_seen = {};

static int native_raise_and_return(VM *vm, Value *args, int nargs)
{
    (void)nargs;
    vm->runtime_error("ValueError: raised by the host");
    args[0] = val_int(12345);
    return 1;
}

static void *misuse_ctor(VM *vm, int argc, Value *args)
{
    (void)vm; (void)argc; (void)args;
    return malloc(8);
}

/* Runs inside the sweep: calls back into the VM, as a careless host would. */
static void misuse_dtor(VM *vm, void *data)
{
    free(data);
    g_misuse_dtor_calls++;
    Value arg = val_int(g_misuse_dtor_calls);
    g_misuse_seen = vm->call_global("on_free", &arg, 1);
    (void)vm->get_global("counter");
}

static int native_run_bad_source(VM *vm, Value *args, int nargs)
{
    (void)nargs;
    Compiler compiler;
    ObjFunc *fn = compiler.compile(&vm->get_gc(), vm, "def (:\n", "<bad>");
    args[0] = val_bool(fn != nullptr);
    return 1;
}

static void test_host_misuse()
{
    printf("\n[Test] host misuse of the embedding API\n");
    VM vm;
    vm.open_lib_globals(&zen_lib_base);

    TEST("deref of a released or never-issued handle is nil");
    run_source(vm, "cb = [1, 2, 3]\n");
    const int h = vm.ref(vm.get_global("cb"));
    vm.unref(h);
    vm.unref(h);
    run_source(vm, "cb = None\n");
    vm.collect();
    const int h2 = vm.ref(val_int(7));
    CHECK(is_nil(vm.deref(-1)) && is_nil(vm.deref(1 << 30)) && is_nil(vm.deref(h2 + 1000)) &&
          vm.deref(h2).type == VAL_INT && vm.deref(h2).as.integer == 7,
          "a stale handle read something");
    vm.unref(h2);
    vm.unref(-5);
    vm.unref(1 << 30);

    TEST("a native that raises and returns a value: the error wins");
    vm.def_native("raise_and_return", native_raise_and_return, 0);
    run_source(vm,
               "try:\n"
               "    got = raise_and_return()\n"
               "    where = 'returned'\n"
               "except ValueError as e:\n"
               "    where = 'caught'\n");
    vm.clear_error();
    Value where = vm.get_global("where");
    CHECK(is_string(where) && strcmp(as_string(where)->chars, "caught") == 0, "the returned value was used");

    TEST("calling what cannot be called gives nil and an error");
    Value args[2] = {val_int(1), val_int(2)};
    Value r1 = vm.call_fn(val_int(3), args, 1);
    vm.clear_error();
    Value r2 = vm.call_global("no_such_function", args, 2);
    vm.clear_error();
    run_source(vm, "def two(a, b):\n    return a + b\n");
    Value r3 = vm.call_global("two", args, 1);
    vm.clear_error();
    Value r4 = vm.invoke(val_nil(), "anything", args, 0);
    vm.clear_error();
    Value r5 = vm.call_global("two", args, 2);
    CHECK(is_nil(r1) && is_nil(r2) && is_nil(r3) && is_nil(r4) && r5.type == VAL_INT && r5.as.integer == 3,
          "a bad call returned a value, or the good one after it failed");
    vm.clear_error();

    TEST("compiling bad source from inside a native");
    vm.def_native("run_bad_source", native_run_bad_source, 0);
    run_source(vm, "bad_ok = run_bad_source()\nafter_bad = 1\n");
    Value bad = vm.get_global("bad_ok");
    Value after = vm.get_global("after_bad");
    CHECK(bad.type == VAL_BOOL && !bad.as.boolean && after.type == VAL_INT, "the script did not go on");
    vm.clear_error();

    TEST("a destructor that calls into the VM during a collection");
    vm.def_class("Leaky").ctor(misuse_ctor).dtor(misuse_dtor).end();
    run_source(vm,
               "counter = 0\n"
               "def on_free(n):\n"
               "    global counter\n"
               "    counter = counter + n\n"
               "    return [n] * 100\n"
               "for i in range(2000):\n"
               "    x = Leaky()\n"
               "x = None\n"
               "junk = []\n"
               "for i in range(20000):\n"
               "    junk.append([i])\n");
    vm.collect();
    vm.clear_error();
    run_source(vm, "still = len(junk)\n");
    Value still = vm.get_global("still");
    CHECK(g_misuse_dtor_calls > 0 && still.type == VAL_INT && still.as.integer == 20000,
          "the VM broke after a destructor called into it");
    g_misuse_seen = val_nil();
}

int main()
{
    printf("=== Zen Embedding Tests (C++ <-> Script) ===\n");

    test_native_from_script();
    test_cpp_native_boundary();
    test_call_script_from_cpp();
    test_bidirectional_callback();
    test_host_swallows_callback_error();
    test_host_clear_error_writes();
    test_host_call_clears_registers();
    test_native_raises_and_returns();
    test_shared_globals();
    test_invoke_method();
    test_incremental_execution();
    test_native_struct();
    test_script_inherits_cpp_class();
    test_native_struct_builder();
    test_native_struct_field_types();
    test_class_builder_native_data();
    test_run_from_inside_script();
    test_resume_fiber_error_handling();
    test_generic_native_method();
    test_no_debug_hook();
    test_private_globals();
    test_closed_script_class();
    test_native_class_inference();
    test_failing_native_ctor();
    test_bytecode_roundtrip_fresh_vm();
    test_compiled_function_stays_alive();
    test_release_function();
    test_bytecode_many_selectors();
    test_index_beyond_32_bits();
    test_native_keyword_arguments();
    test_method_flags_and_gc();
    test_zen_bind();
    test_vec_values();
    test_host_refs_and_bound_methods();
    test_gc_tuning();
    test_native_properties();
    test_trace_source_survives_gc();
    test_forget_script_modules();
    test_source_with_length();
    test_add_module_source();
    test_signal_damaged();
    test_strict_mode();
    test_host_locale();
    test_sleep_stop();
    test_host_misuse();

    printf("\n========================================\n");
    printf("Results: %d passed, %d failed\n", g_tests_passed, g_tests_failed);
    printf("========================================\n");

    return g_tests_failed > 0 ? 1 : 0;
}
