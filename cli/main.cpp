/*
** zen_main.cpp — CLI entry point for the Zen language.
** Usage:
**   ./zen              → REPL (interactive)
**   ./zen file.zen     → compile and run file
**   ./zen -e "code"    → compile and run inline code
**   ./zen --modules    → list the modules inside this binary
*/

#include "vm.h"
#include "compiler.h"
#include "module.h"
#include "memory.h"
#include "debug.h"
#include "bytecode.h"

 
#include <cstdio>
#include <cstdlib>
#include <cstring>

using namespace zen;

#ifdef _WIN32
/* Declared here: windows.h has names of its own that clash with the VM's. */
extern "C" __declspec(dllimport) unsigned int __stdcall GetConsoleOutputCP(void);
extern "C" __declspec(dllimport) int __stdcall SetConsoleOutputCP(unsigned int code_page);
static unsigned int g_console_code_page = 0;

/* Scripts print UTF-8; the console goes back to what it was at the end. */
static void console_utf8()
{
    g_console_code_page = GetConsoleOutputCP();
    if (g_console_code_page == 0 || g_console_code_page == 65001 || !SetConsoleOutputCP(65001))
        return;
    atexit([]() { SetConsoleOutputCP(g_console_code_page); });
}
#endif

/* =========================================================
** Read file into malloc'd buffer
** ========================================================= */

static char *read_file(const char *path, long *out_size = nullptr)
{
    FILE *f = fopen(path, "rb");
    if (!f)
    {
        fprintf(stderr, "zen: cannot open '%s'\n", path);
        return nullptr;
    }

    /* ftell() lies for pipes and /dev/stdin: read in chunks instead. */
    size_t cap = 65536, read = 0;
    char *buf = (char *)malloc(cap + 1);
    if (!buf)
    {
        fclose(f);
        fprintf(stderr, "zen: out of memory\n");
        return nullptr;
    }
    while (true)
    {
        size_t got = fread(buf + read, 1, cap - read, f);
        read += got;
        if (got == 0 || feof(f) || ferror(f))
            break;
        if (read == cap)
        {
            cap *= 2;
            char *nb = (char *)realloc(buf, cap + 1);
            if (!nb)
            {
                free(buf);
                fclose(f);
                fprintf(stderr, "zen: out of memory\n");
                return nullptr;
            }
            buf = nb;
        }
    }
    buf[read] = '\0';
    fclose(f);
    if (out_size)
        *out_size = (long)read;
    return buf;
}

/* =========================================================
** Run source code (compile + execute)
** ========================================================= */

static bool g_disassemble = false;
static bool g_dis_only = false;
static bool g_verbose = false;
static const char *g_dump_path = nullptr;
static bool g_strip_debug = false;
static bool g_strict = false;
static bool g_check_only = false; /* --check: compile, report errors, do not run */
static const char *g_search_paths[16];
static int g_num_search_paths = 0;

/* The native modules of this build (-DZEN_MODULE_<NAME>=OFF leaves one out: it has no zen_lib_<name> to link).
** Those written in zenpy are in zen_script_libs. */
static const NativeLib *const g_native_libs[] = {
#ifndef ZEN_NO_MODULE_MATH
    &zen_lib_math,
#endif
#ifndef ZEN_NO_MODULE_RANDOM
    &zen_lib_random,
#endif
#ifndef ZEN_NO_MODULE_TIME
    &zen_lib_time,
#endif
#ifndef ZEN_NO_MODULE_ERRNO
    &zen_lib_errno,
#endif
#ifndef ZEN_NO_MODULE_HEAPQ
    &zen_lib_heapq,
#endif
#ifndef ZEN_NO_MODULE_STRUCT
    &zen_lib_struct,
#endif
#ifndef ZEN_NO_MODULE_NUMPY
    &zen_lib_numpy,
#endif
#ifndef ZEN_NO_MODULE_IO
    &zen_lib_io,
#endif
#ifndef ZEN_NO_MODULE_OS
    &zen_lib_os,
#endif
#ifndef ZEN_NO_MODULE_PATH
    &zen_lib_path,
#endif
#ifndef ZEN_NO_MODULE_SYS
    &zen_lib_sys,
#endif
#ifndef ZEN_NO_MODULE_JSON
    &zen_lib_json,
#endif
#ifndef ZEN_NO_MODULE_XML
    &zen_lib_xml,
#endif
#ifndef ZEN_NO_MODULE_NET
    &zen_lib_net,
#endif
#ifndef ZEN_NO_MODULE_HTTP
    &zen_lib_http,
#endif
#ifndef ZEN_NO_MODULE_COPY
    &zen_lib_copy,
#endif
#ifndef ZEN_NO_MODULE_DEQUE
    &zen_lib_deque,
#endif
#ifndef ZEN_NO_MODULE_BASE64
    &zen_lib_base64,
#endif
#ifndef ZEN_NO_MODULE_HASHLIB
    &zen_lib_hashlib,
#endif
#ifndef ZEN_NO_MODULE_ZLIB
    &zen_lib_zlib,
#endif
#ifndef ZEN_NO_MODULE_RE
    &zen_lib_re,
#endif
#ifndef ZEN_NO_MODULE_IMAGE
    &zen_lib_image,
#endif
#if !defined(ZEN_NO_MODULE_SUBPROCESS) && !defined(__EMSCRIPTEN__)
    &zen_lib_subprocess,
#endif
    nullptr,
};

