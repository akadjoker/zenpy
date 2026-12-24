/* =========================================================
** builtin_sys.cpp — "sys" module for Zen
**
**   sys.argv              → list: the script, then its arguments
**   sys.stdout            → write(str), flush()
**   sys.stderr            → the same, where error messages go
**   sys.stdin             → read(), readline(), readlines(), for line in sys.stdin
**   sys.maxsize, platform, byteorder, version, version_info
**   sys.exit([code])      → raises SystemExit(code)
**
** Only the CLI registers it: a host that wants it calls register_lib(&zen_lib_sys).
** ========================================================= */

#include "module.h"
#include "vm.h"
#include "memory.h"
#include "zenconf.h"
#include "text_internal.h"

#include <cstdio>

namespace zen
{
    namespace
    {
        /* What `import sys` hands out is made once per VM and kept in these globals: a script cannot spell them. */
        const char *const kArgv = "sys.argv";
        const char *const kStdout = "sys.stdout";
        const char *const kStderr = "sys.stderr";
        const char *const kStdin = "sys.stdin";

#if defined(__EMSCRIPTEN__)
        const char *const kPlatform = "emscripten";
#elif defined(_WIN32)
        const char *const kPlatform = "win32";
#elif defined(__APPLE__)
        const char *const kPlatform = "darwin";
#elif defined(__FreeBSD__)
        const char *const kPlatform = "freebsd";
#else
        const char *const kPlatform = "linux";
#endif

        int g_argc = 0;
        const char *const *g_argv = nullptr;

        int stream_text(VM *vm, Value *args, int nargs, ObjString **out)
        {
            if (nargs != 1 || !is_string(args[0]))
            {
                vm->runtime_error("TypeError: write() argument must be str");
                return -1;
            }
            *out = as_string(args[0]);
            args[0] = val_int((*out)->length);
            return 1;
        }

        int stdout_write(VM *vm, Value *args, int nargs)
        {
            ObjString *text;
            const int n = stream_text(vm, args, nargs, &text);
            if (n > 0)
                zen_write(text->chars, (size_t)text->length);
            return n;
        }

        int stderr_write(VM *vm, Value *args, int nargs)
        {
            ObjString *text;
            const int n = stream_text(vm, args, nargs, &text);
            if (n <= 0)
                return n;
            const ZenCallbacks &cb = vm->callbacks();
            if (cb.print_err) /* where the host wants the error messages */
                cb.print_err(text->chars, text->length, cb.userdata);
            else
                zen_writeerr(text->chars, (size_t)text->length);
            return n;
        }

        int stdout_flush(VM *, Value *, int)
        {
            fflush(stdout);
            return 0;
        }

        int stderr_flush(VM *, Value *, int)
        {
            fflush(stderr);
            return 0;
        }

        /* One line of the standard input with its "\n" ("\r\n" read as "\n"); nothing at the end */
        void stdin_line(ct::String &out)
        {
            int c;
            while ((c = getc(stdin)) != EOF)
            {
                if (c == '\n' && !out.empty() && out[out.size() - 1] == '\r')
                    out[out.size() - 1] = '\n';
                else
                    out += (char)c;
                if (c == '\n')
                    return;
            }
        }

        int give_text(VM *vm, Value *args, const ct::String &text)
        {
            args[0] = val_obj((Obj *)create_string(&vm->get_gc(), text.c_str(), (int)text.size()));
            return 1;
        }

        int stdin_readline(VM *vm, Value *args, int)
        {
            ct::String line;
            stdin_line(line);
            return give_text(vm, args, line);
        }

        int stdin_read(VM *vm, Value *args, int)
        {
            ct::String all;
            for (;;)
            {
                const size_t before = all.size();
                stdin_line(all);
                if (all.size() == before)
                    return give_text(vm, args, all);
                if (all.size() > 100u * 1024 * 1024)
                {
                    vm->runtime_error("OSError: sys.stdin.read: the input is over 100 MB");
                    return -1;
                }
            }
        }

