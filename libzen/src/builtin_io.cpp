/* =========================================================
** builtin_io.cpp — io module for Zen
**
** All I/O goes through ZenIO callbacks (vm->callbacks().io).
** Embedders (SDL, WASM, etc.) can replace open/read/write/close.
**
** File: see builtin_file.cpp.
**
** Module-level helpers:
**   io.read(path)            → string
**   io.write(path, text)     → nil
**   io.append(path, text)    → nil
**   io.readbytes(path)       → Uint8Array
**   io.writebytes(path, buf) → nil
**   io.exists(path)          → bool
**   io.size(path)            → int
**   io.readlines(path)       → list of strings
** ========================================================= */

#include "module.h"
#include "vm.h"
#include "memory.h"
#include "text_internal.h"
#include <cstdio>
#include <cstring>
#include <cstdlib>

namespace zen
{
    /* ============================================================
    ** Module-level convenience functions (all use ZenIO callbacks)
    ** ============================================================ */

    /* io.read(path) → string */
    static int nat_read(VM *vm, Value *args, int nargs)
    {
        if (nargs != 1 || !is_string(args[0]))
        { vm->runtime_error("io.read: expected string path"); return -1; }
        const ZenCallbacks &cb = vm->callbacks();
        ZenFile f = cb.io.open(as_cstring(args[0]), "rb", cb.userdata);
        if (!f) { vm->runtime_error("FileNotFoundError: io.read: cannot open '%s'", as_cstring(args[0])); return -1; }
        long n = 0;
        char *buf = read_to_end(cb, f, -1, 100L * 1024 * 1024, &n);
        cb.io.close(f, cb.userdata);
        if (!buf) { vm->runtime_error(n == -1 ? "OSError: io.read: cannot read it (a directory, or over 100 MB)" : n == -2 ? "MemoryError: io.read: out of memory" : "OSError: io.read: cannot read it (a directory?)"); return -1; }
        ObjString *s = create_string(&vm->get_gc(), buf, (int)n);
        free(buf);
        args[0] = val_obj((Obj *)s);
        return 1;
    }

    /* io.write(path, text) → nil */
    static int nat_write(VM *vm, Value *args, int nargs)
    {
        if (nargs != 2 || !is_string(args[0]) || !is_string(args[1]))
        { vm->runtime_error("io.write: expected (string, string)"); return -1; }
        const ZenCallbacks &cb = vm->callbacks();
        ZenFile f = cb.io.open(as_cstring(args[0]), "wb", cb.userdata);
        if (!f) { vm->runtime_error("OSError: io.write: cannot open '%s'", as_cstring(args[0])); return -1; }
        ObjString *data = as_string(args[1]);
        cb.io.write(f, data->chars, (long)data->length, cb.userdata);
        cb.io.close(f, cb.userdata);
        return 0;
    }

    /* io.append(path, text) → nil */
    static int nat_append(VM *vm, Value *args, int nargs)
    {
        if (nargs != 2 || !is_string(args[0]) || !is_string(args[1]))
        { vm->runtime_error("io.append: expected (string, string)"); return -1; }
        const ZenCallbacks &cb = vm->callbacks();
        ZenFile f = cb.io.open(as_cstring(args[0]), "ab", cb.userdata);
        if (!f) { vm->runtime_error("OSError: io.append: cannot open '%s'", as_cstring(args[0])); return -1; }
        ObjString *data = as_string(args[1]);
        cb.io.write(f, data->chars, (long)data->length, cb.userdata);
        cb.io.close(f, cb.userdata);
        return 0;
    }

    /* io.readbytes(path) → Uint8Array */
    static int nat_readbytes(VM *vm, Value *args, int nargs)
    {
        if (nargs != 1 || !is_string(args[0]))
        { vm->runtime_error("io.readbytes: expected string path"); return -1; }
        const ZenCallbacks &cb = vm->callbacks();
        ZenFile f = cb.io.open(as_cstring(args[0]), "rb", cb.userdata);
        if (!f) { vm->runtime_error("FileNotFoundError: io.readbytes: cannot open '%s'", as_cstring(args[0])); return -1; }
        long n = 0;
        char *raw = read_to_end(cb, f, -1, 100L * 1024 * 1024, &n);
        cb.io.close(f, cb.userdata);
        if (!raw) { vm->runtime_error(n == -1 ? "OSError: io.readbytes: cannot read it (a directory, or over 100 MB)" : n == -2 ? "MemoryError: io.readbytes: out of memory" : "OSError: io.readbytes: cannot read it (a directory?)"); return -1; }
        ObjBuffer *buf = new_buffer(&vm->get_gc(), BUF_UINT8, (int32_t)n);
        memcpy(buf->data, raw, (size_t)n);
        free(raw);
        args[0] = val_obj((Obj *)buf);
        return 1;
    }

