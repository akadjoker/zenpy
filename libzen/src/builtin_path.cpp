/* =========================================================
** builtin_path.cpp — path module for Zen
**
** Pure string manipulation (no I/O). Separators default to '/'. os.path has these functions too, and Python's own
** versions of some of them (zen_os_path_functions).
**
**   import path
**   path.join("a", "b", "c")   → "a/b/c"
**   path.dirname("/a/b/c.txt") → "/a/b"
**   path.basename("/a/b/c.txt")→ "c.txt"
**   path.ext("/a/b.tar.gz")    → ".gz"
**   path.stem("/a/b/c.txt")    → "c"
**   path.isabs("/foo")         → true
**   path.norm("a//b/../c")     → "a/c"
** ========================================================= */

#include "module.h"
#include "vm.h"
#include "memory.h"
#include "text_internal.h"
#include "platform_file.h"
#include <ct/span.hpp>
#include <ct/string.hpp>
#include <ct/vector.hpp>
#include <cerrno>
#include <cstring>
#include <cstdlib>

namespace zen
{
    /* ---- helpers ---- */

    static inline bool is_sep(char c) { return c == '/' || c == '\\'; }

    static bool path_argument(VM *vm, const char *who, Value *args, int nargs)
    {
        if (nargs >= 1 && zen_path_arg(vm, &args[0]))
            return true;
        if (nargs < 1)
            vm->runtime_error("TypeError: %s() missing 1 required positional argument", who);
        else
            vm->runtime_error("TypeError: %s: expected str, bytes or os.PathLike object, not %s", who, zen_type_name(args[0]));
        return false;
    }

    static int give_path(VM *vm, Value *args, const ct::String &p)
    {
        args[0] = val_obj((Obj *)vm->make_string(p.c_str(), (int)p.size()));
        return 1;
    }

    /* path.join(a, b, ...) → string — variadic; an empty last part leaves a separator at the end, as in Python */
    static int nat_join(VM *vm, Value *args, int nargs)
    {
        ct::String out;
        for (int i = 0; i < nargs; i++)
        {
            if (!zen_path_arg(vm, &args[i]))
            {
                vm->runtime_error("TypeError: join() argument must be str, bytes, or os.PathLike object, not '%s'", zen_type_name(args[i]));
                return -1;
            }
            const ObjString *part = as_string(args[i]);
            if (part->length > 0 && is_sep(part->chars[0]))
                out.clear();
            else if (!out.empty() && !is_sep(out[out.size() - 1]))
                out += '/';
            out.append(part->chars, (size_t)part->length);
        }
        return give_path(vm, args, out);
    }

    /* path.dirname(p) → string */
    static int nat_dirname(VM *vm, Value *args, int nargs)
    {
        if (nargs != 1 || !zen_path_arg(vm, &args[0]))
        { vm->runtime_error("path.dirname: expected string"); return -1; }
        const char *p = as_cstring(args[0]);
        int len = as_string(args[0])->length;
        int i = len - 1;
        /* skip trailing separators */
        while (i > 0 && is_sep(p[i])) i--;
        /* find last separator */
        while (i >= 0 && !is_sep(p[i])) i--;
        if (i < 0) { args[0] = val_obj((Obj *)vm->make_string(".", 1)); return 1; }
        if (i == 0) { args[0] = val_obj((Obj *)vm->make_string("/", 1)); return 1; }
        args[0] = val_obj((Obj *)vm->make_string(p, i));
        return 1;
    }

    /* path.basename(p) → string */
    static int nat_basename(VM *vm, Value *args, int nargs)
    {
        if (nargs != 1 || !zen_path_arg(vm, &args[0]))
        { vm->runtime_error("path.basename: expected string"); return -1; }
        const char *p = as_cstring(args[0]);
        int len = as_string(args[0])->length;
        int end = len;
        /* skip trailing separators */
        while (end > 0 && is_sep(p[end - 1])) end--;
        int start = end - 1;
        while (start >= 0 && !is_sep(p[start])) start--;
        start++;
        args[0] = val_obj((Obj *)vm->make_string(p + start, end - start));
        return 1;
    }

