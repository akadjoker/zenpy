/* =========================================================
** builtin_os.cpp — os module for Zen
**
** OS interaction: getcwd, listdir, mkdir, remove, rename,
**                 makedirs, rmdir, getenv, environ, exit, os.path.
**
** Usage:
**   import os
**   print(os.getcwd())
**   files = os.listdir(".")
**   os.mkdir("newdir")
**   os.remove("file.txt")
**   os.rename("old.txt", "new.txt")
**   print(os.getenv("HOME"))
** ========================================================= */

#include "module.h"
#include "vm.h"
#include "memory.h"
#include "text_internal.h"
#include "platform_file.h"
#include <ct/string.hpp>
#include <cerrno>
#include <cstdio>
#include <cstdlib>
#include <cstring>

#if defined(__APPLE__)
#include <crt_externs.h>
#elif !defined(_WIN32)
extern "C" char **environ;
#endif

namespace zen
{
    extern const NativeReg zen_os_path_functions[]; /* builtin_path.cpp */

    /* The error of a file operation that has just failed, with the class and the text CPython gives for its errno. */
    static int os_error(VM *vm, const char *path)
    {
        const int code = errno ? errno : ENOENT;
        vm->runtime_error("%s: [Errno %d] %s: '%s'",
                          code == ENOENT ? "FileNotFoundError" : code == EACCES || code == EPERM ? "PermissionError" : "OSError",
                          code, strerror(code), path);
        return -1;
    }

    static bool path_argument(VM *vm, const char *who, Value *args, int nargs)
    {
        if (nargs >= 1 && is_string(args[0]))
            return true;
        if (nargs < 1)
            vm->runtime_error("TypeError: %s() missing required argument 'path' (pos 1)", who);
        else
            vm->runtime_error("TypeError: %s: path should be string, bytes or os.PathLike, not %s", who, zen_type_name(args[0]));
        return false;
    }

    /* getcwd() → string */
    static int nat_getcwd(VM *vm, Value *args, int nargs)
    {
        if (nargs != 0)
        {
            vm->runtime_error("TypeError: getcwd() takes no arguments (%d given)", nargs);
            return -1;
        }
        char buf[4096];
        if (!platform_getcwd(buf, sizeof(buf)))
        {
            vm->runtime_error("os.getcwd: failed");
            return -1;
        }
        args[0] = val_obj((Obj *)vm->make_string(buf));
        return 1;
    }

    /* chdir(path) → nil */
    static int nat_chdir(VM *vm, Value *args, int nargs)
    {
        if (!path_argument(vm, "chdir", args, nargs))
            return -1;
        errno = 0;
        return platform_chdir(as_cstring(args[0])) ? 0 : os_error(vm, as_cstring(args[0]));
    }

    /* listdir(path) → list of strings */
    static int nat_listdir(VM *vm, Value *args, int nargs)
    {
        if (nargs > 1)
        {
            vm->runtime_error("TypeError: listdir() takes at most 1 argument (%d given)", nargs);
            return -1;
        }
        if (nargs == 1 && !is_nil(args[0]) && !path_argument(vm, "listdir", args, nargs))
            return -1;
        const char *path = nargs == 1 && is_string(args[0]) ? as_cstring(args[0]) : ".";
        errno = 0;
        PlatformDir dir(path);
        if (!dir.is_open())
            return os_error(vm, path);
        /* GC_SAFE: root the array through the args window right away (path
        ** was consumed above), and give the string in flight one reusable
        ** root slot — array_push may allocate before storing it. */
        GC *gc = &vm->get_gc();
        ObjArray *arr = new_array(gc);
        args[0] = val_obj((Obj *)arr);
        Value *name_root = vm->root(val_nil());
        if (!name_root)
            return -1;
        while (const char *name = dir.next())
        {
            *name_root = val_obj((Obj *)create_string(gc, name, (int)strlen(name)));
            array_push(gc, arr, *name_root);
        }
        return 1;
    }

    /* mkdir(path) → nil */
    static int nat_mkdir(VM *vm, Value *args, int nargs)
    {
        if (!path_argument(vm, "mkdir", args, nargs))
            return -1;
        errno = 0;
        return platform_mkdir(as_cstring(args[0])) ? 0 : os_error(vm, as_cstring(args[0]));
    }

