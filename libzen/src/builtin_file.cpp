/* =========================================================
** builtin_file.cpp — open() and the File class it returns, which is also io.File
**
**   with open("notes.txt") as f:
**       for line in f: ...        # each line with its "\n"
**   f.read([n]), readline([n]), readlines(), write(s), writelines(it), flush(), seek(pos[, whence]), tell(), close()
**   f.readbytes([n]) → Uint8Array, f.writebytes(buf); f.closed
**
** Every byte goes through the host's ZenIO callbacks. On Windows a text file has "\r\n" on the disk and "\n" in the script, as in
** CPython; the conversion is done here and the host always gets a binary mode, because the text mode of its C library gives
** wrong positions for a file with plain "\n" and stops at a Ctrl-Z.
** ========================================================= */

#include "vm.h"
#include "memory.h"
#include "text_internal.h"
#include <cerrno>
#include <cstdlib>
#include <cstring>

namespace zen
{
    struct OpenFile
    {
        ZenFile handle;
        bool closed;
        bool readable;
        bool writable;
        bool binary;
        LineEnds ends;
        int error;             /* the errno of the write that lost text, 0: none; flush() and close() raise it */
        const char *write_end; /* what a "\n" becomes when it is written; nullptr: it stays */
        /* The list of its VM's files written to since they were last flushed. */
        OpenFile *next;
        OpenFile **link; /* what points here; nullptr: not in the list */

        static OpenFile *&first(VM *vm) { return vm->unwritten_files_; }

        void written(VM *vm)
        {
            if (link)
                return;
            link = &first(vm);
            next = *link;
            if (next)
                next->link = &next;
            *link = this;
        }
        void flushed()
        {
            if (!link)
                return;
            *link = next;
            if (next)
                next->link = link;
            link = nullptr;
        }
        int64_t seek(const ZenCallbacks &cb, int64_t offset, int whence)
        {
            errno = 0;
            const int64_t pos = cb.io.seek(handle, offset, whence, cb.userdata);
            /* The other reasons are of the move itself: a pipe, a place that no file has. */
            if (pos < 0 && writable && errno != ESPIPE && errno != EINVAL && errno != EOVERFLOW)
                failed();
            return pos;
        }
        /* The C library drops the text that it could not write, so the first reason stays until the close. */
        void failed()
        {
            if (errno && !error)
                error = errno;
        }
        /* A move to where the file already is hands what was written to the system (C's fseek does). A full disk is not told
        ** here, as this also runs for the other files of the VM: it stays in `error`. */
        void flush(const ZenCallbacks &cb)
        {
            flushed();
            seek(cb, 0, 1);
        }
    };

    ZEN_SMALL_BEGIN
    void zen_write_out_files(VM *vm)
    {
        while (OpenFile *file = OpenFile::first(vm))
            file->flush(vm->callbacks());
    }
    ZEN_SMALL_END

    namespace
    {
        ZEN_SMALL_BEGIN

#if defined(_WIN32)
        constexpr bool kDiskHasCrLf = true;
#else
        constexpr bool kDiskHasCrLf = false;
#endif

        /* open() may collect and try again when the descriptors are used up; see zen_open_file */
        bool g_open_defer_emfile = false;
        bool g_open_emfile_hit = false;