    /* path.ext(p) → string (includes the dot) */
    static int nat_ext(VM *vm, Value *args, int nargs)
    {
        if (nargs != 1 || !zen_path_arg(vm, &args[0]))
        { vm->runtime_error("path.ext: expected string"); return -1; }
        const char *p = as_cstring(args[0]);
        int len = as_string(args[0])->length;
        int i = len - 1;
        while (i >= 0 && !is_sep(p[i]))
        {
            if (p[i] == '.')
            {
                args[0] = val_obj((Obj *)vm->make_string(p + i, len - i));
                return 1;
            }
            i--;
        }
        args[0] = val_obj((Obj *)vm->make_string("", 0));
        return 1;
    }

    /* path.splitext(p) → [root, ext]: ext is the last dot of the basename and what follows, as in Python
    ** (a leading dot, as in ".bashrc", is part of the name, not an extension). */
    static int nat_splitext(VM *vm, Value *args, int nargs)
    {
        if (nargs != 1 || !zen_path_arg(vm, &args[0]))
        { vm->runtime_error("path.splitext: expected string"); return -1; }
        const char *p = as_cstring(args[0]);
        const int len = as_string(args[0])->length;
        int base = len;
        while (base > 0 && !is_sep(p[base - 1])) base--;   /* start of the basename */
        int dot = -1;
        for (int i = len - 1; i >= base; i--)
            if (p[i] == '.') { dot = i; break; }
        /* leading dots of the basename are not an extension */
        int first = base;
        while (first < len && p[first] == '.') first++;
        if (dot < first) dot = -1;
        ObjArray *pair = new_tuple(&vm->get_gc(), 2);
        args[0] = val_obj((Obj *)pair);   /* rooted before the strings are made */
        array_push(&vm->get_gc(), pair, val_obj((Obj *)vm->make_string(p, dot < 0 ? len : dot)));
        array_push(&vm->get_gc(), pair, val_obj((Obj *)vm->make_string(dot < 0 ? "" : p + dot, dot < 0 ? 0 : len - dot)));
        return 1;
    }

    /* path.stem(p) → string (basename without ext) */
    static int nat_stem(VM *vm, Value *args, int nargs)
    {
        if (nargs != 1 || !zen_path_arg(vm, &args[0]))
        { vm->runtime_error("path.stem: expected string"); return -1; }
        const char *p = as_cstring(args[0]);
        int len = as_string(args[0])->length;
        /* find basename start */
        int end = len;
        while (end > 0 && is_sep(p[end - 1])) end--;
        int start = end - 1;
        while (start >= 0 && !is_sep(p[start])) start--;
        start++;
        /* find extension dot in basename */
        int dot = end - 1;
        while (dot > start && p[dot] != '.') dot--;
        if (dot <= start) dot = end; /* no dot found */
        args[0] = val_obj((Obj *)vm->make_string(p + start, dot - start));
        return 1;
    }

    /* path.isabs(p) → bool */
    static int nat_isabs(VM *vm, Value *args, int nargs)
    {
        if (nargs != 1 || !zen_path_arg(vm, &args[0]))
        { vm->runtime_error("path.isabs: expected string"); return -1; }
        const char *p = as_cstring(args[0]);
        args[0] = val_bool(p[0] == '/');
        return 1;
    }

    /* `.` and `..` taken out, separators single and '/' */
    static ct::String normalized(const char *src, size_t len)
    {
        const bool absolute = len > 0 && is_sep(src[0]);
        ct::String out;
        if (absolute)
            out += '/';
        const size_t root = out.size();
        ct::Vector<size_t> starts; /* where each kept part begins in out: `..` drops the last one */
        size_t ups = 0;            /* the parts that are `..` themselves, all of them first */
        for (size_t i = 0; i < len;)
        {
            size_t end = i;
            while (end < len && !is_sep(src[end]))
                end++;
            const size_t n = end - i;
            const bool up = n == 2 && src[i] == '.' && src[i + 1] == '.';
            if (up && starts.size() > ups)
            {
                out.resize(starts.back());
                starts.pop_back();
            }
            else if (n > 0 && !(n == 1 && src[i] == '.') && !(up && absolute))
            {
                starts.push_back(out.size());
                if (out.size() > root)
                    out += '/';
                out.append(src + i, n);
                ups += up;
            }
            i = end + 1;
        }
        if (out.empty())
            out += '.';
        return out;
    }

