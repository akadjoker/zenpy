/*
** re_host.cpp: runs one script with the CLI's modules plus `re`. Only for tests, until `re` is in the build.
**   re_host script.py [args...]
** RE_HOST_LIMIT=<bytes> sets the VM's memory limit.
*/
#include "vm.h"
#include "compiler.h"
#include "module.h"
#include "memory.h"
#include <cstdio>
#include <cstdlib>

namespace zen
{
    extern const NativeLib zen_lib_re;
}
using namespace zen;

static void add_libs(VM &vm)
{
    vm.open_lib_globals(&zen_lib_base);
    const NativeLib *const libs[] = {&zen_lib_math, &zen_lib_random, &zen_lib_time, &zen_lib_heapq, &zen_lib_struct,
                                     &zen_lib_numpy, &zen_lib_io, &zen_lib_os, &zen_lib_path, &zen_lib_sys,
                                     &zen_lib_json, &zen_lib_xml, &zen_lib_re};
    for (const NativeLib *lib : libs)
        vm.register_lib(lib);
    vm.set_exit_handling(true);
}

int main(int argc, char **argv)
{
    if (argc < 2)
    {
        fprintf(stderr, "usage: re_host script.py [args...]\n");
        return 2;
    }
    FILE *f = fopen(argv[1], "rb");
    if (!f)
    {
        fprintf(stderr, "re_host: cannot open '%s'\n", argv[1]);
        return 2;
    }
    fseek(f, 0, SEEK_END);
    const size_t size = (size_t)ftell(f);
    fseek(f, 0, SEEK_SET);
    char *source = (char *)calloc(size + 1, 1);
    const size_t got = source ? fread(source, 1, size, f) : 0;
    fclose(f);
    if (got != size)
        return 2;

    int status;
    {
        VM vm;
        add_libs(vm);
        if (const char *limit = getenv("RE_HOST_LIMIT"))
            vm.set_memory_limit((size_t)strtoull(limit, nullptr, 10));
        set_sys_argv(argc - 1, argv + 1);
        Compiler compiler;
        ObjFunc *fn = compiler.compile(&vm.get_gc(), &vm, source, size, argv[1]);
        if (!fn)
        {
            fprintf(stderr, "re_host: compilation failed.\n");
            free(source);
            return 1;
        }
        vm.run(fn);
        status = vm.exit_requested() ? vm.exit_status() : vm.had_error() ? 1 : 0;
    }
    free(source);
    return status;
}
