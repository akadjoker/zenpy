#ifndef ZEN_TEXT_INTERNAL_H
#define ZEN_TEXT_INTERNAL_H

#include <ct/string.hpp>
#include <cstring>
#include "vm.h"

namespace zen
{
    /* Read what is left of a file up to its end, in blocks: the size from a seek is only a hint (0 in /proc, pipes and
    ** other files without a size). Returns a malloc'd, NUL-terminated buffer and *out_n bytes; on failure nullptr and
    ** *out_n = -1 (over `limit` bytes), -2 (no memory) or -3 (the read failed: a directory). `want` >= 0 stops there. */
    inline char *read_to_end(const ZenCallbacks &cb, ZenFile h, long want, long limit, long *out_n)
    {
        long hint = 0;
        if (want < 0)
        {
            const int64_t cur = cb.io.seek(h, 0, 1, cb.userdata);
            const int64_t end = cb.io.seek(h, 0, 2, cb.userdata);
            cb.io.seek(h, cur, 0, cb.userdata);
            if (cur >= 0 && end > cur)
                hint = end - cur > limit ? limit + 1 : (long)(end - cur);
        }
        else
            hint = want;
        if (hint > limit)
        {
            *out_n = -1;
            return nullptr;
        }
        long cap = (want >= 0 ? hint : hint + 1) + 1;
        if (cap < 4096 && want < 0)
            cap = 4096;
        char *buf = (char *)malloc((size_t)cap);
        if (!buf)
        {
            *out_n = -2;
            return nullptr;
        }
        long n = 0;
        for (;;)
        {
            long room = cap - 1 - n;
            if (want >= 0 && room > want - n)
                room = want - n;
            if (room <= 0)
            {
                if (want >= 0 && n >= want)
                    break;
                if (cap - 1 >= limit)
                {
                    free(buf);
                    *out_n = -1;
                    return nullptr;
                }
                long grown_cap = cap * 2 > limit + 1 ? limit + 1 : cap * 2;
                char *grown = (char *)realloc(buf, (size_t)grown_cap);
                if (!grown)
                {
                    free(buf);
                    *out_n = -2;
                    return nullptr;
                }
                buf = grown;
                cap = grown_cap;
                continue;
            }
            const long got = cb.io.read(h, buf + n, room, cb.userdata);
            if (got < 0 && n == 0)
            {
                free(buf);
                *out_n = -3;
                return nullptr;
            }
            if (got <= 0)
                break;
            n += got;
        }
        buf[n] = '\0';
        *out_n = n;
        return buf;
    }

    /* Where a line of a file ends, the `newline` of CPython's open(): None reads "\r\n" and "\r" as "\n"; "" ends at the same
    ** places and leaves them as they are; the others end only there. A binary file is ENDS_LF. */
    enum LineEnds { ENDS_JOINED, ENDS_ANY, ENDS_LF, ENDS_CR, ENDS_CRLF };

    /* File.readline: the next line with its end, nothing at the end of the file; `limit` >= 0 stops after that many bytes.
    ** false when the line is over 100 MB. */
    inline bool read_line(const ZenCallbacks &cb, ZenFile h, LineEnds ends, long limit, ct::String &out)
    {
        char c;
        while ((limit < 0 || (long)out.size() < limit) && cb.io.read(h, &c, 1, cb.userdata) == 1)
        {
            if (c == '\r' && ends == ENDS_ANY && limit >= 0 && (long)out.size() + 1 == limit)
            {
                out += c;
                return true;
            }
            if (c == '\r' && ends <= ENDS_ANY)
            {
                char next = '\0';
                if (cb.io.read(h, &next, 1, cb.userdata) != 1 || next == '\n' || cb.io.seek(h, -1, 1, cb.userdata) >= 0)
                {
                    if (ends == ENDS_ANY)
                        out += c;
                    if (ends == ENDS_JOINED || next == '\n')
                        out += '\n';
                    return true;
                }
                /* a pipe cannot take the byte back: the "\r" stays as it is and nothing is lost */
                out += '\r';
                c = next;
            }
            const bool after_cr = !out.empty() && out[out.size() - 1] == '\r';
            out += c;
            if (ends == ENDS_CR ? c == '\r' : c == '\n' && (ends != ENDS_CRLF || after_cr))
                return true;
            if (out.size() > 100u * 1024 * 1024)
                return false;
        }
        return true;
    }

    /* File.readline([size]) on an open, readable file */
    inline int file_readline_result(VM *vm, Value *args, int nargs, ZenFile h, LineEnds ends)
    {
        if (nargs > 1 || (nargs == 1 && !is_int(args[0]) && !is_nil(args[0])))
        {
            vm->runtime_error("TypeError: File.readline: expected an optional int size");
            return -1;
        }
        const long limit = nargs == 1 && is_int(args[0]) ? (long)args[0].as.integer : -1;
        ct::String line;
        if (!read_line(vm->callbacks(), h, ends, limit, line))
        {
            vm->runtime_error("OSError: File.readline: the line is over 100 MB");
            return -1;
        }
        args[0] = val_obj((Obj *)vm->make_string(line.c_str(), (int)line.size()));
        return 1;
    }