static void register_default_libs(VM &vm)
{
    vm.open_lib_globals(&zen_lib_base); /* always available */
    for (const NativeLib *const *lib = g_native_libs; *lib; lib++)
        vm.register_lib(*lib);
    vm.set_script_libs(zen_script_libs);
    vm.set_exit_handling(true);

    for (int i = 0; i < g_num_search_paths; i++)
        vm.add_search_path(g_search_paths[i]);
}

/* --modules: what `import` finds with no file on disk */
static int list_modules()
{
    for (const NativeLib *const *lib = g_native_libs; *lib; lib++)
        printf("%-12s native\n", (*lib)->name);
    for (const ScriptLib *lib = zen_script_libs; lib->name; lib++)
        if (lib->source)
            printf("%-12s zenpy, %d bytes\n", lib->name, (int)lib->length);
    return 0;
}

static void install_args(VM &vm, int script_argc, char **script_argv)
{
    ObjArray *args_arr = new_array(&vm.get_gc());
    for (int i = 0; i < script_argc; i++)
    {
        ObjString *s = vm.make_string(script_argv[i]);
        array_push(&vm.get_gc(), args_arr, val_obj((Obj *)s));
    }
    vm.def_global("args", val_obj((Obj *)args_arr));
}

/* SystemExit's code, or 1 after an error. */
static int run_status(const VM &vm)
{
    return vm.exit_requested() ? vm.exit_status() : vm.had_error() ? 1 : 0;
}

static void disassemble_nested(ObjFunc *fn, VM *vm)
{
    for (int i = 0; i < fn->const_count; i++)
    {
        Value v = fn->constants[i];
        if (v.type == VAL_OBJ && v.as.obj && v.as.obj->type == OBJ_FUNC)
        {
            ObjFunc *nested = (ObjFunc *)v.as.obj;
            const char *n = nested->name ? nested->name->chars : "<anon>";
            disassemble_func(nested, n, vm);
            disassemble_nested(nested, vm);
        }
    }
}

static int run_source(const char *source, size_t length, const char *filename,
                      int script_argc = 0, char **script_argv = nullptr)
{
    VM vm;
    register_default_libs(vm);
    install_args(vm, script_argc, script_argv);
    vm.set_strict(g_strict);

    Compiler compiler;
    ObjFunc *fn = compiler.compile(&vm.get_gc(), &vm, source, length, filename);

    if (!fn)
    {
        fprintf(stderr, "zen: compilation failed.\n");
        return 1;
    }
    if (g_check_only)
        return 0;

    if (g_disassemble)
    {
        disassemble_func(fn, filename, &vm);
        disassemble_nested(fn, &vm);
        dump_constants(fn);
        printf("--- execution ---\n");
    }

    if (g_dump_path && strcmp(g_dump_path, filename) == 0)
    {
        fprintf(stderr, "zen: --dump would write over the script '%s'\n", filename);
        return 1;
    }
    if (g_dump_path)
    {
        char err[256] = {0};
        BytecodeStats stats;
        if (!dump_bytecode_file(&vm, fn, g_dump_path, g_strip_debug,
                                g_verbose ? &stats : nullptr, err, sizeof(err)))
        {
            fprintf(stderr, "zen: bytecode dump failed: %s\n", err[0] ? err : "unknown error");
            return 1;
        }
        if (g_verbose)
        {
            printf("zen: dumped bytecode '%s'\n", g_dump_path);
            printf("  bytes:        %zu\n", stats.bytes);
            printf("  globals:      %u\n", stats.globals);
            printf("  selectors:    %u\n", stats.selectors);
            printf("  functions:    %u\n", stats.functions);

            printf("  classes:      %u\n", stats.classes);
            printf("  closures:     %u\n", stats.closures);
            printf("  strings:      %u\n", stats.strings);
            printf("  constants:    %u\n", stats.constants);
            printf("  instructions: %u\n", stats.instructions);
        }
        if (g_dis_only)
            return 0;
        return 0;
    }

    if (g_dis_only) return 0;

    vm.run(fn);
    const int status = run_status(vm);
    vm.close_generators();
    return status;
}