    /* makedirs(name, exist_ok=False): the missing folders above it too */
    static int nat_makedirs(VM *vm, Value *args, int nargs)
    {
        if (!path_argument(vm, "makedirs", args, nargs))
            return -1;
        ct::String path;
        path.append(as_cstring(args[0]), (size_t)as_string(args[0])->length);
        while (path.size() > 1 && (path[path.size() - 1] == '/' || path[path.size() - 1] == '\\'))
            path.pop_back();
        for (size_t i = 1; i < path.size(); i++)
        {
            const char sep = path[i];
            if (sep != '/' && sep != '\\')
                continue;
            path[i] = '\0';
            if (platform_path_kind(path.c_str()) == PATH_NONE)
                platform_mkdir(path.c_str()); /* what fails here fails again below, with the whole path in the error */
            path[i] = sep;
        }
        if (nargs >= 2 && is_truthy(args[1]) && platform_path_kind(path.c_str()) == PATH_DIR)
            return 0;
        errno = 0;
        return platform_mkdir(path.c_str()) ? 0 : os_error(vm, as_cstring(args[0]));
    }

    /* rmdir(path): an empty folder */
    static int nat_rmdir(VM *vm, Value *args, int nargs)
    {
        if (!path_argument(vm, "rmdir", args, nargs))
            return -1;
        const char *path = as_cstring(args[0]);
        errno = platform_path_kind(path) == PATH_FILE ? ENOTDIR : 0;
        return errno == 0 && platform_remove(path) ? 0 : os_error(vm, path);
    }

    /* remove(path), unlink(path) → nil; an empty folder goes too */
    static int nat_remove(VM *vm, Value *args, int nargs)
    {
        if (!path_argument(vm, "remove", args, nargs))
            return -1;
        errno = 0;
        return platform_remove(as_cstring(args[0])) ? 0 : os_error(vm, as_cstring(args[0]));
    }

    /* rename(old, new) → nil */
    static int nat_rename(VM *vm, Value *args, int nargs)
    {
        if (!path_argument(vm, "rename", args, nargs) || !path_argument(vm, "rename", args + 1, nargs - 1))
            return -1;
        errno = 0;
        return platform_rename(as_cstring(args[0]), as_cstring(args[1])) ? 0 : os_error(vm, as_cstring(args[0]));
    }

    /* getenv(name, default=None) → string or the default */
    static int nat_getenv(VM *vm, Value *args, int nargs)
    {
        if (nargs < 1 || !is_string(args[0]))
        {
            vm->runtime_error("TypeError: str expected, not %s", nargs < 1 ? "nothing" : zen_type_name(args[0]));
            return -1;
        }
        const char *val = getenv(as_cstring(args[0]));
        args[0] = val ? val_obj((Obj *)vm->make_string(val)) : nargs >= 2 ? args[1] : val_nil();
        return 1;
    }

    /* exit(code?) → does not return */
    static int nat_exit(VM *vm, Value *args, int nargs)
    {
        (void)vm;
        int code = 0;
        if (nargs >= 1 && is_int(args[0]))
            code = (int)args[0].as.integer;
        exit(code);
        return 0; /* unreachable */
    }

    /* isdir(path) → bool */
    static int nat_isdir(VM *vm, Value *args, int nargs)
    {
        if (nargs != 1 || !is_string(args[0]))
        {
            path_argument(vm, "isdir", args, nargs);
            return -1;
        }
        const bool result = platform_path_kind(as_cstring(args[0])) == PATH_DIR;
        args[0] = val_bool(result);
        return 1;
    }

    /* isfile(path) → bool */
    static int nat_isfile(VM *vm, Value *args, int nargs)
    {
        if (nargs != 1 || !is_string(args[0]))
        {
            path_argument(vm, "isfile", args, nargs);
            return -1;
        }
        const bool result = platform_path_kind(as_cstring(args[0])) == PATH_FILE;
        args[0] = val_bool(result);
        return 1;
    }

    /* os.path.exists(path) → bool: a file or a directory */
    static int nat_exists(VM *vm, Value *args, int nargs)
    {
        if (nargs != 1 || !is_string(args[0]))
        {
            path_argument(vm, "exists", args, nargs);
            return -1;
        }
        const bool result = platform_path_kind(as_cstring(args[0])) != PATH_NONE;
        args[0] = val_bool(result);
        return 1;
    }