    /* path.norm(p), os.path.normpath(p) */
    static int nat_norm(VM *vm, Value *args, int nargs)
    {
        if (!path_argument(vm, "normpath", args, nargs))
            return -1;
        return give_path(vm, args, normalized(as_cstring(args[0]), (size_t)as_string(args[0])->length));
    }

    /* ---- os.path only ---- */

    /* Where the last part begins, and where the folder before it ends (os.path.split) */
    static int last_part(const ObjString *p, int *folder_end)
    {
        int at = p->length;
        while (at > 0 && !is_sep(p->chars[at - 1]))
            at--;
        int end = at;
        while (end > 0 && is_sep(p->chars[end - 1]))
            end--;
        *folder_end = end > 0 ? end : at; /* "/a" -> "/" */
        return at;
    }

    /* os.path.dirname("c.png") is "", and os.path.basename("a/b/") too; path.dirname and path.basename give "." and "b" */
    static int os_path_dirname(VM *vm, Value *args, int nargs)
    {
        if (!path_argument(vm, "dirname", args, nargs))
            return -1;
        int end;
        last_part(as_string(args[0]), &end);
        args[0] = val_obj((Obj *)vm->make_string(as_cstring(args[0]), end));
        return 1;
    }

    static int os_path_basename(VM *vm, Value *args, int nargs)
    {
        if (!path_argument(vm, "basename", args, nargs))
            return -1;
        int end;
        const ObjString *p = as_string(args[0]);
        const int at = last_part(p, &end);
        args[0] = val_obj((Obj *)vm->make_string(p->chars + at, p->length - at));
        return 1;
    }

    static int os_path_split(VM *vm, Value *args, int nargs)
    {
        if (!path_argument(vm, "split", args, nargs))
            return -1;
        int end;
        const ObjString *p = as_string(args[0]);
        const int at = last_part(p, &end);
        GC *gc = &vm->get_gc();
        ObjArray *pair = new_tuple(gc, 2);
        array_push(gc, pair, val_obj((Obj *)vm->make_string(p->chars, end)));
        array_push(gc, pair, val_obj((Obj *)vm->make_string(p->chars + at, p->length - at)));
        args[0] = val_obj((Obj *)pair);
        return 1;
    }

    static int os_path_isabs(VM *vm, Value *args, int nargs)
    {
        if (!path_argument(vm, "isabs", args, nargs))
            return -1;
        const char *p = as_cstring(args[0]);
#if defined(_WIN32)
        if (p[0] && p[1] == ':')
            p += 2;
#endif
        args[0] = val_bool(is_sep(p[0]));
        return 1;
    }

    /* The path from the root on, not tidied yet: args[0] is the argument */
    static bool from_root(VM *vm, const char *who, Value *args, int nargs, ct::String &full)
    {
        if (!path_argument(vm, who, args, nargs))
            return false;
        Value absolute[2] = {args[0], val_nil()};
        os_path_isabs(vm, absolute, 1);
        if (!absolute[0].as.boolean)
        {
            char cwd[4096];
            if (!platform_getcwd(cwd, sizeof cwd))
            {
                vm->runtime_error("OSError: %s: the current folder is not known", who);
                return false;
            }
            full += cwd;
            full += '/';
        }
        full.append(as_cstring(args[0]), (size_t)as_string(args[0])->length);
        return true;
    }

    static int os_path_abspath(VM *vm, Value *args, int nargs)
    {
        ct::String full;
        return from_root(vm, "abspath", args, nargs, full) ? give_path(vm, args, normalized(full.c_str(), full.size())) : -1;
    }