        void *file_ctor(VM *vm, int argc, Value *args)
        {
            if ((unsigned)(argc - 1) > 1u || !is_string(args[0]))
            {
                vm->runtime_error("File() expects (path[, mode])");
                return nullptr;
            }
            const char *path = as_cstring(args[0]);
            const char *mode = "r";
            if (argc >= 2 && is_string(args[1]))
                mode = as_cstring(args[1]);

            const ZenCallbacks &cb = vm->callbacks();
            char binary_mode[8];
            const char *host_mode = mode;
            if (kDiskHasCrLf && !strchr(mode, 'b') && strlen(mode) < sizeof binary_mode - 1)
            {
                size_t n = 0;
                for (const char *m = mode; *m; m++)
                    if (*m != 't')
                        binary_mode[n++] = *m;
                binary_mode[n++] = 'b';
                binary_mode[n] = '\0';
                host_mode = binary_mode;
            }
            zen_write_out_files(vm);
            errno = 0;
            ZenFile h = cb.io.open(path, host_mode, cb.userdata);
            const int open_errno = errno;
            const bool used_up = open_errno == EMFILE || open_errno == ENFILE;
            if (!h && g_open_defer_emfile && used_up)
            {
                g_open_emfile_hit = true;
                return nullptr;
            }
            if (!h)
            {
                if (open_errno)
                    vm->runtime_error("%s: [Errno %d] %s: '%s'", zen_os_error_class(open_errno), open_errno,
                                      strerror(open_errno), path);
                else /* a host whose open() gives no reason */
                    vm->runtime_error("%s: cannot open '%s' (mode '%s')", mode[0] == 'r' ? "FileNotFoundError" : "OSError",
                                      path, mode);
                return nullptr;
            }
            OpenFile *fd = (OpenFile *)checked(malloc(sizeof(OpenFile)), sizeof(OpenFile));
            fd->handle = h;
            fd->closed = false;
            fd->link = nullptr;
            fd->error = 0;
            fd->readable = strchr(mode, 'r') || strchr(mode, '+');
            fd->writable = strchr(mode, 'w') || strchr(mode, 'a') || strchr(mode, 'x') || strchr(mode, '+');
            fd->binary = strchr(mode, 'b') != nullptr;
            fd->ends = fd->binary ? ENDS_LF : ENDS_JOINED;
            fd->write_end = kDiskHasCrLf && !fd->binary ? "\r\n" : nullptr;
            return fd;
        }

        void file_dtor(VM *vm, void *data)
        {
            OpenFile *fd = (OpenFile *)data;
            if (vm && fd && !fd->closed && fd->handle) /* no VM: no callbacks to close with */
            {
                const ZenCallbacks &cb = vm->callbacks();
                fd->flushed();
                cb.io.close(fd->handle, cb.userdata);
            }
            free(fd);
        }

        /* A native's result: 0, or -1 with the OSError of the text that the file lost */
        int told(VM *vm, const OpenFile *fd)
        {
            if (!fd->error)
                return 0;
            vm->runtime_error("%s: [Errno %d] %s", zen_os_error_class(fd->error), fd->error, strerror(fd->error));
            return -1;
        }

        enum Need { ANY, READ, WRITE };

        /* The open file behind self, or null with the error set. */
        OpenFile *file_of(VM *vm, Value *args, const char *what, Need need)
        {
            OpenFile *fd = zen_instance_data<OpenFile>(args[-1]);
            if (!fd || fd->closed)
                vm->runtime_error("ValueError: I/O operation on closed file (File.%s)", what);
            else if (need == READ && !fd->readable)
                vm->runtime_error("OSError: File.%s: file not open for reading", what);
            else if (need == WRITE && !fd->writable)
                vm->runtime_error("OSError: File.%s: file not open for writing", what);
            else
                return fd;
            return nullptr;
        }

        /* "\r\n" and "\r" become "\n" in buf[from, n), as in read_line; the new end. A last "\r" looks at the byte after it in
        ** the file, and when a pipe cannot take that byte back it goes into buf, which has room for one more. */
        long join_line_ends(const ZenCallbacks &cb, ZenFile h, char *buf, long from, long n)
        {
            const char *first = n > from ? (const char *)memchr(buf + from, '\r', (size_t)(n - from)) : nullptr;
            if (!first)
                return n;
            long out = (long)(first - buf);
            for (long i = out; i < n; i++)
            {
                if (buf[i] != '\r')
                {
                    buf[out++] = buf[i];
                    continue;
                }
                buf[out++] = '\n';
                char next;
                if (i + 1 < n)
                    i += buf[i + 1] == '\n';
                else if (cb.io.read(h, &next, 1, cb.userdata) == 1 && next != '\n' && cb.io.seek(h, -1, 1, cb.userdata) < 0)
                    buf[out++] = next;
            }
            return out;
        }

