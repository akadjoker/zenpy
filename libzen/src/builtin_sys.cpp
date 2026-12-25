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
#include "platform_file.h"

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
        const char *const kPath = "sys.path";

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

        /* ---- sys.path: a list in an object, so that what a script puts in it is a folder the VM looks in ---- */

        /* setattr reaches the field: with something else there, the list is empty from then on. */
        ObjArray *path_items(VM *vm, Value *args)
        {
            ObjInstance *self = as_instance(args[-1]);
            if (!is_array(self->fields[0]))
            {
                self->fields[0] = val_obj((Obj *)new_array(&vm->get_gc()));
                gc_write_barrier(&vm->get_gc(), (Obj *)self, self->fields[0].as.obj);
            }
            return as_array(self->fields[0]);
        }

        bool path_has(const ObjArray *items, Value v)
        {
            for (int32_t i = 0; i < arr_count(items); i++)
                if (values_equal(items->data[i], v))
                    return true;
            return false;
        }

        /* at INT64_MAX: the end */
        bool path_add(VM *vm, Value *args, int64_t at, Value folder)
        {
            if (!zen_path_arg(vm, &folder)) /* may run the script's __fspath__: the list is looked up after it */
            {
                vm->runtime_error("TypeError: sys.path holds str, not %s", zen_type_name(folder));
                return false;
            }
            ObjArray *items = path_items(vm, args);
            /* A host that shut the imports in chose the folders itself. */
            if (!vm->sandbox() && !vm->import_sandbox() && as_string(folder)->length > 0 && !path_has(items, folder))
                vm->add_search_path(as_cstring(folder));
            const int32_t n = arr_count(items);
            at = at < 0 ? at + n : at;
            at = at < 0 ? 0 : at > n ? n : at;
            array_push(&vm->get_gc(), items, folder);
            for (int32_t i = n; i > at; i--)
                items->data[i] = items->data[i - 1];
            items->data[at] = folder;
            return true;
        }

        int path_insert(VM *vm, Value *args, int)
        {
            if (!is_int(args[0]))
            {
                vm->runtime_error("TypeError: '%s' object cannot be interpreted as an integer", zen_type_name(args[0]));
                return -1;
            }
            return path_add(vm, args, args[0].as.integer, args[1]) ? 0 : -1;
        }
        int path_append(VM *vm, Value *args, int)
        {
            return path_add(vm, args, INT64_MAX, args[0]) ? 0 : -1;
        }
        int path_extend(VM *vm, Value *args, int)
        {
            if (!is_array(args[0]))
            {
                vm->runtime_error("TypeError: sys.path.extend() takes a list");
                return -1;
            }
            for (int32_t i = 0; i < arr_count(as_array(args[0])); i++)
                if (!path_add(vm, args, INT64_MAX, as_array(args[0])->data[i]))
                    return -1;
            return 0;
        }
        /* The folder stays one the VM looks in: only the list loses it. */
        int path_remove(VM *vm, Value *args, int)
        {
            ObjArray *items = path_items(vm, args);
            for (int32_t i = 0; i < arr_count(items); i++)
                if (values_equal(items->data[i], args[0]))
                {
                    for (; i + 1 < arr_count(items); i++)
                        items->data[i] = items->data[i + 1];
                    array_pop(items);
                    return 0;
                }
            vm->runtime_error("ValueError: list.remove(x): x not in list");
            return -1;
        }
        int path_contains(VM *vm, Value *args, int)
        {
            args[0] = val_bool(path_has(path_items(vm, args), args[0]));
            return 1;
        }
        int path_len(VM *vm, Value *args, int)
        {
            args[0] = val_int(arr_count(path_items(vm, args)));
            return 1;
        }
        int path_iter(VM *vm, Value *args, int)
        {
            return vm->iter_of(val_obj((Obj *)path_items(vm, args)), &args[0]) ? 1 : -1;
        }
        int path_getitem(VM *vm, Value *args, int)
        {
            const ObjArray *items = path_items(vm, args);
            const int64_t n = arr_count(items);
            const int64_t i = !is_int(args[0]) ? n : args[0].as.integer < 0 ? args[0].as.integer + n : args[0].as.integer;
            if (i < 0 || i >= n)
            {
                vm->runtime_error("IndexError: list index out of range");
                return -1;
            }
            args[0] = items->data[i];
            return 1;
        }
        int path_repr(VM *vm, Value *args, int)
        {
            ct::String out;
            zen_append_value(vm, out, val_obj((Obj *)path_items(vm, args)), true);
            args[0] = val_obj((Obj *)vm->make_string(out.c_str(), (int)out.size()));
            return 1;
        }

        Value make_path(VM *vm)
        {
            ObjClass *klass = vm->def_class("path")
                                  .field("__items")
                                  .constructable(false)
                                  .method("insert", path_insert, 2)
                                  .method("append", path_append, 1)
                                  .method("extend", path_extend, 1)
                                  .method("remove", path_remove, 1)
                                  .method("__contains__", path_contains, 1)
                                  .method("__len__", path_len, 0)
                                  .method("__iter__", path_iter, 0)
                                  .method("__getitem__", path_getitem, 1)
                                  .method("__repr__", path_repr, 0)
                                  .end(false);
            GC *gc = &vm->get_gc();
            ObjArray *items = new_array(gc);
            const char *script = g_argc > 0 ? g_argv[0] : "";
            const char *end = script;
            for (const char *p = script; *p; p++)
                if (*p == '/' || *p == '\\')
                    end = p;
            array_push(gc, items, val_obj((Obj *)vm->make_string(script, (int)(end - script))));
            ObjInstance *self = new_instance(gc, klass);
            self->fields[0] = val_obj((Obj *)items);
            return val_obj((Obj *)self);
        }

        int g_recursion_limit = 1000; /* zen's own limits are others: a script reads back what it set */

        int nat_setrecursionlimit(VM *vm, Value *args, int)
        {
            if (!is_int(args[0]) || args[0].as.integer < 1 || args[0].as.integer > INT32_MAX)
            {
                vm->runtime_error("ValueError: recursion limit must be greater or equal than 1");
                return -1;
            }
            g_recursion_limit = (int)args[0].as.integer;
            return 0;
        }
        int nat_getrecursionlimit(VM *, Value *args, int)
        {
            args[0] = val_int(g_recursion_limit);
            return 1;
        }
        int nat_encoding(VM *vm, Value *args, int)
        {
            args[0] = val_obj((Obj *)vm->make_string("utf-8"));
            return 1;
        }
        int nat_intern(VM *, Value *, int) { return 1; }

        int stream_self(VM *, Value *args, int)
        {
            args[0] = args[-1];
            return 1;
        }
        int stdout_isatty(VM *, Value *args, int)
        {
            args[0] = val_bool(platform_isatty(1));
            return 1;
        }
        int stderr_isatty(VM *, Value *args, int)
        {
            args[0] = val_bool(platform_isatty(2));
            return 1;
        }
        int stdin_isatty(VM *, Value *args, int)
        {
            args[0] = val_bool(platform_isatty(0));
            return 1;
        }

        Value make_stream(VM *vm, const char *name, NativeFn write, NativeFn flush, NativeFn isatty)
        {
            ObjClass *klass = vm->def_class(name)
                                  .constructable(false)
                                  .method("write", write, 1)
                                  .method("flush", flush, 0)
                                  .method("isatty", isatty, 0)
                                  .property("buffer", stream_self) /* a str holds bytes: the same stream takes both */
                                  .property("encoding", nat_encoding)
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
                vm->def_global(kStdout, make_stream(vm, "StdoutStream", stdout_write, stdout_flush, stdout_isatty));
                vm->def_global(kStderr, make_stream(vm, "StderrStream", stderr_write, stderr_flush, stderr_isatty));
                ObjClass *in = vm->def_class("StdinStream")
                                   .constructable(false)
                                   .method("read", stdin_read, 0)
                                   .method("readline", stdin_readline, 0)
                                   .method("readlines", stdin_readlines, 0)
                                   .method("isatty", stdin_isatty, 0)
                                   .property("buffer", stream_self)
                                   .method("__iter__", stdin_self, 0)
                                   .method("__next__", stdin_next, 0)
                                   .end(false);
                vm->def_global(kStdin, val_obj((Obj *)new_instance(&vm->get_gc(), in)));
            }
            if (vm->find_global(kPath) < 0)
                vm->def_global(kPath, make_path(vm));
            const char *const names[] = {kArgv, kStdout, kStderr, kStdin, kPath};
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
            char program[4096];
            if (!platform_executable(program, sizeof program))
                program[0] = '\0';
            vm->module_define("executable", val_obj((Obj *)vm->make_string(program)));
            vm->module_define("maxsize", val_int(INT64_MAX));
            vm->module_define("platform", val_obj((Obj *)vm->make_string(kPlatform)));
            vm->module_define("byteorder", val_obj((Obj *)vm->make_string(*(const uint8_t *)&probe ? "little" : "big")));
        }

        const NativeReg sys_functions[] = {
            {"exit", nat_exit, -1, 0},
            {"setrecursionlimit", nat_setrecursionlimit, 1, 0},
            {"getrecursionlimit", nat_getrecursionlimit, 0, 0},
            {"getdefaultencoding", nat_encoding, 0, 0},
            {"getfilesystemencoding", nat_encoding, 0, 0},
            {"intern", nat_intern, 1, 0},
        };
    }

    void set_sys_argv(int argc, const char *const *argv)
    {
        g_argc = argc;
        g_argv = argv;
    }

    extern const NativeLib zen_lib_sys = {"sys", sys_functions, (int)(sizeof(sys_functions) / sizeof(sys_functions[0])), nullptr, 0, sys_init};

} /* namespace zen */