    /* io.writebytes(path, buffer) → nil */
    static int nat_writebytes(VM *vm, Value *args, int nargs)
    {
        if (nargs != 2 || !is_string(args[0]) || !is_buffer(args[1]))
        { vm->runtime_error("io.writebytes: expected (string, buffer)"); return -1; }
        const ZenCallbacks &cb = vm->callbacks();
        ZenFile f = cb.io.open(as_cstring(args[0]), "wb", cb.userdata);
        if (!f) { vm->runtime_error("OSError: io.writebytes: cannot open '%s'", as_cstring(args[0])); return -1; }
        ObjBuffer *buf = as_buffer(args[1]);
        int elem_sz = buffer_elem_size[buf->btype];
        cb.io.write(f, buf->data, (long)(buf->count * elem_sz), cb.userdata);
        cb.io.close(f, cb.userdata);
        return 0;
    }

    /* io.exists(path) → bool */
    static int nat_exists(VM *vm, Value *args, int nargs)
    {
        if (nargs != 1 || !is_string(args[0]))
        { vm->runtime_error("io.exists: expected string path"); return -1; }
        const ZenCallbacks &cb = vm->callbacks();
        args[0] = val_bool(cb.io.exists(as_cstring(args[0]), cb.userdata) != 0);
        return 1;
    }

    /* io.size(path) → int */
    static int nat_size(VM *vm, Value *args, int nargs)
    {
        if (nargs != 1 || !is_string(args[0]))
        { vm->runtime_error("io.size: expected string path"); return -1; }
        const ZenCallbacks &cb = vm->callbacks();
        ZenFile f = cb.io.open(as_cstring(args[0]), "rb", cb.userdata);
        if (!f) { vm->runtime_error("FileNotFoundError: io.size: cannot open '%s'", as_cstring(args[0])); return -1; }
        const int64_t sz = cb.io.seek(f, 0, 2, cb.userdata);
        cb.io.close(f, cb.userdata);
        args[0] = val_int(sz);
        return 1;
    }

    /* io.readlines(path) → list of strings */
    static int nat_readlines(VM *vm, Value *args, int nargs)
    {
        if (nargs != 1 || !is_string(args[0]))
        { vm->runtime_error("io.readlines: expected string path"); return -1; }
        const ZenCallbacks &cb = vm->callbacks();
        ZenFile f = cb.io.open(as_cstring(args[0]), "rb", cb.userdata);
        if (!f) { vm->runtime_error("FileNotFoundError: io.readlines: cannot open '%s'", as_cstring(args[0])); return -1; }
        long n = 0;
        char *raw = read_to_end(cb, f, -1, 100L * 1024 * 1024, &n);
        cb.io.close(f, cb.userdata);
        if (!raw) { vm->runtime_error(n == -1 ? "OSError: io.readlines: cannot read it (a directory, or over 100 MB)" : n == -2 ? "MemoryError: io.readlines: out of memory" : "OSError: io.readlines: cannot read it (a directory?)"); return -1; }

        /* GC_SAFE: the collector stays live in here. The array is rooted
        ** through the args window (marked fiber stack); each line gets one
        ** reusable root slot for the gap between make_string and the store —
        ** array_push can allocate while growing, before the line is inside. */
        GC *gc = &vm->get_gc();
        ObjArray *arr = new_array(gc);
        args[0] = val_obj((Obj *)arr);
        Value *line_root = vm->root(val_nil());
        if (!line_root) { free(raw); return -1; }
        const char *p = raw;
        const char *e = raw + n;
        while (p < e)
        {
            const char *nl = (const char *)memchr(p, '\n', (size_t)(e - p));
            if (!nl) nl = e;
            int len = (int)(nl - p);
            if (len > 0 && p[len - 1] == '\r') len--;
            /* Unique lines: interning would grow the table with entries
            ** nothing ever looks up again. create_string skips it. */
            *line_root = val_obj((Obj *)create_string(gc, p, len));
            array_push(gc, arr, *line_root);
            p = nl + 1;
        }
        free(raw);
        return 1;
    }

    /* ---- Module registration ---- */

    static const NativeReg io_functions[] = {
        {"read",       nat_read,       1},
        {"write",      nat_write,      2},
        {"append",     nat_append,     2},
        {"readbytes",  nat_readbytes,  1},
        {"writebytes", nat_writebytes, 2},
        {"exists",     nat_exists,     1},
        {"size",       nat_size,       1},
        {"readlines",  nat_readlines,  1, ZEN_NATIVE_GC_SAFE},
        {"open",       zen_open_file, -1},
    };

    /* io.File: a class of the module's own, the same one open() gives (builtin_file.cpp) */
    static void io_lib_init(VM *vm)
    {
        zen_define_file_class(vm);
    }

    extern const NativeLib zen_lib_io = {
        "io",
        io_functions,
        (int)(sizeof(io_functions) / sizeof(io_functions[0])),
        nullptr, 0,
        io_lib_init
    };

} /* namespace zen */