        /* The rest of the file, or `size` bytes of it when that is an int from 0 up: read(), read(-1) and read(None) go
        ** to the end, also of /proc files and pipes (no size from a seek). free() it. */
        char *file_bytes(VM *vm, OpenFile *fd, const char *what, const Value *size, long *n, bool raw = false)
        {
            const long want = size && is_int(*size) && size->as.integer >= 0 ? (long)size->as.integer : -1;
            char *buf = read_to_end(vm->callbacks(), fd->handle, want, 100L * 1024 * 1024, n);
            if (!buf && *n == -2)
                vm->runtime_error("MemoryError: File.%s: out of memory", what);
            else if (!buf)
                vm->runtime_error("OSError: File.%s: cannot read it (a directory%s", what, *n == -1 ? ", or over 100 MB)" : "?)");
            else if (fd->ends == ENDS_JOINED && !raw)
            {
                const ZenCallbacks &cb = vm->callbacks();
                long asked = want, got = *n, before = 0;
                *n = join_line_ends(cb, fd->handle, buf, 0, got);
                while (got == asked && *n < want) /* the bytes that went give their place to the next ones */
                {
                    before = *n;
                    asked = want - before;
                    got = cb.io.read(fd->handle, buf + before, asked, cb.userdata);
                    if (got > 0)
                        *n = join_line_ends(cb, fd->handle, buf, before, before + got);
                }
            }
            return buf;
        }

        int file_read(VM *vm, Value *args, int nargs)
        {
            OpenFile *fd = file_of(vm, args, "read", READ);
            long n = 0;
            char *buf = fd ? file_bytes(vm, fd, "read", nargs >= 1 ? &args[0] : nullptr, &n) : nullptr;
            if (!buf)
                return -1;
            args[0] = val_obj((Obj *)create_string(&vm->get_gc(), buf, (int)n));
            free(buf);
            return 1;
        }

        int file_readbytes(VM *vm, Value *args, int nargs)
        {
            OpenFile *fd = file_of(vm, args, "readbytes", READ);
            long n = 0;
            char *raw = fd ? file_bytes(vm, fd, "readbytes", nargs >= 1 ? &args[0] : nullptr, &n, true) : nullptr;
            if (!raw)
                return -1;
            ObjBuffer *buf = new_buffer(&vm->get_gc(), BUF_UINT8, (int32_t)n);
            memcpy(buf->data, raw, (size_t)n);
            free(raw);
            args[0] = val_obj((Obj *)buf);
            return 1;
        }

        int file_readlines(VM *vm, Value *args, int)
        {
            OpenFile *fd = file_of(vm, args, "readlines", READ);
            if (fd && fd->ends != ENDS_JOINED && fd->ends != ENDS_LF)
            {
                GC *gc = &vm->get_gc();
                ObjArray *lines = new_array(gc);
                args[0] = val_obj((Obj *)lines);
                for (;;)
                {
                    ct::String line;
                    if (!read_line(vm->callbacks(), fd->handle, fd->ends, -1, line))
                    {
                        vm->runtime_error("OSError: File.readlines: a line is over 100 MB");
                        return -1;
                    }
                    if (line.empty())
                        return 1;
                    array_push(gc, lines, val_nil());
                    lines->end[-1] = val_obj((Obj *)create_string(gc, line.c_str(), (int)line.size()));
                }
            }
            long n = 0;
            char *raw = fd ? file_bytes(vm, fd, "readlines", nullptr, &n) : nullptr;
            if (!raw)
                return -1;
            zen_lines(vm, raw, n, fd->ends == ENDS_JOINED, &args[0]);
            free(raw);
            return 1;
        }