    /* File.writelines(lines) on an open, writable file: each str to write(ObjString *), one at a time, nothing between */
    template <typename Write>
    int file_writelines_result(VM *vm, Value *args, int nargs, Write &&write)
    {
        if (nargs != 1)
        {
            vm->runtime_error("TypeError: File.writelines: expected one iterable of str");
            return -1;
        }
        Value src = args[0], pos = val_int(0), item;
        for (;;)
        {
            const int step = vm->iter_step(&src, &pos, &item);
            if (step < 0 || vm->had_error())
                return -1;
            if (step == 0)
                return 0;
            if (step == 2)
                continue;
            if (!is_string(item))
            {
                vm->runtime_error("TypeError: File.writelines: every item must be str");
                return -1;
            }
            write(as_string(item));
            if (vm->had_error())
                return -1;
        }
    }

    /* buf needs 21 bytes; returns the length. */
    inline int int_to_cstr(int64_t n, char *buf)
    {
        bool neg = n < 0;
        uint64_t u = neg ? -(uint64_t)n : (uint64_t)n;
        char tmp[21];
        int i = 20;
        tmp[i] = '\0';
        do
        {
            tmp[--i] = '0' + (char)(u % 10);
            u /= 10;
        } while (u);
        if (neg)
            tmp[--i] = '-';
        int len = 20 - i;
        memcpy(buf, tmp + i, (size_t)len + 1);
        return len;
    }

    /* The digits of [p, end) in base 2..36 as a magnitude, `_` allowed between two digits when `underscores`.
    ** 0: not one digit, or something else in the text; 1: *out set; 2: past 64 bits. */
    inline int parse_digits_u64(const char *p, const char *end, int base, bool underscores, uint64_t *out)
    {
        uint64_t v = 0;
        bool any = false, wide = false;
        for (; p < end; p++)
        {
            const char c = *p;
            if (c == '_' && underscores && any && p + 1 < end && p[1] != '_')
                continue;
            int d = c >= '0' && c <= '9' ? c - '0' : c >= 'a' && c <= 'z' ? c - 'a' + 10 : c >= 'A' && c <= 'Z' ? c - 'A' + 10 : 99;
            if (d >= base)
                return 0;
            if (v > (UINT64_MAX - (uint64_t)d) / (uint64_t)base)
                wide = true;
            v = v * (uint64_t)base + (uint64_t)d;
            any = true;
        }
        *out = v;
        return !any ? 0 : wide ? 2 : 1;
    }

    /* builtin_base.cpp: the text print() shows for a value (repr: strings quoted) */
    void zen_append_value(VM *vm, ct::String &out, Value v, bool repr);
    /* builtin_base.cpp: `d.update(src)` and `s.update(src)`: a mapping (a dict, or an object with keys()) or pairs into m;
    ** the items of any iterable into st. With the collector paused; false with the error set. */
    bool zen_map_fill(VM *vm, ObjMap *m, Value src);
    bool zen_set_fill(VM *vm, ObjSet *st, Value src);
    /* builtin_file.cpp: open(path, mode="r"), and the File class it makes, defined as the global File */
    int zen_open_file(VM *vm, Value *args, int nargs);
    /* An object with __fspath__ (a pathlib.Path) becomes its path in *v, which must be a rooted slot. True: *v is a string. */
    bool zen_fspath(VM *vm, Value *v);
    inline bool zen_path_arg(VM *vm, Value *v) { return is_string(*v) || zen_fspath(vm, v); }
    void zen_define_file_class(VM *vm);
    /* Before anything that looks at the disk: what the script's open files still hold goes to the system. A file the
    ** script dropped is closed by the collector, later than CPython does it: `open(p, "w").write(s)`, then read p. */
    void zen_write_out_files(VM *vm);
    /* The lines of raw[0..n), each with its "\n", as a new list in *root (a register or a rooted slot); "\r\n" and "\r"
    ** end one too when `text`. Writes in raw. */
    void zen_lines(VM *vm, char *raw, long n, bool text, Value *root);
    int zen_isinstance(VM *vm, Value obj, Value cls); /* 1, 0, or -1: cls is no type and no tuple of types (no error set) */
    /* builtin_methods.cpp: self.name(args) for a builtin type, where OP_INVOKE has no case of its own. 1: done, the result
    ** in *out; 0: the type has no such method; -1: the error is set. It may run script code. */
    /* vars(x): a new dict with what the object holds; false with the error set. */
    bool zen_vars(VM *vm, Value subject, Value *out);
    int zen_extra_method(VM *vm, Value self, const char *name, Value *args, int nargs, Value *out);
    /* Does zen_extra_method know the name, for a value or for the type function itself (str, dict)? */
    bool zen_has_extra_method(Value self, const char *name);
    /* builtin_exceptions.cpp: the class of the OSError for an errno, as CPython picks it */
    const char *zen_os_error_class(int code);
    /* The type name Python's messages use: 'NoneType', 'int', 'list', or a class's own name. */
    const char *zen_type_name(Value v);

    /* The containers being printed, to show `[...]` / `{...}` for one that holds itself, as CPython does.
    ** Nesting deeper than the table also shows `...`. */
    struct PrintGuard
    {
        static constexpr int kMax = 1000;
        static inline thread_local Obj *stack[kMax];
        static inline thread_local int depth = 0;
        bool pushed = false;
        /* false: o is already being printed further up (a cycle), or the nesting is too deep (too_deep()) */
        bool enter(Obj *o)
        {
            for (int i = 0; i < depth; i++)
                if (stack[i] == o)
                    return false;
            if (depth >= kMax)
                return false;
            stack[depth++] = o;
            pushed = true;
            return true;
        }
        static bool too_deep() { return depth >= kMax; }
        ~PrintGuard() { if (pushed) depth--; }
    };
}

#endif