    /* os.path.getsize(path) → bytes */
    static int nat_getsize(VM *vm, Value *args, int nargs)
    {
        if (!path_argument(vm, "getsize", args, nargs))
            return -1;
        errno = 0;
        FILE *f = platform_fopen(as_cstring(args[0]), "rb");
        if (!f)
            return os_error(vm, as_cstring(args[0]));
        const int64_t size = platform_fseek(f, 0, SEEK_END);
        fclose(f);
        if (size < 0 || platform_path_kind(as_cstring(args[0])) != PATH_FILE)
        {
            vm->runtime_error("OSError: getsize: '%s' is not a regular file", as_cstring(args[0]));
            return -1;
        }
        args[0] = val_int(size);
        return 1;
    }

    /* os.path: exists, isfile and isdir of this module, and what the path module has (join,
    ** dirname, basename, splitext, ext, stem, isabs, norm), with Python's versions over them. Built when `import os` fills the
    ** module map; opened as plain globals there is no map to put it in. */
    static void os_init(VM *vm)
    {
        if (!vm->importing_module())
            return;
        GC *gc = &vm->get_gc();
        ObjMap *sub = new_map(gc);
        sub->is_module = true;
        Value held = val_obj((Obj *)sub);
        (void)held;
        auto add = [&](const char *name, NativeFn fn, int arity)
        {
            const int len = (int)strlen(name);
            ObjString *key = intern_string(gc, name, len, hash_string(name, len));
            map_set(gc, sub, val_obj((Obj *)key), val_obj((Obj *)new_native(gc, fn, arity, key)));
        };
        add("exists", nat_exists, 1);
        add("isfile", nat_isfile, 1);
        add("isdir", nat_isdir, 1);
        for (int i = 0; i < zen_lib_path.num_functions; i++)
            add(zen_lib_path.functions[i].name, zen_lib_path.functions[i].fn, zen_lib_path.functions[i].arity);
        for (const NativeReg *f = zen_os_path_functions; f->name; f++)
            add(f->name, f->fn, f->arity);
        add("getsize", nat_getsize, 1);
        vm->module_define("path", val_obj((Obj *)sub));

        /* environ: a dict with the variables of the process as they are now; writing to it does not change them */
        ObjMap *env = new_map(gc);
#if defined(_WIN32)
        char **entry = _environ;
#elif defined(__APPLE__)
        char **entry = *_NSGetEnviron();
#else
        char **entry = environ;
#endif
        for (; entry && *entry; entry++)
            if (const char *eq = strchr(*entry, '='))
                if (eq != *entry)
                    map_set(gc, env, val_obj((Obj *)vm->make_string(*entry, (int)(eq - *entry))),
                            val_obj((Obj *)vm->make_string(eq + 1)));
        vm->module_define("environ", val_obj((Obj *)env));
#if defined(_WIN32)
        const char *const names[][2] = {{"name", "nt"}, {"sep", "\\"}, {"linesep", "\r\n"}, {"pathsep", ";"}};
#else
        const char *const names[][2] = {{"name", "posix"}, {"sep", "/"}, {"linesep", "\n"}, {"pathsep", ":"}};
#endif
        for (const auto &n : names)
            vm->module_define(n[0], val_obj((Obj *)vm->make_string(n[1])));
        vm->module_define("curdir", val_obj((Obj *)vm->make_string(".")));
    }

    static const NativeReg os_functions[] = {
        {"getcwd",  nat_getcwd,  0},
        {"chdir",   nat_chdir,   1},
        {"listdir", nat_listdir, -1, ZEN_NATIVE_GC_SAFE},
        {"mkdir",   nat_mkdir,  -1, ZEN_NATIVE_MAX(2)},
        {"makedirs", nat_makedirs, -1, ZEN_NATIVE_MAX(2)},
        {"rmdir",   nat_rmdir,   1},
        {"unlink",  nat_remove,  1},
        {"replace", nat_rename,  2},
        {"remove",  nat_remove,  1},
        {"rename",  nat_rename,  2},
        {"getenv",  nat_getenv, -1, ZEN_NATIVE_MAX(2)},
        {"exit",    nat_exit,   -1},
        {"isdir",   nat_isdir,   1},
        {"isfile",  nat_isfile,  1},
    };

    extern const NativeLib zen_lib_os = {
        "os",
        os_functions,
        (int)(sizeof(os_functions) / sizeof(os_functions[0])),
        nullptr, 0, os_init
    };

} /* namespace zen */