        ZEN_SMALL_END
        int file_readline(VM *vm, Value *args, int nargs)
        {
            OpenFile *fd = file_of(vm, args, "readline", READ);
            return fd ? file_readline_result(vm, args, nargs, fd->handle, fd->ends) : -1;
        }

        ZEN_SMALL_BEGIN
        /* `for line in f`: the file is its own iterator, as in Python */
        int file_self(VM *, Value *args, int)
        {
            args[0] = args[-1];
            return 1;
        }

        ZEN_SMALL_END
        int file_next(VM *vm, Value *args, int)
        {
            OpenFile *fd = file_of(vm, args, "__next__", READ);
            if (!fd || file_readline_result(vm, args, 0, fd->handle, fd->ends) < 0)
                return -1;
            if (as_string(args[0])->length > 0)
                return 1;
            vm->runtime_error("StopIteration");
            return -1;
        }

        /* The number of bytes that were written; the error is set when the system gave a reason for less */
        long write_raw(VM *vm, OpenFile *fd, const void *data, long size)
        {
            const ZenCallbacks &cb = vm->callbacks();
            fd->written(vm);
            errno = 0;
            const long done = cb.io.write(fd->handle, data, size, cb.userdata);
            if (done < size && errno)
            {
                fd->failed();
                told(vm, fd);
            }
            return done;
        }

        long write_text(VM *vm, OpenFile *fd, const ObjString *s)
        {
            if (!fd->write_end || !memchr(s->chars, '\n', (size_t)s->length))
                return write_raw(vm, fd, s->chars, (long)s->length);
            ct::String out;
            for (int32_t i = 0; i < s->length; i++)
            {
                if (s->chars[i] == '\n')
                    out += fd->write_end;
                else
                    out += s->chars[i];
            }
            const long done = write_raw(vm, fd, out.c_str(), (long)out.size());
            return done == (long)out.size() ? (long)s->length : done;
        }

        ZEN_SMALL_BEGIN
        int file_writelines(VM *vm, Value *args, int nargs)
        {
            OpenFile *fd = file_of(vm, args, "writelines", WRITE);
            return fd ? file_writelines_result(vm, args, nargs, [&](const ObjString *s) { write_text(vm, fd, s); }) : -1;
        }

        int write_bytes(VM *vm, Value *args, OpenFile *fd, const void *data, long size)
        {
            args[0] = val_int((int64_t)write_raw(vm, fd, data, size));
            return vm->had_error() ? -1 : 1;
        }

        ZEN_SMALL_END
        int file_write(VM *vm, Value *args, int nargs)
        {
            OpenFile *fd = file_of(vm, args, "write", WRITE);
            if (!fd)
                return -1;
            if (nargs == 1 && is_string(args[0]))
            {
                args[0] = val_int((int64_t)write_text(vm, fd, as_string(args[0])));
                return vm->had_error() ? -1 : 1;
            }
            vm->runtime_error("TypeError: File.write: argument must be str");
            return -1;
        }

        ZEN_SMALL_BEGIN
        int file_writebytes(VM *vm, Value *args, int nargs)
        {
            OpenFile *fd = file_of(vm, args, "writebytes", WRITE);
            if (!fd)
                return -1;
            if (nargs == 1 && is_buffer(args[0]))
            {
                const ObjBuffer *b = as_buffer(args[0]);
                return write_bytes(vm, args, fd, b->data, (long)b->count * buffer_elem_size[b->btype]);
            }
            vm->runtime_error("TypeError: File.writebytes: argument must be a buffer");
            return -1;
        }

        int move_to(VM *vm, Value *args, OpenFile *fd, int64_t offset, int whence)
        {
            const int before = fd->error;
            const int64_t pos = fd->seek(vm->callbacks(), offset, whence);
            if (pos < 0)
            {
                if (fd->error != before)
                    return told(vm, fd);
                vm->runtime_error("OSError: cannot move to that position of the file");
                return -1;
            }
            args[0] = val_int(pos);
            return 1;
        }

