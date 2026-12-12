/* =========================================================
** builtin_sys.cpp — "sys" module for Zen
**
**   sys.argv              → list: the script, then its arguments
**   sys.stdout            → write(str), flush()
**   sys.stderr            → the same, where error messages go
**   sys.exit([code])      → raises SystemExit(code)
**
** Only the CLI registers it: a host that wants it calls register_lib(&zen_lib_sys).
** ========================================================= */

#include "module.h"
#include "vm.h"
#include "memory.h"
#include "zenconf.h"

#include <cstdio>

namespace zen
{
    namespace
    {
        /* What `import sys` hands out is made once per VM and kept in these globals: a script cannot spell them. */
        const char *const kArgv = "sys.argv";
        const char *const kStdout = "sys.stdout";
        const char *const kStderr = "sys.stderr";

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
            }
            const char *const names[] = {kArgv, kStdout, kStderr};
            for (const char *name : names)
                vm->module_define(name + 4, vm->get_global(vm->find_global(name)));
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
