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

#if defined(_WIN32)
#define _CRT_RAND_S /* rand_s, for urandom */
#endif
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
        vm->runtime_error("%s: [Errno %d] %s: '%s'", zen_os_error_class(code), code, strerror(code), path);
        return -1;
    }

    /* Windows refuses to move or remove what is open, and a File the script dropped is open until it is collected: collect,
    ** and true to try once more. A path in args stays alive. */
    static bool closed_dropped_files(VM *vm)
    {
#if defined(_WIN32)
        if (errno != EACCES && errno != ENOTEMPTY)
            return false;
        vm->collect_from_script();
        errno = 0;
        return true;
#else
        (void)vm;
        return false;
#endif
    }

    static bool path_argument(VM *vm, const char *who, Value *args, int nargs)
    {
        if (nargs >= 1 && zen_path_arg(vm, &args[0]))
        {
            zen_write_out_files(vm);
            return true;
        }
        if (nargs < 1)
            vm->runtime_error("TypeError: %s() missing required argument 'path' (pos 1)", who);
        else
            vm->runtime_error("TypeError: %s: path should be string, bytes or os.PathLike, not %s", who, zen_type_name(args[0]));
        return false;
    }

    /* getcwd() → string */
    /* n bytes from the system's own source, never from a seed: scripts make keys and tokens of them */
    static int nat_urandom(VM *vm, Value *args, int)
    {
        const int64_t n = is_int(args[0]) ? args[0].as.integer : -1;
        if (n < 0 || n > INT32_MAX / 2)
        {
            vm->runtime_error(!is_int(args[0]) ? "TypeError: '%s' object cannot be interpreted as an integer"
                              : n < 0          ? "ValueError: negative argument not allowed"
                                               : "MemoryError",
                              zen_type_name(args[0]));
            return -1;
        }
        ct::String bytes;
        char part[256];
#if !defined(_WIN32)
        FILE *source = fopen("/dev/urandom", "rb");
#endif
        for (int64_t left = n; left > 0; left -= (int64_t)sizeof part)
        {
#if defined(_WIN32)
            bool read = true;
            for (size_t i = 0; i < sizeof part; i += sizeof(unsigned))
            {
                unsigned word = 0;
                read = read && rand_s(&word) == 0;
                memcpy(part + i, &word, sizeof word);
            }
#else
            const bool read = source && fread(part, sizeof part, 1, source) == 1;
#endif
            if (!read)
            {
#if !defined(_WIN32)
                if (source)
                    fclose(source);
#endif
                vm->runtime_error("NotImplementedError: the system gives no random bytes");
                return -1;
            }
            bytes.append(part, (size_t)(left < (int64_t)sizeof part ? left : (int64_t)sizeof part));
        }
#if !defined(_WIN32)
        if (source)
            fclose(source);
#endif
        args[0] = val_obj((Obj *)vm->make_string(bytes.data(), (int)n));
        return 1;
    }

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
        const char *path = nargs == 1 && !is_nil(args[0]) ? as_cstring(args[0]) : ".";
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

    /* mkdir(path, mode=0o777) → nil */
    static int nat_mkdir(VM *vm, Value *args, int nargs)
    {
        if (!path_argument(vm, "mkdir", args, nargs))
            return -1;
        errno = 0;
        return platform_mkdir(as_cstring(args[0]), nargs >= 2 && is_int(args[1]) ? (int)args[1].as.integer : 0777) ? 0 : os_error(vm, as_cstring(args[0]));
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
        if (errno != 0)
            return os_error(vm, path);
        return platform_remove(path) || (closed_dropped_files(vm) && platform_remove(path)) ? 0 : os_error(vm, path);
    }

    /* remove(path), unlink(path) → nil; an empty folder goes too */
    static int nat_remove(VM *vm, Value *args, int nargs)
    {
        if (!path_argument(vm, "remove", args, nargs))
            return -1;
        errno = 0;
        const char *path = as_cstring(args[0]);
        return platform_remove(path) || (closed_dropped_files(vm) && platform_remove(path)) ? 0 : os_error(vm, path);
    }

    static int move_file(VM *vm, const char *who, bool (*move)(const char *, const char *), Value *args, int nargs)
    {
        if (!path_argument(vm, who, args, nargs) || !path_argument(vm, who, args + 1, nargs - 1))
            return -1;
        errno = 0;
        if (move(as_cstring(args[0]), as_cstring(args[1])) ||
            (closed_dropped_files(vm) && move(as_cstring(args[0]), as_cstring(args[1]))))
            return 0;
        const int code = errno;
        vm->runtime_error("%s: [Errno %d] %s: '%s' -> '%s'", zen_os_error_class(code), code, strerror(code),
                          as_cstring(args[0]), as_cstring(args[1]));
        return -1;
    }

    /* rename(old, new) → nil */
    static int nat_rename(VM *vm, Value *args, int nargs) { return move_file(vm, "rename", platform_rename, args, nargs); }
    /* replace(old, new): also when `new` is there */
    static int nat_replace(VM *vm, Value *args, int nargs) { return move_file(vm, "replace", platform_replace, args, nargs); }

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
        if (nargs != 1 || !zen_path_arg(vm, &args[0]))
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
        if (nargs != 1 || !zen_path_arg(vm, &args[0]))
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
        if (nargs != 1 || !zen_path_arg(vm, &args[0]))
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

    /* os.path.islink(path), lexists(path): what is there, not what a link points to */
    static int nat_islink(VM *vm, Value *args, int nargs)
    {
        if (!path_argument(vm, "islink", args, nargs))
            return -1;
        PathInfo info;
        const bool result = platform_path_info(as_cstring(args[0]), false, &info) && info.is_link;
        args[0] = val_bool(result);
        return 1;
    }

    static int nat_lexists(VM *vm, Value *args, int nargs)
    {
        if (!path_argument(vm, "lexists", args, nargs))
            return -1;
        PathInfo info;
        args[0] = val_bool(platform_path_info(as_cstring(args[0]), false, &info));
        return 1;
    }

    /* os.path.getmtime(path) → seconds since 1970, a float */
    static int nat_getmtime(VM *vm, Value *args, int nargs)
    {
        if (!path_argument(vm, "getmtime", args, nargs))
            return -1;
        PathInfo info;
        errno = 0;
        if (!platform_path_info(as_cstring(args[0]), true, &info))
            return os_error(vm, as_cstring(args[0]));
        args[0] = val_float(info.modified);
        return 1;
    }

    static const char *const kStatClass = "os.stat_result"; /* a hidden global, as kWalkClass */

    static int give_stat(VM *vm, const char *who, bool follow_links, Value *args, int nargs)
    {
        if (!path_argument(vm, who, args, nargs))
            return -1;
        PathInfo info;
        errno = 0;
        if (!platform_path_info(as_cstring(args[0]), follow_links, &info))
            return os_error(vm, as_cstring(args[0]));
        ObjInstance *result = new_instance(&vm->get_gc(), as_class(vm->get_global(vm->find_global(kStatClass))));
        result->fields[0] = val_int(info.mode);
        result->fields[1] = val_int(info.size);
        result->fields[2] = val_float(info.accessed);
        result->fields[3] = val_float(info.modified);
        result->fields[4] = val_float(info.changed);
        args[0] = val_obj((Obj *)result);
        return 1;
    }

    /* stat(path), lstat(path): st_mode, st_size, st_atime, st_mtime, st_ctime */
    static int nat_stat(VM *vm, Value *args, int nargs) { return give_stat(vm, "stat", true, args, nargs); }
    static int nat_lstat(VM *vm, Value *args, int nargs) { return give_stat(vm, "lstat", false, args, nargs); }

    static int nat_getpid(VM *, Value *args, int)
    {
        args[0] = val_int(platform_process_id());
        return 1;
    }

    static int nat_cpu_count(VM *, Value *args, int)
    {
        const int n = platform_cpu_count();
        args[0] = n ? val_int((int64_t)n) : val_nil();
        return 1;
    }