        /* f.seek(offset, whence=0): 0 from the start, 1 from here, 2 from the end; the new position */
        int file_seek(VM *vm, Value *args, int nargs)
        {
            OpenFile *fd = file_of(vm, args, "seek", ANY);
            if (!fd)
                return -1;
            if ((unsigned)(nargs - 1) > 1u || !is_int(args[0]) || (nargs == 2 && !is_int(args[1])))
            {
                vm->runtime_error("File.seek() expects (offset[, whence])");
                return -1;
            }
            return move_to(vm, args, fd, args[0].as.integer, nargs == 2 ? (int)args[1].as.integer : 0);
        }

        int file_tell(VM *vm, Value *args, int)
        {
            OpenFile *fd = file_of(vm, args, "tell", ANY);
            return fd ? move_to(vm, args, fd, 0, 1) : -1;
        }

        int file_flush(VM *vm, Value *args, int)
        {
            OpenFile *fd = file_of(vm, args, "flush", ANY);
            if (!fd)
                return -1;
            if (fd->writable)
                fd->flush(vm->callbacks());
            return told(vm, fd);
        }

        int file_close(VM *vm, Value *args, int)
        {
            OpenFile *fd = zen_instance_data<OpenFile>(args[-1]);
            if (!fd || fd->closed)
                return 0;
            const ZenCallbacks &cb = vm->callbacks();
            fd->flushed();
            fd->closed = true;
            errno = 0;
            if (cb.io.close(fd->handle, cb.userdata) != 0 && fd->writable)
                fd->failed();
            return told(vm, fd);
        }

        int file_closed(VM *, Value *args, int)
        {
            const OpenFile *fd = zen_instance_data<OpenFile>(args[-1]);
            args[0] = val_bool(!fd || fd->closed);
            return 1;
        }
        ZEN_SMALL_END
    } /* namespace */

    void zen_lines(VM *vm, char *raw, long n, bool text, Value *root)
    {
        GC *gc = &vm->get_gc();
        gc_pause(gc);
        ObjArray *lines = new_array(gc);
        *root = val_obj((Obj *)lines);
        gc_resume(gc);
        char *const end = raw + n;
        for (char *p = raw; p < end;)
        {
            char *stop = (char *)memchr(p, '\n', (size_t)(end - p));
            char *next = stop ? stop + 1 : end;
            if (char *cr = text ? (char *)memchr(p, '\r', (size_t)((stop ? stop : end) - p)) : nullptr)
            {
                next = cr + 1 == stop ? next : cr + 1;
                *cr = '\n';
                stop = cr;
            }
            const int len = (int)((stop ? stop + 1 : end) - p);
            array_push(gc, lines, val_nil()); /* it may collect: the line is made after it, and goes in with nothing between */
            lines->end[-1] = val_obj((Obj *)create_string(gc, p, len));
            p = next;
        }
    }

    ZEN_SMALL_BEGIN
    bool zen_fspath(VM *vm, Value *v)
    {
        Value fn;
        if (is_instance(*v) && vm->find_instance_method(*v, "__fspath__", &fn))
        {
            Value none = val_nil();
            const Value path = vm->call_method(*v, fn, &none, 0);
            if (!vm->had_error())
                *v = path;
        }
        return is_string(*v);
    }

