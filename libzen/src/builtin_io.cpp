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
**
** io.StringIO: a text file in memory; positions count bytes, as len() does.
** ========================================================= */

#include "module.h"
#include "vm.h"
#include "memory.h"
#include "native_args.h"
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

    namespace
    {
        struct TextStream
        {
            ct::String text;
            size_t pos = 0;
            bool closed = false;
        };

        void sio_dtor(VM *, void *data) { delete (TextStream *)data; }

        /* The open stream behind self, or null with the error set; `least` to `most` arguments. */
        TextStream *stream(VM *vm, Value *args, int nargs, const char *shown, int least, int most)
        {
            if (!native_count(vm, shown, nargs, least, most))
                return nullptr;
            TextStream *s = zen_instance_data<TextStream>(args[-1]);
            if (s && !s->closed)
                return s;
            vm->runtime_error(s ? "ValueError: I/O operation on closed file"
                                : "ValueError: StringIO.__init__() was not called");
            return nullptr;
        }

        /* StringIO(initial_value="", newline="\n"): `newline` is taken and changes nothing */
        int sio_init(VM *vm, Value *args, int nargs)
        {
            static const NativeSignature sig = {"StringIO", {"initial_value", "newline"}, 2, 0, ARGS_C, 0};
            Value v[2];
            bool given[2];
            if (!native_bind(vm, sig, args, nargs, v, given))
                return -1;
            if (given[0] && !is_nil(v[0]) && !is_string(v[0]))
            {
                vm->runtime_error("TypeError: initial_value must be str or None, not %s", zen_type_name(v[0]));
                return -1;
            }
            ObjInstance *self = as_instance(args[-1]);
            if (!self->native_data)
                self->native_data = new TextStream();
            TextStream *s = (TextStream *)self->native_data;
            s->text.clear();
            if (given[0] && is_string(v[0]))
                s->text.append(as_string(v[0])->chars, (size_t)as_string(v[0])->length);
            s->pos = 0;
            s->closed = false;
            return 0;
        }

        bool sio_put(VM *vm, TextStream *s, Value v)
        {
            if (!is_string(v))
            {
                vm->runtime_error("TypeError: string argument expected, got '%s'", zen_type_name(v));
                return false;
            }
            const char *p = as_string(v)->chars;
            const size_t n = (size_t)as_string(v)->length, size = s->text.size();
            if (n > (size_t)INT32_MAX - (s->pos > size ? s->pos : size))
            {
                vm->runtime_error("MemoryError: StringIO: more than 2 GB of text");
                return false;
            }
            if (s->pos == size)
                s->text.append(p, n);
            else if (n)
            {
                if (s->pos + n > size) /* a seek() past the end leaves a gap of NULs, as in CPython */
                    s->text.resize(s->pos + n);
                memcpy(s->text.data() + s->pos, p, n);
            }
            s->pos += n;
            return true;
        }

        int sio_write(VM *vm, Value *args, int nargs)
        {
            TextStream *s = stream(vm, args, nargs, "StringIO.write", 1, 1);
            if (!s || !sio_put(vm, s, args[0]))
                return -1;
            args[0] = val_int(as_string(args[0])->length);
            return 1;
        }

        int sio_writelines(VM *vm, Value *args, int nargs)
        {
            if (!stream(vm, args, nargs, "StringIO.writelines", 1, 1))
                return -1;
            Value pos = val_int(0), item;
            for (;;)
            {
                const int step = vm->iter_step(&args[0], &pos, &item);
                if (step < 0 || vm->had_error())
                    return -1;
                if (step == 0)
                    return 0;
                if (step == 2)
                    continue;
                TextStream *s = stream(vm, args, 1, "StringIO.writelines", 1, 1); /* the iterable may have closed it */
                if (!s || !sio_put(vm, s, item))
                    return -1;
            }
        }

        int sio_getvalue(VM *vm, Value *args, int nargs)
        {
            TextStream *s = stream(vm, args, nargs, "StringIO.getvalue", 0, 0);
            if (!s)
                return -1;
            args[0] = val_obj((Obj *)vm->make_string(s->text.data(), (int)s->text.size()));
            return 1;
        }

        /* The size argument of read() and readline(): None and a negative one are "all"; false with the TypeError set. */
        bool sio_size(VM *vm, Value *args, int nargs, size_t *want)
        {
            *want = SIZE_MAX;
            if (nargs == 0 || is_nil(args[0]))
                return true;
            int64_t n;
            if (!native_int(vm, args[0], &n))
                return false;
            if (n >= 0)
                *want = (size_t)n;
            return true;
        }

        Value sio_take(VM *vm, TextStream *s, size_t n)
        {
            const size_t left = s->pos < s->text.size() ? s->text.size() - s->pos : 0;
            if (n > left)
                n = left;
            const Value out = val_obj((Obj *)vm->make_string(s->text.data() + (n ? s->pos : 0), (int)n));
            s->pos += n;
            return out;
        }

        /* The length of the line at the position, its "\n" included; 0 at the end. */
        size_t sio_line(const TextStream *s)
        {
            if (s->pos >= s->text.size())
                return 0;
            const char *p = s->text.data() + s->pos;
            const size_t left = s->text.size() - s->pos;
            const char *nl = (const char *)memchr(p, '\n', left);
            return nl ? (size_t)(nl - p) + 1 : left;
        }

        int sio_read(VM *vm, Value *args, int nargs)
        {
            TextStream *s = stream(vm, args, nargs, "StringIO.read", 0, 1);
            size_t want;
            if (!s || !sio_size(vm, args, nargs, &want))
                return -1;
            args[0] = sio_take(vm, s, want);
            return 1;
        }

        int sio_readline(VM *vm, Value *args, int nargs)
        {
            TextStream *s = stream(vm, args, nargs, "StringIO.readline", 0, 1);
            size_t want;
            if (!s || !sio_size(vm, args, nargs, &want))
                return -1;
            const size_t line = sio_line(s);
            args[0] = sio_take(vm, s, line < want ? line : want);
            return 1;
        }

        int sio_readlines(VM *vm, Value *args, int nargs)
        {
            TextStream *s = stream(vm, args, nargs, "StringIO.readlines", 0, 1);
            size_t want;
            if (!s || !sio_size(vm, args, nargs, &want))
                return -1;
            GC *gc = &vm->get_gc();
            gc_pause(gc);
            ObjArray *lines = new_array(gc);
            size_t taken = 0;
            while (const size_t n = sio_line(s))
            {
                array_push(gc, lines, sio_take(vm, s, n));
                taken += n;
                if (want && taken >= want) /* the hint: whole lines until that many are read */
                    break;
            }
            gc_resume(gc);
            args[0] = val_obj((Obj *)lines);
            return 1;
        }

        int sio_self(VM *vm, Value *args, int nargs)
        {
            if (!stream(vm, args, nargs, "StringIO.__iter__", 0, 0))
                return -1;
            args[0] = args[-1];
            return 1;
        }

        int sio_next(VM *vm, Value *args, int nargs)
        {
            TextStream *s = stream(vm, args, nargs, "StringIO.__next__", 0, 0);
            if (!s)
                return -1;
            const size_t n = sio_line(s);
            if (!n)
            {
                vm->runtime_error("StopIteration");
                return -1;
            }
            args[0] = sio_take(vm, s, n);
            return 1;
        }

        int sio_tell(VM *vm, Value *args, int nargs)
        {
            TextStream *s = stream(vm, args, nargs, "StringIO.tell", 0, 0);
            if (!s)
                return -1;
            args[0] = val_int((int64_t)s->pos);
            return 1;
        }

        int sio_seek(VM *vm, Value *args, int nargs)
        {
            TextStream *s = stream(vm, args, nargs, "StringIO.seek", 1, 2);
            int64_t to, whence = 0;
            if (!s || !native_int(vm, args[0], &to) || (nargs == 2 && !native_int(vm, args[1], &whence)))
                return -1;
            if (whence < 0 || whence > 2)
                vm->runtime_error("ValueError: Invalid whence (%lld, should be 0, 1 or 2)", (long long)whence);
            else if (whence && to)
                vm->runtime_error("OSError: Can't do nonzero cur-relative seeks");
            else if (to < 0 || to > INT32_MAX)
                vm->runtime_error("ValueError: Negative seek position %lld", (long long)to);
            else
            {
                s->pos = whence == 0 ? (size_t)to : whence == 1 ? s->pos : s->text.size();
                args[0] = val_int((int64_t)s->pos);
                return 1;
            }
            return -1;
        }

        int sio_truncate(VM *vm, Value *args, int nargs)
        {
            TextStream *s = stream(vm, args, nargs, "StringIO.truncate", 0, 1);
            if (!s)
                return -1;
            int64_t n = (int64_t)s->pos;
            if (nargs == 1 && !is_nil(args[0]) && !native_int(vm, args[0], &n))
                return -1;
            if (n < 0)
            {
                vm->runtime_error("ValueError: Negative size value %lld", (long long)n);
                return -1;
            }
            if ((uint64_t)n < s->text.size())
                s->text.resize((size_t)n);
            args[0] = val_int(n);
            return 1;
        }

        int sio_flush(VM *vm, Value *args, int nargs)
        {
            return stream(vm, args, nargs, "StringIO.flush", 0, 0) ? 0 : -1;
        }

        int sio_yes(VM *vm, Value *args, int nargs)
        {
            if (!stream(vm, args, nargs, "StringIO.readable", 0, 0))
                return -1;
            args[0] = val_bool(true);
            return 1;
        }

        int sio_close(VM *, Value *args, int)
        {
            if (TextStream *s = zen_instance_data<TextStream>(args[-1]))
            {
                s->closed = true;
                s->text = ct::String();
            }
            return 0;
        }

        int sio_closed(VM *, Value *args, int)
        {
            const TextStream *s = zen_instance_data<TextStream>(args[-1]);
            args[0] = val_bool(!s || s->closed);
            return 1;
        }

        const char *const kStateName = "io.__state__";
    } /* namespace */

    /* io.File is the class open() gives (builtin_file.cpp); StringIO is this module's own */
    static void io_lib_init(VM *vm)
    {
        if (vm->find_global("File") < 0)
            zen_define_file_class(vm);
        int at = vm->find_global(kStateName);
        if (at < 0)
        {
            ObjClass *k = vm->def_class("StringIO")
                              .dtor(sio_dtor)
                              .method("__init__",   sio_init,      -1)
                              .method("write",      sio_write,     -1)
                              .method("writelines", sio_writelines, -1, ZEN_NATIVE_GC_SAFE)
                              .method("getvalue",   sio_getvalue,  -1)
                              .method("read",       sio_read,      -1)
                              .method("readline",   sio_readline,  -1)
                              .method("readlines",  sio_readlines, -1)
                              .method("seek",       sio_seek,      -1)
                              .method("tell",       sio_tell,      -1)
                              .method("truncate",   sio_truncate,  -1)
                              .method("flush",      sio_flush,     -1)
                              .method("readable",   sio_yes,       -1)
                              .method("writable",   sio_yes,       -1)
                              .method("seekable",   sio_yes,       -1)
                              .method("close",      sio_close,     -1)
                              .method("__iter__",   sio_self,      -1)
                              .method("__next__",   sio_next,      -1)
                              .method("__enter__",  sio_self,      -1)
                              .method("__exit__",   sio_close,     -1)
                              .property("closed",   sio_closed)
                              .end(false);
            at = vm->def_global(kStateName, val_obj((Obj *)k));
        }
        if (at >= 0)
            vm->module_define("StringIO", vm->get_global(at));
    }

    extern const NativeLib zen_lib_io = {
        "io",
        io_functions,
        (int)(sizeof(io_functions) / sizeof(io_functions[0])),
        nullptr, 0,
        io_lib_init
    };

} /* namespace zen */
