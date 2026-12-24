/* =========================================================
** builtin_os.cpp — os module for Zen
**
** OS interaction: getcwd, listdir, mkdir, remove, rename,
**                 getenv, setenv, exit, system, clock.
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
#include <cstdio>
#include <cstdlib>
#include <cstring>

namespace zen
{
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
        if (nargs != 1 || !is_string(args[0]))
        {
            vm->runtime_error("os.chdir: expected string path");
            return -1;
        }
        if (!platform_chdir(safe_string_chars(args[0])))
        {
            vm->runtime_error("FileNotFoundError: os.chdir: cannot change to '%s'", safe_string_chars(args[0]));
            return -1;
        }
        return 0;
    }

    /* listdir(path) → list of strings */
    static int nat_listdir(VM *vm, Value *args, int nargs)
    {
        if (nargs > 1 || (nargs == 1 && !is_string(args[0])))
        {
            vm->runtime_error("TypeError: os.listdir: expected string path");
            return -1;
        }
        const char *path = nargs == 1 ? as_cstring(args[0]) : ".";
        PlatformDir dir(path);
        if (!dir.is_open())
        {
            vm->runtime_error("FileNotFoundError: os.listdir: cannot open '%s'", path);
            return -1;
        }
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
        if (nargs != 1 || !is_string(args[0]))
        {
            vm->runtime_error("os.mkdir: expected string path");
            return -1;
        }
        const char *path = safe_string_chars(args[0]);
        if (!platform_mkdir(path))
        {
            vm->runtime_error("OSError: os.mkdir: cannot create '%s'", path);
            return -1;
        }
        return 0;
    }

    /* remove(path) → nil */
    static int nat_remove(VM *vm, Value *args, int nargs)
    {
        if (nargs != 1 || !is_string(args[0]))
        {
            vm->runtime_error("os.remove: expected string path");
            return -1;
        }
        const char *path = as_cstring(args[0]);
        if (!platform_remove(path))
        {
            vm->runtime_error("OSError: os.remove: cannot remove '%s'", path);
            return -1;
        }
        return 0;
    }

    /* rename(old, new) → nil */
    static int nat_rename(VM *vm, Value *args, int nargs)
    {
        if (nargs != 2 || !is_string(args[0]) || !is_string(args[1]))
        {
            vm->runtime_error("os.rename: expected (string old, string new)");
            return -1;
        }
        if (!platform_rename(as_cstring(args[0]), as_cstring(args[1])))
        {
            vm->runtime_error("os.rename: failed");
            return -1;
        }
        return 0;
    }

    /* getenv(name) → string or nil */
    static int nat_getenv(VM *vm, Value *args, int nargs)
    {
        if (nargs != 1 || !is_string(args[0]))
        {
            if (nargs != 1)
                vm->runtime_error("TypeError: os.getenv() takes only the name (it returns None when unset); "
                                  "use os.getenv(name) or default");
            else
                vm->runtime_error("TypeError: os.getenv() name must be a string, not '%s'", zen_type_name(args[0]));
            return -1;
        }
        const char *val = getenv(as_cstring(args[0]));
        if (!val)
        {
            args[0] = val_nil();
        }
        else
        {
            args[0] = val_obj((Obj *)vm->make_string(val));
        }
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
            vm->runtime_error("os.isdir: expected string path");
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
            vm->runtime_error("os.isfile: expected string path");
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
            vm->runtime_error("os.path.exists: expected string path");
            return -1;
        }
        const bool result = platform_path_kind(as_cstring(args[0])) != PATH_NONE;
        args[0] = val_bool(result);
        return 1;
    }

    /* os.path: exists, isfile and isdir of this module, and what the path module has (join,
    ** dirname, basename, splitext, ext, stem, isabs, norm). Built when `import os` fills the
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
        vm->module_define("path", val_obj((Obj *)sub));
    }

    static const NativeReg os_functions[] = {
        {"getcwd",  nat_getcwd,  0},
        {"chdir",   nat_chdir,   1},
        {"listdir", nat_listdir, 1, ZEN_NATIVE_GC_SAFE},
        {"mkdir",   nat_mkdir,   1},
        {"remove",  nat_remove,  1},
        {"rename",  nat_rename,  2},
        {"getenv",  nat_getenv,  1},
        {"exit",    nat_exit,   -1},
        {"isdir",   nat_isdir,   1},
        {"isfile",  nat_isfile,  1},
        {nullptr, nullptr, 0}
    };

    extern const NativeLib zen_lib_os = {
        "os",
        os_functions,
        10,
        nullptr, 0, os_init
    };

} /* namespace zen */