    /* realpath(path): the links followed, as far as the path exists */
    static int os_path_realpath(VM *vm, Value *args, int nargs)
    {
        ct::String full;
        if (!from_root(vm, "realpath", args, nargs, full))
            return -1;
        char found[4096];
#if defined(_WIN32)
        full = normalized(full.c_str(), full.size());
        for (size_t end = full.size(); end > 0; end--) /* the longest part that is there, and the rest as it was */
        {
            if (end < full.size() && !is_sep(full[end]))
                continue;
            const ct::String head(full.data(), end);
            if (!platform_final_path(head.c_str(), found, sizeof found))
                continue;
            ct::String out(found);
            out.append(full.data() + end, full.size() - end);
            return give_path(vm, args, normalized(out.c_str(), out.size()));
        }
        return give_path(vm, args, full);
#else
        ct::String done; /* no link in it: ".." takes its last name */
        int links = 0;
        for (size_t at = 0; at < full.size();)
        {
            size_t end = at;
            while (end < full.size() && !is_sep(full[end]))
                end++;
            const ct::StringView name(full.data() + at, end - at);
            at = end + 1;
            if (name.empty() || name == ct::StringView("."))
                continue;
            const size_t before = done.size();
            if (name == ct::StringView(".."))
            {
                while (!done.empty() && done[done.size() - 1] != '/')
                    done.pop_back();
                if (!done.empty())
                    done.pop_back();
                continue;
            }
            done += '/';
            done.append(name.data(), name.size());
            if (links >= 40 || !platform_read_link(done.c_str(), found, sizeof found)) /* 40: Linux's own limit, a circle */
                continue;
            links++;
            ct::String rest(found);
            if (at < full.size())
            {
                rest += '/';
                rest.append(full.data() + at, full.size() - at);
            }
            full = rest;
            at = 0;
            done.resize(is_sep(found[0]) ? 0 : before);
        }
        if (done.empty())
            done += '/';
        return give_path(vm, args, done);
#endif
    }

    /* samefile(a, b): also through links and through two names of one file */
    static int os_path_samefile(VM *vm, Value *args, int nargs)
    {
        if (!path_argument(vm, "samefile", args, nargs) || !path_argument(vm, "samefile", args + 1, nargs - 1))
            return -1;
        errno = 0;
        const char *a = as_cstring(args[0]), *b = as_cstring(args[1]);
        const int same = platform_same_file(a, b);
        if (same < 0)
        {
            const int code = errno;
            vm->runtime_error("%s: [Errno %d] %s: '%s'", zen_os_error_class(code), code, strerror(code),
                              platform_path_kind(a) == PATH_NONE ? a : b);
            return -1;
        }
        args[0] = val_bool(same != 0);
        return 1;
    }

    /* relpath(path, start="."): how to go from start to path */
    static int os_path_relpath(VM *vm, Value *args, int nargs)
    {
        if (nargs < 1 || nargs > 2)
        {
            vm->runtime_error("TypeError: relpath() takes 1 or 2 arguments (%d given)", nargs);
            return -1;
        }
        Value start = val_nil();
        if (nargs == 2 && os_path_abspath(vm, args + 1, 1) < 0)
            return -1;
        if (nargs == 2)
            start = args[1];
        else
        {
            char cwd[4096];
            if (!platform_getcwd(cwd, sizeof cwd))
                cwd[0] = '\0';
            start = val_obj((Obj *)vm->make_string(cwd));
        }
        if (is_string(args[0]) && as_string(args[0])->length == 0)
        {
            vm->runtime_error("ValueError: no path specified");
            return -1;
        }
        if (os_path_abspath(vm, args, 1) < 0)
            return -1;
        const ct::String from = normalized(as_cstring(start), (size_t)as_string(start)->length);
        const char *a = from.c_str(), *b = as_cstring(args[0]);
        size_t i = 0, same = 0; /* same: where the last shared folder ends */
        for (;; i++)
        {
            const bool end_a = !a[i] || a[i] == '/', end_b = !b[i] || b[i] == '/';
            if (end_a && end_b)
                same = i;
            if (!a[i] || !b[i] || a[i] != b[i])
                break;
        }
        ct::String out;
        for (const char *p = a + same; *p; p++)
            if (p[0] == '/' && p[1])
                out += out.empty() ? ".." : "/..";
        const char *rest = b + same;
        while (*rest == '/')
            rest++;
        if (*rest && !out.empty())
            out += '/';
        out += rest;
        if (out.empty())
            out += '.';
        return give_path(vm, args, out);
    }