static int run_bytecode(const uint8_t *data, size_t size, const char *filename,
                        int script_argc = 0, char **script_argv = nullptr)
{
    VM vm;
    register_default_libs(vm);
    install_args(vm, script_argc, script_argv);
    vm.set_strict(g_strict);

    char err[256] = {0};
    ObjFunc *fn = load_bytecode_buffer(&vm, data, size, err, sizeof(err));
    if (!fn)
    {
        fprintf(stderr, "zen: bytecode load failed: %s\n", err[0] ? err : "unknown error");
        return 1;
    }

    if (g_disassemble)
    {
        disassemble_func(fn, filename, &vm);
        disassemble_nested(fn, &vm);
        dump_constants(fn);
        printf("--- execution ---\n");
    }

    if (g_dis_only)
        return 0;

    vm.run(fn);
    const int status = run_status(vm);
    vm.close_generators();
    return status;
}

/* =========================================================
** REPL
** ========================================================= */

static int repl()
{
    printf("zen %s  [type 'exit' to quit]\n", "0.1.0");

    VM vm;
    register_default_libs(vm);
    Compiler compiler;

    char line[4096];
    for (;;)
    {
        printf(">> ");
        fflush(stdout);

        if (!fgets(line, sizeof(line), stdin))
        {
            printf("\n");
            break;
        }

        /* Strip newline */
        size_t len = strlen(line);
        if (len > 0 && line[len - 1] == '\n')
            line[len - 1] = '\0';

        /* Exit command */
        if (strcmp(line, "exit") == 0 || strcmp(line, "quit") == 0)
            break;

        /* Skip empty lines */
        if (line[0] == '\0')
            continue;

        ObjFunc *fn = compiler.compile(&vm.get_gc(), &vm, line, "<repl>");
        if (fn)
        {
            vm.run(fn);
            if (vm.exit_requested())
                return vm.exit_status();
        }
    }
    return 0;
}

/* =========================================================
** Main
** ========================================================= */

int main(int argc, char **argv)
{
#ifdef _WIN32
    console_utf8();
#endif
    if (argc == 1)
    {
        /* No arguments: REPL */
        return repl();
    }

    /* Parse flags */
    const char *source_code = nullptr;
    const char *file_path = nullptr;
    int script_arg_start = 0; /* index in argv where script args begin */

    for (int i = 1; i < argc; i++)
    {
        if (strcmp(argv[i], "--dis") == 0 || strcmp(argv[i], "-d") == 0)
        {
            g_disassemble = true;
        }
        else if (strcmp(argv[i], "--dis-only") == 0)
        {
            g_disassemble = true;
            g_dis_only = true;
        }
        else if (strcmp(argv[i], "--dump") == 0 && i + 1 < argc)
        {
            g_dump_path = argv[++i];
        }
        else if (strcmp(argv[i], "--strip-debug") == 0)
        {
            g_strip_debug = true;
        }
        else if (strcmp(argv[i], "--check") == 0)
        {
            g_check_only = true;
        }
        else if (strcmp(argv[i], "--modules") == 0)
        {
            return list_modules();
        }
        else if (strcmp(argv[i], "--strict") == 0)
        {
            g_strict = true;
        }
        else if (strcmp(argv[i], "-v") == 0 || strcmp(argv[i], "--verbose") == 0)
        {
            g_verbose = true;
        }
        else if (strcmp(argv[i], "-e") == 0 && i + 1 < argc)
        {
            source_code = argv[++i];
        }
        else if ((strcmp(argv[i], "-I") == 0 || strcmp(argv[i], "--include") == 0) && i + 1 < argc)
        {
            if (g_num_search_paths < 16)
                g_search_paths[g_num_search_paths++] = argv[++i];
            else
                i++; /* skip silently */
        }
        else if (argv[i][0] != '-')
        {
            file_path = argv[i];
            script_arg_start = i + 1; /* everything after is script args */
            break;
        }
        else
        {
            fprintf(stderr, "zen: unknown option '%s'\n", argv[i]);
            return 1;
        }
    }

    if (source_code)
    {
#ifndef ZEN_NO_MODULE_SYS
        static const char *const name = "-e";
        set_sys_argv(1, &name);
#endif
        return run_source(source_code, strlen(source_code), "<cmdline>");
    }

    if (file_path)
    {
        long size = 0;
        char *data = read_file(file_path, &size);
        if (!data)
            return 1;
        int sa = script_arg_start;
#ifndef ZEN_NO_MODULE_SYS
        set_sys_argv(argc - sa + 1, argv + sa - 1);
#endif
        int result = is_bytecode_buffer((const uint8_t *)data, (size_t)size)
                         ? run_bytecode((const uint8_t *)data, (size_t)size, file_path, argc - sa, argv + sa)
                         : run_source(data, (size_t)size, file_path, argc - sa, argv + sa);
        free(data);
        return result;
    }

    fprintf(stderr, "zen: no input specified\n");
    return 1;
}