#if !defined(__EMSCRIPTEN__)
    /* system(command) → what the shell left, as the system gives it */
    static int nat_system(VM *vm, Value *args, int nargs)
    {
        if (nargs != 1 || !is_string(args[0]))
        {
            vm->runtime_error("TypeError: system() takes a command, a str");
            return -1;
        }
        fflush(stdout); /* not every stream: another thread of the host may hold one, waiting for input */
        zen_write_out_files(vm);
        args[0] = val_int(system(as_cstring(args[0])));
        return 1;
    }
#endif

    /* ---- os.scandir ---- */

    static const char *const kScanClass = "os.scandir", *const kEntryClass = "os.DirEntry"; /* hidden globals */

    static ct::String entry_path(Value *args)
    {
        const ObjInstance *self = as_instance(args[-1]);
        ct::String path;
        if (is_string(self->fields[1])) /* a script can write to it */
            path += as_cstring(self->fields[1]);
        return path;
    }
    static int entry_is_dir(VM *, Value *args, int)
    {
        args[0] = val_bool(platform_path_kind(entry_path(args).c_str()) == PATH_DIR);
        return 1;
    }
    static int entry_is_file(VM *, Value *args, int)
    {
        args[0] = val_bool(platform_path_kind(entry_path(args).c_str()) == PATH_FILE);
        return 1;
    }
    static int entry_is_symlink(VM *, Value *args, int)
    {
        PathInfo info;
        args[0] = val_bool(platform_path_info(entry_path(args).c_str(), false, &info) && info.is_link);
        return 1;
    }
    static int entry_stat(VM *vm, Value *args, int)
    {
        args[0] = as_instance(args[-1])->fields[1];
        return nat_stat(vm, args, 1);
    }
    static int entry_fspath(VM *, Value *args, int)
    {
        args[0] = as_instance(args[-1])->fields[1];
        return 1;
    }

    static int scan_self(VM *, Value *args, int)
    {
        args[0] = args[-1];
        return 1;
    }
    static int scan_next(VM *vm, Value *args, int)
    {
        const Value left = as_instance(args[-1])->fields[0];
        if (!is_array(left) || arr_count(as_array(left)) == 0)
        {
            vm->runtime_error("StopIteration");
            return -1;
        }
        args[0] = array_pop(as_array(left));
        return 1;
    }
    static int scan_close(VM *, Value *args, int)
    {
        as_instance(args[-1])->fields[0] = val_nil();
        args[0] = val_bool(false);
        return 1;
    }

    /* scandir(path="."): the entries of a folder, each with name, path, is_dir(), is_file(), is_symlink() and stat() */
    static int nat_scandir(VM *vm, Value *args, int nargs)
    {
        GC *gc = &vm->get_gc();
        if (nargs == 0 || is_nil(args[0]))
            args[0] = val_obj((Obj *)vm->make_string("."));
        if (!path_argument(vm, "scandir", args, 1))
            return -1;
        const char *folder = as_cstring(args[0]);
        errno = 0;
        PlatformDir dir(folder);
        if (!dir.is_open())
            return os_error(vm, folder);
        ObjClass *entry_class = as_class(vm->get_global(vm->find_global(kEntryClass)));
        ObjArray *all = new_array(gc);
        ObjInstance *scan = new_instance(gc, as_class(vm->get_global(vm->find_global(kScanClass))));
        scan->fields[0] = val_obj((Obj *)all);
        const size_t n = strlen(folder);
        while (const char *name = dir.next())
        {
            ct::String path;
            path.append(folder, n);
            if (n > 0 && folder[n - 1] != '/')
                path += '/';
            path += name;
            ObjInstance *entry = new_instance(gc, entry_class);
            entry->fields[0] = val_obj((Obj *)vm->make_string(name));
            entry->fields[1] = val_obj((Obj *)vm->make_string(path.c_str(), (int)path.size()));
            array_push(gc, all, val_obj((Obj *)entry));
        }
        for (int32_t i = 0, k = arr_count(all) - 1; i < k; i++, k--) /* scan_next takes them from the end */
        {
            const Value v = all->data[i];
            all->data[i] = all->data[k];
            all->data[k] = v;
        }
        args[0] = val_obj((Obj *)scan);
        return 1;
    }

    /* fspath(path): the string of a str or of an object with __fspath__ */
    static int nat_fspath(VM *vm, Value *args, int nargs)
    {
        if (nargs == 1 && zen_path_arg(vm, &args[0]))
            return 1;
        if (!vm->had_error())
            vm->runtime_error("TypeError: expected str, bytes or os.PathLike object, not %s", nargs ? zen_type_name(args[0]) : "nothing");
        return -1;
    }

    /* ---- os.walk ---- */

    static const char *const kWalkClass = "os.walk"; /* a hidden global: one class per VM */
    enum { kWalkTodo, kWalkLast, kWalkFollow }; /* the folders still to read, the last item, followlinks */

    static bool is_link(const char *path)
    {
        PathInfo info;
        return platform_path_info(path, false, &info) && info.is_link;
    }

    /* The folders named in the last item come next (the script may have changed that list to skip some), then the item of
    ** the first folder waiting. False at the end. The collector is paused. */
    static bool walk_step(VM *vm, ObjInstance *self, bool backwards)
    {
        GC *gc = &vm->get_gc();
        if (!is_array(self->fields[kWalkTodo])) /* a script can write to it, and to what is in it */
            return false;
        ObjArray *todo = as_array(self->fields[kWalkTodo]);
        const Value last = self->fields[kWalkLast];
        if (is_array(last) && arr_count(as_array(last)) == 3 && is_string(as_array(last)->data[0]) &&
            is_array(as_array(last)->data[1]))
        {
            const char *root = as_cstring(as_array(last)->data[0]);
            const ObjArray *names = as_array(as_array(last)->data[1]);
            const int32_t n = arr_count(names);
            for (int32_t i = 0; i < n; i++)
            {
                const Value name = names->data[backwards ? i : n - 1 - i];
                if (!is_string(name))
                    continue;
                ct::String path;
                path += root;
                if (path.size() == 0 || path[path.size() - 1] != '/')
                    path += '/';
                path += as_cstring(name);
                if (is_truthy(self->fields[kWalkFollow]) || !is_link(path.c_str()))
                    array_push(gc, todo, val_obj((Obj *)vm->make_string(path.c_str(), (int)path.size())));
            }
        }
        self->fields[kWalkLast] = val_nil();
        while (arr_count(todo) > 0)
        {
            const Value at = array_pop(todo);
            if (!is_string(at))
                continue;
            PlatformDir dir(as_cstring(at));
            if (!dir.is_open())
                continue; /* as CPython without onerror: a folder that cannot be read is left out */
            ObjArray *item = new_tuple(gc, 3), *dirs = new_array(gc), *files = new_array(gc);
            ct::String path;
            while (const char *name = dir.next())
            {
                path.clear();
                path += as_cstring(at);
                path += '/';
                path += name;
                array_push(gc, platform_path_kind(path.c_str()) == PATH_DIR ? dirs : files,
                           val_obj((Obj *)vm->make_string(name)));
            }
            array_push(gc, item, at);
            array_push(gc, item, val_obj((Obj *)dirs));
            array_push(gc, item, val_obj((Obj *)files));
            self->fields[kWalkLast] = val_obj((Obj *)item);
            gc_write_barrier(gc, (Obj *)self, (Obj *)item);
            return true;
        }
        return false;
    }

    static int walk_iter(VM *, Value *args, int)
    {
        args[0] = args[-1];
        return 1;
    }

    static int walk_next(VM *vm, Value *args, int)
    {
        ObjInstance *self = as_instance(args[-1]);
        if (!walk_step(vm, self, false))
        {
            vm->runtime_error("StopIteration");
            return -1;
        }
        args[0] = self->fields[kWalkLast];
        return 1;
    }

    /* walk(top, topdown=True, onerror=None, followlinks=False): each folder below top as (path, folders, files) */
    static int nat_walk(VM *vm, Value *args, int nargs)
    {
        if (!path_argument(vm, "walk", args, nargs))
            return -1;
        if (nargs >= 3 && !is_nil(args[2]))
        {
            vm->runtime_error("TypeError: walk() does not take onerror in zenpy");
            return -1;
        }
        GC *gc = &vm->get_gc();
        ObjInstance *self = new_instance(gc, as_class(vm->get_global(vm->find_global(kWalkClass))));
        ObjArray *todo = new_array(gc);
        array_push(gc, todo, args[0]);
        self->fields[kWalkTodo] = val_obj((Obj *)todo);
        self->fields[kWalkLast] = val_nil();
        self->fields[kWalkFollow] = val_bool(nargs >= 4 && is_truthy(args[3]));
        if (nargs >= 2 && !is_truthy(args[1]))
        {
            /* from the bottom up: the same walk with every list of folders read from its end, turned round */
            ObjArray *all = new_array(gc);
            while (walk_step(vm, self, true))
                array_push(gc, all, self->fields[kWalkLast]);
            for (int32_t i = 0, k = arr_count(all) - 1; i < k; i++, k--)
            {
                const Value v = all->data[i];
                all->data[i] = all->data[k];
                all->data[k] = v;
            }
            return vm->iter_of(val_obj((Obj *)all), &args[0]) ? 1 : -1;
        }
        args[0] = val_obj((Obj *)self);
        return 1;
    }

    /* os.path: exists, isfile and isdir of this module, and what the path module has (join,
    ** dirname, basename, splitext, ext, stem, isabs, norm), with Python's versions over them. Built when `import os` fills the
    ** module map; opened as plain globals there is no map to put it in. */
    static void os_init(VM *vm)
    {
        if (vm->find_global(kWalkClass) < 0)
        {
            ObjClass *klass = vm->def_class("walk")
                                  .field("__todo")
                                  .field("__last")
                                  .field("__follow")
                                  .constructable(false)
                                  .method("__iter__", walk_iter, 0)
                                  .method("__next__", walk_next, 0)
                                  .end(false);
            vm->def_global(kWalkClass, val_obj((Obj *)klass));
        }
        if (vm->find_global(kStatClass) < 0)
        {
            ObjClass *klass = vm->def_class("stat_result")
                                  .field("st_mode")
                                  .field("st_size")
                                  .field("st_atime")
                                  .field("st_mtime")
                                  .field("st_ctime")
                                  .constructable(false)
                                  .end(false);
            vm->def_global(kStatClass, val_obj((Obj *)klass));
        }
        if (vm->find_global(kScanClass) < 0)
        {
            ObjClass *entry = vm->def_class("DirEntry")
                                  .field("name")
                                  .field("path")
                                  .constructable(false)
                                  .method("is_dir", entry_is_dir, 0)
                                  .method("is_file", entry_is_file, 0)
                                  .method("is_symlink", entry_is_symlink, 0)
                                  .method("stat", entry_stat, 0)
                                  .method("__fspath__", entry_fspath, 0)
                                  .end(false);
            vm->def_global(kEntryClass, val_obj((Obj *)entry));
            ObjClass *scan = vm->def_class("ScandirIterator")
                                 .field("__left")
                                 .constructable(false)
                                 .method("__iter__", scan_self, 0)
                                 .method("__next__", scan_next, 0)
                                 .method("__enter__", scan_self, 0)
                                 .method("__exit__", scan_close, 3)
                                 .method("close", scan_close, 0)
                                 .end(false);
            vm->def_global(kScanClass, val_obj((Obj *)scan));
        }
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
        add("getmtime", nat_getmtime, 1);
        add("islink", nat_islink, 1);
        add("lexists", nat_lexists, 1);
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
        const char *const names[][2] = {{"name", "nt"}, {"sep", "\\"}, {"linesep", "\r\n"}, {"pathsep", ";"}, {"devnull", "nul"}};
#else
        const char *const names[][2] = {{"name", "posix"}, {"sep", "/"}, {"linesep", "\n"}, {"pathsep", ":"}, {"devnull", "/dev/null"}};
#endif
        for (const auto &n : names)
            vm->module_define(n[0], val_obj((Obj *)vm->make_string(n[1])));
        vm->module_define("curdir", val_obj((Obj *)vm->make_string(".")));
        vm->module_define("pardir", val_obj((Obj *)vm->make_string("..")));
        map_set(gc, sub, val_obj((Obj *)vm->make_string("sep")), val_obj((Obj *)vm->make_string(names[1][1])));
    }

    static const NativeReg os_functions[] = {
        {"getcwd",  nat_getcwd,  0},
        {"urandom", nat_urandom, 1},
        {"chdir",   nat_chdir,   1},
        {"listdir", nat_listdir, -1, ZEN_NATIVE_GC_SAFE},
        {"mkdir",   nat_mkdir,  -1, ZEN_NATIVE_MAX(2)},
        {"makedirs", nat_makedirs, -1, ZEN_NATIVE_MAX(2)},
        {"walk",    nat_walk,   -1, ZEN_NATIVE_MAX(4)},
        {"rmdir",   nat_rmdir,   1},
        {"unlink",  nat_remove,  1},
        {"replace", nat_replace, 2},
        {"remove",  nat_remove,  1},
        {"rename",  nat_rename,  2},
        {"getenv",  nat_getenv, -1, ZEN_NATIVE_MAX(2)},
        {"stat",    nat_stat,    1},
        {"lstat",   nat_lstat,   1},
        {"getpid",  nat_getpid,  0},
        {"cpu_count", nat_cpu_count, 0},
#if !defined(__EMSCRIPTEN__)
        {"system",  nat_system,  1},
#endif
        {"scandir", nat_scandir, -1, ZEN_NATIVE_MAX(1)},
        {"fspath",  nat_fspath,  1},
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