    /* commonprefix(list): the longest start all the strings share, letter by letter */
    static int os_path_commonprefix(VM *vm, Value *args, int nargs)
    {
        const ObjArray *all = nargs == 1 && is_array(args[0]) ? as_array(args[0]) : nullptr;
        for (int32_t i = 0; all && i < arr_count(all); i++)
            if (!is_string(all->data[i]))
                all = nullptr;
        if (!all)
        {
            vm->runtime_error("TypeError: commonprefix() takes a list of str");
            return -1;
        }
        const ObjString *first = arr_count(all) > 0 ? as_string(all->data[0]) : nullptr;
        int n = first ? first->length : 0;
        for (int32_t i = 1; i < arr_count(all); i++)
        {
            const ObjString *other = as_string(all->data[i]);
            int same = 0;
            while (same < n && same < other->length && other->chars[same] == first->chars[same])
                same++;
            n = same;
        }
        args[0] = val_obj((Obj *)vm->make_string(first ? first->chars : "", n));
        return 1;
    }

    /* On Windows "/" becomes "\\" and letters small, as there; elsewhere the path as it is */
    static int os_path_normcase(VM *vm, Value *args, int nargs)
    {
        if (!path_argument(vm, "normcase", args, nargs))
            return -1;
#if defined(_WIN32)
        ct::String out;
        for (const char *p = as_cstring(args[0]); *p; p++)
            out += *p == '/' ? '\\' : *p >= 'A' && *p <= 'Z' ? (char)(*p + 32) : *p;
        return give_path(vm, args, out);
#else
        return 1;
#endif
    }

    /* "~" and "~/x": the user's folder; "~name" stays as it is */
    static int os_path_expanduser(VM *vm, Value *args, int nargs)
    {
        if (!path_argument(vm, "expanduser", args, nargs))
            return -1;
        const ObjString *p = as_string(args[0]);
        const char *home = getenv("HOME");
        if (!home || !*home)
            home = getenv("USERPROFILE");
        if (!home || !*home || p->length == 0 || p->chars[0] != '~' || (p->length > 1 && !is_sep(p->chars[1])))
            return 1;
        ct::String out;
        out += home;
        if (p->length > 1 && is_sep(out[out.size() - 1]))
            out.pop_back();
        out.append(p->chars + 1, (size_t)(p->length - 1));
        return give_path(vm, args, out);
    }

    extern const NativeReg zen_os_path_functions[]; /* a const has internal linkage without this */
    const NativeReg zen_os_path_functions[] = {
        {"dirname", os_path_dirname, 1},
        {"basename", os_path_basename, 1},
        {"split", os_path_split, 1},
        {"isabs", os_path_isabs, 1},
        {"abspath", os_path_abspath, 1},
        {"realpath", os_path_realpath, 1},
        {"samefile", os_path_samefile, 2},
        {"normpath", nat_norm, 1},
        {"expanduser", os_path_expanduser, 1},
        {"relpath", os_path_relpath, -1},
        {"commonprefix", os_path_commonprefix, 1},
        {"normcase", os_path_normcase, 1},
        {nullptr, nullptr, 0},
    };

    /* ---- registration ---- */

    static const NativeReg path_functions[] = {
        {"join",     nat_join,     -1},
        {"dirname",  nat_dirname,   1},
        {"basename", nat_basename,  1},
        {"ext",      nat_ext,       1},
        {"splitext", nat_splitext,  1},
        {"stem",     nat_stem,      1},
        {"isabs",    nat_isabs,     1},
        {"norm",     nat_norm,      1},
        {nullptr, nullptr, 0}
    };

    extern const NativeLib zen_lib_path = {
        "path",
        path_functions,
        8,
        nullptr, 0, nullptr
    };

} /* namespace zen */
