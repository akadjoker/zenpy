// 44d audit: one VM running inside a native of another (an editor that has the game VM run code), two pieces of
// thread-wide state the interpreter keeps. Not in the build:
//   g++ -std=c++17 -g -I libzen/include/zen -I libzen/include -I libzen/src \
//     tests/manual/gamehost/probes/two_vms_nested.cpp build-release/libzen/libzen.a -lpthread -ldl -lm
// Run from tests/manual/gamehost/probes (case 2 imports scripts/nested_mod.py).
//  1. active_vm: the dict code finds the VM to call __hash__/__eq__ with in a thread_local that execute() sets and
//     never puts back. After the native returns, A's dict lookups call A's __hash__ on VM B.
//  2. import_frames: the modules being imported now are kept per thread and found by name. B imports a module A is
//     in the middle of importing: B gets a module built from A's global indices and A's snapshot, read in B's globals.
#include "vm.h"
#include "compiler.h"
#include "module.h"
#include "zen_bind.hpp"
#include <cstdio>
using namespace zen;
static VM *g_b = nullptr;
static void run(VM &vm, const char *src)
{
    Compiler c;
    ObjFunc *fn = c.compile(&vm.get_gc(), &vm, src, "s.py");
    if (!fn) { printf("  does not compile\n"); return; }
    vm.run(fn);
    vm.release_function(fn);
    if (vm.had_error()) { printf("  (error in this VM)\n"); vm.clear_error(); }
}
static const char *g_b_src = "";
static void run_b(VM *) { run(*g_b, g_b_src); }
static void nothing(VM *) {}
int main(int argc, char **argv)
{
    const int which = argc > 1 ? atoi(argv[1]) : 0;
    VM a;
    a.open_lib_globals(&zen_lib_base);
    zen::bind::def_fn<&run_b>(a, "run_b");
    {
        VM b;
        g_b = &b;
        b.open_lib_globals(&zen_lib_base);
        zen::bind::def_fn<&nothing>(b, "run_b");
        if (which == 0 || which == 1)
        {
            printf("case 1: a dict with instance keys in A, after a native that runs B\n");
            g_b_src = "z = [i for i in range(3)]\n";
            run(a, "class K:\n"
                   "    def __init__(self, v):\n"
                   "        self.v = v\n"
                   "    def __hash__(self):\n"
                   "        return hash(self.v)\n"
                   "    def __eq__(self, o):\n"
                   "        return isinstance(o, K) and self.v == o.v\n"
                   "d = {K(1): 'one', K(2): 'two'}\n"
                   "run_b()\n"
                   "print('  A after run_b: d[K(2)] =', d[K(2)], ', K(1) in d:', K(1) in d)\n");
        }
        if (which == 0 || which == 2)
        {
            printf("case 2: B imports a module that A is importing\n");
            g_b_src = "import nested_mod\nprint('  B sees nested_mod.WHO =', nested_mod.WHO)\n";
            run(a, "import nested_mod\nprint('  A sees nested_mod.WHO =', nested_mod.WHO)\n");
        }
        g_b = nullptr;
    } // B goes
    if (which == 0 || which == 1)
    {
        printf("case 1b: A again, B is gone\n");
        run(a, "print('  A: d[K(1)] =', d[K(1)])\n");
    }
    a.collect();
    printf("end\n");
}