        int stdin_self(VM *, Value *args, int)
        {
            args[0] = args[-1];
            return 1;
        }

        int stdin_next(VM *vm, Value *args, int)
        {
            ct::String line;
            stdin_line(line);
            if (line.empty())
            {
                vm->runtime_error("StopIteration");
                return -1;
            }
            return give_text(vm, args, line);
        }

        int stdin_readlines(VM *vm, Value *args, int)
        {
            return zen_spread_to_array(vm, args[-1], &args[0]) ? 1 : -1;
        }

        int nat_exit(VM *vm, Value *args, int nargs)
        {
            if (nargs > 1)
            {
                vm->runtime_error("TypeError: exit expected at most 1 argument, got %d", nargs);
                return -1;
            }
            const Value exc = vm->make_instance(vm->exception_class(VM::EXC_SYSTEM_EXIT), args, nargs);
            if (!vm->had_error())
                vm->raise_value(exc, false);
            return -1;
        }

        Value make_stream(VM *vm, const char *name, NativeFn write, NativeFn flush)
        {
            ObjClass *klass = vm->def_class(name)
                                  .constructable(false)
                                  .method("write", write, 1)
                                  .method("flush", flush, 0)
                                  .end(false);
            return val_obj((Obj *)new_instance(&vm->get_gc(), klass));
        }

        void sys_init(VM *vm)
        {
            if (vm->find_global(kArgv) < 0)
            {
                ObjArray *argv = new_array(&vm->get_gc());
                if (g_argc == 0)
                    array_push(&vm->get_gc(), argv, val_obj((Obj *)vm->make_string("")));
                for (int i = 0; i < g_argc; i++)
                    array_push(&vm->get_gc(), argv, val_obj((Obj *)vm->make_string(g_argv[i])));
                vm->def_global(kArgv, val_obj((Obj *)argv));
                vm->def_global(kStdout, make_stream(vm, "StdoutStream", stdout_write, stdout_flush));
                vm->def_global(kStderr, make_stream(vm, "StderrStream", stderr_write, stderr_flush));
                ObjClass *in = vm->def_class("StdinStream")
                                   .constructable(false)
                                   .method("read", stdin_read, 0)
                                   .method("readline", stdin_readline, 0)
                                   .method("readlines", stdin_readlines, 0)
                                   .method("__iter__", stdin_self, 0)
                                   .method("__next__", stdin_next, 0)
                                   .end(false);
                vm->def_global(kStdin, val_obj((Obj *)new_instance(&vm->get_gc(), in)));
            }
            const char *const names[] = {kArgv, kStdout, kStderr, kStdin};
            for (const char *name : names)
                vm->module_define(name + 4, vm->get_global(vm->find_global(name)));

            if (!vm->importing_module()) /* loading a .zbc: these would become globals called version and platform */
                return;
            GC *gc = &vm->get_gc();
            const uint16_t probe = 1;
            /* the Python whose behaviour zen follows: `sys.version_info >= (3, 8)` compares as a list */
            ObjArray *version = new_tuple(gc, 3);
            for (int part : {3, 12, 0})
                array_push(gc, version, val_int(part));
            vm->module_define("version_info", val_obj((Obj *)version));
            vm->module_define("version", val_obj((Obj *)vm->make_string("3.12.0 (zenpy)")));
            vm->module_define("maxsize", val_int(INT64_MAX));
            vm->module_define("platform", val_obj((Obj *)vm->make_string(kPlatform)));
            vm->module_define("byteorder", val_obj((Obj *)vm->make_string(*(const uint8_t *)&probe ? "little" : "big")));
        }

        const NativeReg sys_functions[] = {
            {"exit", nat_exit, -1, 0},
        };
    }

    void set_sys_argv(int argc, const char *const *argv)
    {
        g_argc = argc;
        g_argv = argv;
    }

    extern const NativeLib zen_lib_sys = {"sys", sys_functions, 1, nullptr, 0, sys_init};

} /* namespace zen */