    /* open(file, mode="r", buffering, encoding, errors, newline=None): the middle three change nothing */
    int zen_open_file(VM *vm, Value *args, int nargs)
    {
        if ((unsigned)(nargs - 1) > 5u || !zen_path_arg(vm, &args[0]) || (nargs >= 2 && !is_string(args[1])))
        {
            vm->runtime_error("TypeError: open() expects a path string and an optional mode string");
            return -1;
        }
        if (nargs > 2 && !is_nil(args[2]) && !is_int(args[2]) && !is_bool(args[2]))
        {
            vm->runtime_error("TypeError: '%s' object cannot be interpreted as an integer", zen_type_name(args[2]));
            return -1;
        }
        for (int i = 3; i < nargs && i < 5; i++)
            if (!is_nil(args[i]) && !is_string(args[i]))
            {
                vm->runtime_error("TypeError: open() argument '%s' must be str or None, not %s", i == 3 ? "encoding" : "errors",
                                  zen_type_name(args[i]));
                return -1;
            }
        const Value newline = nargs == 6 ? args[5] : val_nil();
        nargs = nargs > 2 ? 2 : nargs;
        if (!is_nil(newline))
        {
            const char *text = is_string(newline) ? as_cstring(newline) : nullptr;
            if (!text)
                vm->runtime_error("TypeError: open() argument 'newline' must be str or None, not %s", zen_type_name(newline));
            else if (strcmp(text, "") != 0 && strcmp(text, "\n") != 0 && strcmp(text, "\r") != 0 && strcmp(text, "\r\n") != 0)
                vm->runtime_error("ValueError: illegal newline value: %s", text);
            else if (nargs == 2 && strchr(as_cstring(args[1]), 'b'))
                vm->runtime_error("ValueError: binary mode doesn't take a newline argument");
            if (vm->had_error())
                return -1;
        }
        const int file_idx = vm->find_global("File");
        const Value file_class = file_idx >= 0 ? vm->get_global(file_idx) : val_nil();
        if (!is_class(file_class))
        {
            vm->runtime_error("open(): File class is not available");
            return -1;
        }
        ObjClass *klass = as_class(file_class);
        ObjInstance *inst = new_instance(&vm->get_gc(), klass);

        ObjClass *ctor_src = klass;
        while (ctor_src && !ctor_src->native_ctor)
            ctor_src = ctor_src->parent;

        if (ctor_src)
        {
            g_open_defer_emfile = ctor_src->native_ctor == file_ctor;
            g_open_emfile_hit = false;
            inst->native_data = ctor_src->native_ctor(vm, nargs, args);
            if (g_open_emfile_hit && !vm->had_error())
            {
                /* files nobody closed hold their descriptors until the GC runs: collect (the instance
                ** above is garbage now), then make it again; a second failure raises as usual */
                g_open_emfile_hit = false;
                g_open_defer_emfile = false;
                vm->collect_from_script(); /* not under map or sort: they may hold objects in C++ variables */
                inst = new_instance(&vm->get_gc(), klass);
                inst->native_data = ctor_src->native_ctor(vm, nargs, args);
            }
            g_open_defer_emfile = false;
            if (vm->had_error())
                return -1;
            if (!is_nil(newline) && ctor_src->native_ctor == file_ctor)
            {
                OpenFile *fd = (OpenFile *)inst->native_data;
                const char *text = as_cstring(newline);
                fd->ends = !*text ? ENDS_ANY : *text == '\n' ? ENDS_LF : text[1] ? ENDS_CRLF : ENDS_CR;
                fd->write_end = strcmp(text, "\r") == 0 ? "\r" : strcmp(text, "\r\n") == 0 ? "\r\n" : nullptr;
            }
        }
        args[0] = val_obj((Obj *)inst);
        return 1;
    }

    void zen_define_file_class(VM *vm)
    {
        vm->def_class("File")
            .ctor(file_ctor)
            .dtor(file_dtor)
            .method("read",       file_read,       -1)
            .method("readline",   file_readline,   -1)
            .method("readlines",  file_readlines,   0)
            .method("readbytes",  file_readbytes,  -1)
            .method("write",      file_write,       2)
            .method("writelines", file_writelines,  2)
            .method("writebytes", file_writebytes,  2)
            .method("flush",      file_flush,       0)
            .method("seek",       file_seek,       -1)
            .method("tell",       file_tell,        0)
            .method("close",      file_close,       0)
            .method("__iter__",   file_self,        0)
            .method("__next__",   file_next,        0)
            .method("__enter__",  file_self,        0) /* `with open(...) as f:` */
            .method("__exit__",   file_close,      -1)
            .property("closed",   file_closed)
            .end();
    }
    ZEN_SMALL_END
} /* namespace zen */
