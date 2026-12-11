// Bug 177: two VMs alive at once, the same C++ type bound in both (an editor VM and a game VM); the game VM goes
// and the editor goes on. Not in the build: g++ -std=c++17 -g -I libzen/include/zen -I libzen/include -I libzen/src
//   tests/manual/gamehost/probes/two_vms_bind.cpp build-release/libzen/libzen.a -lpthread -ldl -lm
#include "vm.h"
#include "compiler.h"
#include "module.h"
#include "zen_bind.hpp"
#include <cstdio>
using namespace zen;
struct Thing { int hp = 10; };
static int t_hp(VM *, Thing *t) { return t->hp; }
static Thing g_thing;
static void bind_thing(VM &vm) { zen::bind::def_class<Thing>(vm, "Thing").method<&t_hp>("hp").end(); }
static void run(VM &vm, const char *src) {
    Compiler c; ObjFunc *fn = c.compile(&vm.get_gc(), &vm, src, "s.py"); vm.run(fn); vm.release_function(fn);
}
static void ask(VM &vm, const char *name) {
    // the host hands its object to this VM, as an engine does for a node
    Value v = zen::bind::wrap(vm, &g_thing);
    vm.def_global("thing", v);
    vm.clear_error();
    run(vm, "print('hp', thing.hp(), type(thing).__name__)\n");
    printf("  %s: had_error=%d\n", name, vm.had_error());
}
int main() {
    VM editor; editor.open_lib_globals(&zen_lib_base); bind_thing(editor);
    {
        VM game; game.open_lib_globals(&zen_lib_base); bind_thing(game);
        ask(game, "game (bound last)");
        ask(editor, "editor (bound first)");
    } // the game VM goes; the editor goes on
    run(editor, "print('editor after the game VM went:', thing.hp(), type(thing).__name__)\n");
    ask(editor, "editor wraps again");
    editor.collect();
    printf("end\n");
}
