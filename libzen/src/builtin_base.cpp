/* =========================================================
** builtin_base.cpp — Global builtin functions for Zen
**
** Always available (no import needed):
**   str(val)         → convert to string
**   int(val)         → convert to integer
**   float(val)       → convert to float
**   char(code)       → codepoint → 1-char string
**   ord(str)         → first char → codepoint int
**   typeof(val)      → type name as string
**   input(prompt?)   → read line from stdin
**   assert(cond,msg?)→ runtime error if !cond
**   error(msg)       → raise runtime error
**   range(a,b?,step?)→ array [a..b) with step
** ========================================================= */

#include <ct/vector.hpp>
#include <ct/string.hpp>
#include <ct/sort.hpp>
#include <cmath>
#include "module.h"
#include "vm.h"
#include "memory.h"
#include "text_internal.h"
#include "c_number.h"
#include "zenconf.h"
#include "iter_steps.h"
#include "platform_time.h"
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <ctime>

namespace zen
{
    /* =========================================================
    ** str(val) → string
    ** ========================================================= */
    static void py_append_value(VM *vm, ct::String &out, Value v, bool repr);
    static bool kwarg_get(VM *vm, const char *name, Value *out);
    static bool py_truthy(VM *vm, Value v);
    static bool py_collect(VM *vm, Value v, ct::Vector<Value> &out, const char *who, size_t limit = (size_t)-1);
    static Value py_array_from(VM *vm, const ct::Vector<Value> &items);

    static int nat_str(VM *vm, Value *args, int nargs)
    {
        if (nargs < 1)
        {
            args[0] = val_obj((Obj *)vm->make_string(""));
            return 1;
        }
        Value v = args[0];
        if (is_string(v))
        {
            args[0] = v;
            return 1;
        }
        if (is_int(v))
        {
            char buf[24];
            args[0] = val_obj((Obj *)vm->make_string(buf, int_to_cstr(v.as.integer, buf)));
            return 1;
        }
        ct::String out;
        py_append_value(vm, out, v, false); /* str(x) == what print(x) shows */
        args[0] = val_obj((Obj *)vm->make_string(out.c_str(), (int)out.size()));
        return 1;
    }

    /* self.name(arg): 1, the result in *out; 0, self is not an instance with that method; -1, the error is set. */
    static int call_dunder(VM *vm, Value self, const char *name, Value *out, const Value *arg = nullptr)
    {
        Value fn;
        if (!is_instance(self) || !vm->find_instance_method(self, name, &fn))
            return 0;
        Value own = arg ? *arg : val_nil(); /* a native method leaves its result here */
        *out = vm->call_method(self, fn, &own, arg ? 1 : 0);
        return vm->had_error() ? -1 : 1;
    }

    /* a.op(b), then b.rop(a) when a has none or answers NotImplemented */
    static int call_dunders(VM *vm, Value a, Value b, const char *op, const char *rop, Value *out)
    {
        int done = call_dunder(vm, a, op, out, &b);
        if (done == 0 || (done > 0 && vm->is_not_implemented(*out)))
            done = call_dunder(vm, b, rop, out, &a);
        return done > 0 && vm->is_not_implemented(*out) ? 0 : done;
    }

    /* =========================================================
    ** int(val) → integer
    ** ========================================================= */
    static int nat_int(VM *vm, Value *args, int nargs)
    {
        if (nargs < 1)
        {
            args[0] = val_int(0);
            return 1;
        }
        Value v = args[0];
        if (nargs >= 2 && !is_string(v))
        {
            vm->runtime_error("TypeError: int() can't convert non-string with explicit base");
            return -1;
        }
        if (is_int(v))
        {
            args[0] = v;
            return 1;
        }
        if (is_float(v))
        {
            const double d = v.as.number;
            if (d != d)
            {
                vm->runtime_error("ValueError: cannot convert float NaN to integer");
                return -1;
            }
            if (!(d > -9223372036854775808.0 && d < 9223372036854775808.0))
            {
                vm->runtime_error("OverflowError: cannot convert float %s to a 64-bit integer",
                                  zen_isinf(d) ? "infinity" : "value");
                return -1;
            }
            args[0] = val_int((int64_t)d);
            return 1;
        }
        if (is_bool(v))
        {
            args[0] = val_int(v.as.boolean ? 1 : 0);
            return 1;
        }
        if (is_string(v))
        {
            ObjString *s = as_string(v);
            int base = 10;
            if (nargs >= 2)
            {
                if (!is_int(args[1]) || (args[1].as.integer != 0 && (args[1].as.integer < 2 || args[1].as.integer > 36)))
                {
                    vm->runtime_error("ValueError: int() base must be >= 2 and <= 36, or 0");
                    return -1;
                }
                base = (int)args[1].as.integer;
            }
            /* As CPython: blanks around, one sign, a 0x/0o/0b prefix matching the base (any of them with base 0),
            ** `_` between digits; nothing else. --5, 12\0 and 40 nines were 5, 12 and 2**63-1. */
            const char *p = s->chars, *e = s->chars + s->length;
            while (p < e && (*p == ' ' || (*p >= '\t' && *p <= '\r'))) p++;
            while (e > p && (e[-1] == ' ' || (e[-1] >= '\t' && e[-1] <= '\r'))) e--;
            bool neg = false;
            if (p < e && (*p == '-' || *p == '+')) neg = *p++ == '-';
            int b = base;
            if (e - p > 1 && p[0] == '0')
            {
                const char x = (char)(p[1] | 0x20);
                const int prefixed = x == 'x' ? 16 : x == 'o' ? 8 : x == 'b' ? 2 : 0;
                if (prefixed && (base == 0 || base == prefixed))
                {
                    b = prefixed;
                    p += 2;
                    if (p < e && *p == '_') p++;
                }
            }
            if (b == 0)
            {
                b = 10;
                /* base 0 and no prefix: a decimal, and no leading zeros except in 0 itself */
                const char *q = p;
                while (q < e && (*q == '0' || *q == '_')) q++;
                if (q < e && p < e && *p == '0')
                    b = -1;
            }
            uint64_t mag = 0;
            const int st = b > 0 ? parse_digits_u64(p, e, b, true, &mag) : 0;
            if (st == 0)
            {
                vm->runtime_error("ValueError: invalid literal for int() with base %d: '%s'", base, s->chars);
                return -1;
            }
            if (st == 2 || mag > (uint64_t)INT64_MAX + (neg ? 1 : 0))
            {
                vm->runtime_error("OverflowError: int() of '%s' does not fit in a 64-bit integer", s->chars);
                return -1;
            }
            args[0] = val_int(neg ? (int64_t)(0 - mag) : (int64_t)mag);
            return 1;
        }
        for (const char *name : {"__int__", "__index__"})
        {
            const int done = call_dunder(vm, v, name, &args[0]);
            if (done > 0 && !is_int(args[0]) && !is_bool(args[0]))
                vm->runtime_error("TypeError: %s returned non-int (type %s)", name, zen_type_name(args[0]));
            if (done != 0)
                return vm->had_error() ? -1 : 1;
        }
        vm->runtime_error("TypeError: int() argument must be a string, a bytes-like object or a real number, not '%s'",
                          zen_type_name(v));
        return -1;
    }

    /* =========================================================
    ** float(val) → float
    ** ========================================================= */
    static int nat_float(VM *vm, Value *args, int nargs)
    {
        if (nargs < 1)
        {
            args[0] = val_float(0.0);
            return 1;
        }
        Value v = args[0];
        if (is_float(v))
        {
            args[0] = v;
            return 1;
        }
        if (is_int(v))
        {
            args[0] = val_float((double)v.as.integer);
            return 1;
        }
        if (is_bool(v))
        {
            args[0] = val_float(v.as.boolean ? 1.0 : 0.0);
            return 1;
        }
        if (is_string(v))
        {
            ObjString *s = as_string(v);
            /* The whole text (blanks around): float('1.5abc') was 1.5. No hex floats, as CPython. */
            const char *p = s->chars;
            while (*p == ' ' || (*p >= '\t' && *p <= '\r')) p++;
            const char *q = p + (*p == '-' || *p == '+');
            char *end = (char *)p;
            double d = 0.0;
            if (!(q[0] == '0' && (q[1] | 0x20) == 'x'))
                d = c_strtod(p, &end);
            const bool none = end == p;
            while (*end == ' ' || (*end >= '\t' && *end <= '\r')) end++;
            if (none || end != s->chars + s->length)
            {
                vm->runtime_error("ValueError: could not convert string to float: '%s'", s->chars);
                return -1;
            }
            args[0] = val_float(d);
            return 1;
        }
        for (const char *name : {"__float__", "__index__"})
        {
            const int done = call_dunder(vm, v, name, &args[0]);
            if (done > 0 && name[2] == 'i' && is_int(args[0]))
                args[0] = val_float((double)args[0].as.integer);
            if (done > 0 && !is_float(args[0]))
                vm->runtime_error("TypeError: %s.%s returned non-float (type %s)", zen_type_name(v), name, zen_type_name(args[0]));
            if (done != 0)
                return vm->had_error() ? -1 : 1;
        }
        vm->runtime_error("TypeError: float() argument must be a string or a real number, not '%s'", zen_type_name(v));
        return -1;
    }

    /* =========================================================
    ** char(code) → string (1 UTF-8 char from codepoint)
    ** ========================================================= */
    static int nat_char(VM *vm, Value *args, int nargs)
    {
        if (nargs < 1)
        {
            vm->runtime_error("char() expects 1 argument.");
            return -1;
        }
        Value v = args[0];
        int64_t cp;
        if (is_int(v))
            cp = v.as.integer;
        else
        {
            vm->runtime_error("TypeError: an integer is required for chr(), not '%s'", zen_type_name(v));
            return -1;
        }
        if (cp < 0 || cp >= 0x110000)
        {
            vm->runtime_error("ValueError: chr() arg not in range(0x110000)");
            return -1;
        }

        /* Encode UTF-8 */
        char buf[5];
        int len = 0;
        if (cp < 0x80)
        {
            buf[0] = (char)cp;
            len = 1;
        }
        else if (cp < 0x800)
        {
            buf[0] = (char)(0xC0 | (cp >> 6));
            buf[1] = (char)(0x80 | (cp & 0x3F));
            len = 2;
        }
        else if (cp < 0x10000)
        {
            buf[0] = (char)(0xE0 | (cp >> 12));
            buf[1] = (char)(0x80 | ((cp >> 6) & 0x3F));
            buf[2] = (char)(0x80 | (cp & 0x3F));
            len = 3;
        }
        else if (cp < 0x110000)
        {
            buf[0] = (char)(0xF0 | (cp >> 18));
            buf[1] = (char)(0x80 | ((cp >> 12) & 0x3F));
            buf[2] = (char)(0x80 | ((cp >> 6) & 0x3F));
            buf[3] = (char)(0x80 | (cp & 0x3F));
            len = 4;
        }
        else
        {
            vm->runtime_error("char(): invalid codepoint %lld.", (long long)cp);
            return -1;
        }
        buf[len] = '\0';
        args[0] = val_obj((Obj *)vm->make_string(buf, len));
        return 1;
    }

    /* =========================================================
    ** ord(str) → int (codepoint of first char)
    ** ========================================================= */
    static int nat_ord(VM *vm, Value *args, int nargs)
    {
        if (nargs < 1 || !is_string(args[0]))
        {
            vm->runtime_error("TypeError: ord() expected string of length 1, but %s found",
                              nargs < 1 ? "nothing" : zen_type_name(args[0]));
            return -1;
        }
        ObjString *s = as_string(args[0]);
        int chars = 0;
        for (int k = 0; k < s->length; k++)
            chars += ((uint8_t)s->chars[k] & 0xC0) != 0x80;
        if (chars > 1 || s->length == 0)
        {
            vm->runtime_error("TypeError: ord() expected a character, but string of length %d found", chars);
            return -1;
        }
        /* Decode first UTF-8 char */
        const uint8_t *p = (const uint8_t *)s->chars;
        int64_t cp;
        if (p[0] < 0x80)
            cp = p[0];
        else if ((p[0] & 0xE0) == 0xC0)
            cp = ((int64_t)(p[0] & 0x1F) << 6) | (p[1] & 0x3F);
        else if ((p[0] & 0xF0) == 0xE0)
            cp = ((int64_t)(p[0] & 0x0F) << 12) | ((int64_t)(p[1] & 0x3F) << 6) | (p[2] & 0x3F);
        else if ((p[0] & 0xF8) == 0xF0)
            cp = ((int64_t)(p[0] & 0x07) << 18) | ((int64_t)(p[1] & 0x3F) << 12) |
                 ((int64_t)(p[2] & 0x3F) << 6) | (p[3] & 0x3F);
        else
            cp = p[0]; /* fallback */

        args[0] = val_int(cp);
        return 1;
    }

    /* =========================================================
    ** Type check builtins — direct tag comparison, no string alloc
    ** ========================================================= */
    static int nat_isNil(VM *vm, Value *args, int nargs)
    { args[0] = val_bool(nargs >= 1 && is_nil(args[0])); return 1; }

    static int nat_isBool(VM *vm, Value *args, int nargs)
    { args[0] = val_bool(nargs >= 1 && is_bool(args[0])); return 1; }

    static int nat_isInt(VM *vm, Value *args, int nargs)
    { args[0] = val_bool(nargs >= 1 && is_int(args[0])); return 1; }

    static int nat_isFloat(VM *vm, Value *args, int nargs)
    { args[0] = val_bool(nargs >= 1 && is_float(args[0])); return 1; }

    static int nat_isNumber(VM *vm, Value *args, int nargs)
    { args[0] = val_bool(nargs >= 1 && (is_int(args[0]) || is_float(args[0]))); return 1; }

    static int nat_isString(VM *vm, Value *args, int nargs)
    { args[0] = val_bool(nargs >= 1 && is_string(args[0])); return 1; }

    static int nat_isArray(VM *vm, Value *args, int nargs)
    { args[0] = val_bool(nargs >= 1 && is_array(args[0])); return 1; }

    static int nat_isMap(VM *vm, Value *args, int nargs)
    { args[0] = val_bool(nargs >= 1 && is_map(args[0])); return 1; }

    static int nat_isFunction(VM *vm, Value *args, int nargs)
    {
        if (nargs < 1) { args[0] = val_bool(false); return 1; }
        Value v = args[0];
        bool r = is_obj(v) && (v.as.obj->type == OBJ_FUNC ||
                               v.as.obj->type == OBJ_CLOSURE ||
                               v.as.obj->type == OBJ_BOUND_METHOD ||
                               v.as.obj->type == OBJ_NATIVE);
        args[0] = val_bool(r);
        return 1;
    }

    /* =========================================================
    ** typeof(val) → string ("nil","bool","int","float","string",
    **                        "array","map","function","class","instance")
    ** ========================================================= */
    static int nat_typeof(VM *vm, Value *args, int nargs)
    {
        if (nargs < 1)
        {
            args[0] = val_obj((Obj *)vm->make_string("nil"));
            return 1;
        }
        Value v = args[0];
        const char *name;
        switch (v.type)
        {
        case VAL_NIL:
            name = "nil";
            break;
        case VAL_BOOL:
            name = "bool";
            break;
        case VAL_INT:
            name = "int";
            break;
        case VAL_FLOAT:
            name = "float";
            break;
        case VAL_VEC2:
            name = "Vec2";
            break;
        case VAL_VEC3:
            name = "Vec3";
            break;
        case VAL_OBJ:
        {
            switch (v.as.obj->type)
            {
            case OBJ_STRING:
                name = "string";
                break;
            case OBJ_ARRAY:
                name = "array";
                break;
            case OBJ_MAP:
                name = "map";
                break;
            case OBJ_FUNC:
            case OBJ_CLOSURE:
            case OBJ_NATIVE:
            case OBJ_BOUND_METHOD:
                name = "function";
                break;
            case OBJ_CLASS:
                name = "class";
                break;
            case OBJ_INSTANCE:
                name = "instance";
                break;
            case OBJ_BUFFER:
                name = "buffer";
                break;
            default:
                name = "object";
                break;
            }
            break;
        }
        default:
            name = "unknown";
            break;
        }
        args[0] = val_obj((Obj *)vm->make_string(name));
        return 1;
    }

    ZEN_SMALL_BEGIN
    /* =========================================================
    ** input(prompt?) → string (reads line from stdin; EOFError at its end)
    ** ========================================================= */
    static int nat_input(VM *vm, Value *args, int nargs)
    {
        if (nargs >= 1)
        {
            ct::String prompt;
            py_append_value(vm, prompt, args[0], false);
            if (vm->had_error())
                return -1;
            zen_write(prompt.c_str(), prompt.size());
        }
        fflush(stdout);

        ct::String line;
        char buf[512];
        bool any = false;
        while (fgets(buf, sizeof(buf), stdin))
        {
            any = true;
            line += buf;
            if (line.size() && line[line.size() - 1] == '\n')
                break;
        }
        if (!any)
        {
            vm->runtime_error("EOFError: EOF when reading a line");
            return -1;
        }
        size_t len = line.size();
        if (len > 0 && line[len - 1] == '\n')
            len--;
        if (len > 0 && line[len - 1] == '\r')
            len--;
        args[0] = val_obj((Obj *)vm->make_string(line.c_str(), (int)len));
        return 1;
    }

    ZEN_SMALL_END
    /* =========================================================
    ** assert(cond, msg?) → nil or runtime error
    ** ========================================================= */
    static int nat_assert(VM *vm, Value *args, int nargs)
    {
        if (nargs < 1)
        {
            vm->runtime_error("assert() expects at least 1 argument.");
            return -1;
        }
        if (!is_truthy_full(args[0]))
        {
            if (nargs >= 2 && is_string(args[1]))
                vm->runtime_error("assertion failed: %s", as_string(args[1])->chars);
            else
                vm->runtime_error("assertion failed.");
            return -1;
        }
        args[0] = val_nil();
        return 1;
    }

    /* =========================================================
    ** error(msg) → raises runtime error (never returns normally)
    ** ========================================================= */
    static int nat_error(VM *vm, Value *args, int nargs)
    {
        if (nargs >= 1 && is_string(args[0]))
            vm->runtime_error("%s", as_string(args[0])->chars);
        else
            vm->runtime_error("error() called.");
        return -1;
    }

    /* =========================================================
    ** range(stop) or range(start, stop) or range(start, stop, step)
    ** → array of integers
    ** ========================================================= */
    static int nat_range(VM *vm, Value *args, int nargs)
    {
        int64_t start = 0, stop = 0, step = 1;

        for (int k = 0; k < nargs && k < 3; k++)
            if (args[k].type != VAL_INT && args[k].type != VAL_BOOL)
            {
                vm->runtime_error("TypeError: '%s' object cannot be interpreted as an integer", zen_type_name(args[k]));
                return -1;
            }
        if (nargs == 1)
        {
            stop = to_integer(args[0]);
        }
        else if (nargs == 2)
        {
            start = to_integer(args[0]);
            stop = to_integer(args[1]);
        }
        else if (nargs >= 3)
        {
            start = to_integer(args[0]);
            stop = to_integer(args[1]);
            step = to_integer(args[2]);
        }
        else
        {
            vm->runtime_error("range() expects 1-3 arguments.");
            return -1;
        }

        if (step == 0)
        {
            vm->runtime_error("ValueError: range() arg 3 must not be zero");
            return -1;
        }

        ObjRange *r = new_range(&vm->get_gc(), start, stop, step);
        args[0] = val_obj((Obj *)r);
        return 1;
    }

    /* =========================================================
    ** type(x) → string name of the type
    ** ========================================================= */

    /* A native given fewer arguments than it needs reads whatever the register held: a TypeError instead. */
    static bool one_argument(VM *vm, const char *name, int nargs)
    {
        if (nargs >= 1)
            return true;
        vm->runtime_error("TypeError: %s() takes exactly one argument (0 given)", name);
        return false;
    }

    static int nat_type(VM *vm, Value *args, int nargs)
    {
        if (nargs != 1)
        {
            vm->runtime_error("TypeError: type() takes 1 or 3 arguments");
            return -1;
        }
        Value v = args[0];
        const char *name = nullptr;
        switch (v.type)
        {
        case VAL_NIL:   name = "NoneType"; break;
        case VAL_BOOL:  name = "bool"; break;
        case VAL_INT:   name = "int"; break;
        case VAL_FLOAT: name = "float"; break;
        case VAL_VEC2:  name = "Vec2"; break;
        case VAL_VEC3:  name = "Vec3"; break;
        case VAL_OBJ:
            switch (v.as.obj->type)
            {
            case OBJ_STRING:  name = "str"; break;
            case OBJ_ARRAY:   name = is_tuple(v) ? "tuple" : "list"; break;
            case OBJ_MAP:     name = "dict"; break;
            case OBJ_SET:     name = "set"; break;
            case OBJ_CLASS:   name = "type"; break;
            case OBJ_INSTANCE:
                /* The class itself, so `type(obj) is Cls` holds; its
                ** __name__ is still the name. */
                args[0] = val_obj((Obj *)as_instance(v)->klass);
                return 1;
            case OBJ_FUNC: case OBJ_CLOSURE: case OBJ_NATIVE: case OBJ_BOUND_METHOD:
                name = "function"; break;
            case OBJ_BUFFER: name = "buffer"; break;
            case OBJ_RANGE:  name = "range"; break;
            case OBJ_FIBER:  name = "generator"; break;
            default: name = "object"; break;
            }
            break;
        default: name = "unknown"; break;
        }
        args[0] = val_obj((Obj *)new_string(&vm->get_gc(), name, (int)strlen(name))); /* one object: type(a) is type(b) */
        return 1;
    }

    /* =========================================================
    ** isinstance(obj, cls) → bool
    ** ========================================================= */

    static bool instance_has(VM *vm, Value v, const char *method)
    {
        Value fn;
        return is_instance(v) && vm->find_instance_method(v, method, &fn);
    }

    ZEN_SMALL_BEGIN
    /* The classes of collections.abc (typing.py): what obj can do counts, not its class. */
    static bool follows_protocol(VM *vm, Value obj, const char *name)
    {
        const auto is = [name](const char *other) { return strcmp(name, other) == 0; };
        const auto has = [vm, obj](const char *method) { return instance_has(vm, obj, method); };
        const bool dict = is_map(obj) && !as_map(obj)->is_module, sequence = is_array(obj) || is_string(obj) || is_range(obj);
        const bool holds = dict || sequence || is_set(obj);
        if (is("Iterable"))
            return holds || is_fiber(obj) || has("__iter__");
        if (is("Iterator"))
            return is_fiber(obj) || (has("__next__") && has("__iter__"));
        if (is("Generator"))
            return is_fiber(obj);
        if (is("Callable"))
            return vm->is_callable(obj);
        if (is("Sequence"))
            return sequence;
        if (is("MutableSequence"))
            return is_array(obj) && !is_tuple(obj);
        if (is("Mapping") || is("MutableMapping"))
            return dict || (has("keys") && has("__getitem__"));
        if (is("MutableSet"))
            return is_set(obj);
        if (is("Hashable"))
            return !dict && !is_set(obj) && (!is_array(obj) || is_tuple(obj));
        if (is("Sized"))
            return holds || has("__len__");
        if (is("Container"))
            return holds || has("__contains__");
        if (is("Collection"))
            return holds || (has("__len__") && has("__contains__") && has("__iter__"));
        return is("Reversible") && (dict || sequence || has("__reversed__"));
    }

    ZEN_SMALL_END
    /* Is obj of the class `cls`, of a builtin type (its function: isinstance(1, int), or its name, which is what type(1)
    ** gives), or of one in a tuple of them? -1: cls is none of these. */
    static int py_isinstance_one(VM *vm, Value obj, Value cls, int depth = 0)
    {
        if (is_array(cls) && depth < 32)
        {
            int r = 0;
            for (int32_t i = 0; i < arr_count(as_array(cls)) && r == 0; i++)
                r = py_isinstance_one(vm, obj, as_array(cls)->data[i], depth + 1);
            return r;
        }
        if (is_nil(cls) && depth > 0) /* the None of `int | None` */
            return is_nil(obj);
        if (is_class(cls))
        {
            ObjClass *target = as_class(cls);
            if (!target->parent && target->sealed && !strcmp(target->name->chars, "object")) return 1; /* everything is one */
            for (ObjClass *k = is_instance(obj) ? as_instance(obj)->klass : nullptr; k; k = k->parent)
                if (k == target) return 1;
            return target->num_fields == 0 && target->methods &&
                   map_find_string(target->methods, intern_string(&vm->get_gc(), "__protocol__", 12)) >= 0 &&
                   follows_protocol(vm, obj, target->name->chars);
        }
        if (is_string(cls) || (is_native(cls) && as_native(cls)->name))
        {
            const char *n = is_string(cls) ? as_string(cls)->chars : as_native(cls)->name->chars;
            if (!strcmp(n, "int")) return is_int(obj) || is_bool(obj) || VM::stands_for(obj) == STANDS_FOR_INT;
            if (!strcmp(n, "float")) return is_float(obj);
            if (!strcmp(n, "str")) return is_string(obj) || VM::stands_for(obj) == STANDS_FOR_STR;
            if (!strcmp(n, "bool")) return is_bool(obj);
            if (!strcmp(n, "list")) return is_array(obj) ? !is_tuple(obj) : VM::stands_for(obj) == STANDS_FOR_LIST;
            if (!strcmp(n, "tuple")) return is_tuple(obj) || VM::stands_for(obj) == STANDS_FOR_TUPLE;
            if (!strcmp(n, "dict")) return is_map(obj) ? !as_map(obj)->is_module : VM::stands_for(obj) == STANDS_FOR_DICT;
            if (!strcmp(n, "set") || !strcmp(n, "frozenset")) return is_set(obj);
            if (!strcmp(n, "range")) return is_range(obj);
            if (!strcmp(n, "object")) return 1;
            if (!strcmp(n, "NoneType")) return is_nil(obj);
            if (!strcmp(n, "function")) return !is_class(obj) && !is_instance(obj) && vm->is_callable(obj);
            if (!strcmp(n, "generator")) return is_fiber(obj);
            if (!strcmp(n, "type")) return is_class(obj) || (is_native(obj) && py_isinstance_one(vm, val_nil(), obj) >= 0);
            if (!strcmp(n, "Vec2")) return is_vec2(obj);
            if (!strcmp(n, "Vec3")) return is_vec3(obj);
        }
        return -1;
    }

    int zen_isinstance(VM *vm, Value obj, Value cls) { return py_isinstance_one(vm, obj, cls); }

    static int nat_isinstance(VM *vm, Value *args, int nargs)
    {
        const int r = nargs == 2 ? py_isinstance_one(vm, args[0], args[1]) : -1;
        if (r < 0)
        {
            if (nargs != 2)
                vm->runtime_error("TypeError: isinstance expected 2 arguments, got %d", nargs);
            else
                vm->runtime_error("TypeError: isinstance() arg 2 must be a type, a tuple of types, or a union");
            return -1;
        }
        args[0] = val_bool(r == 1);
        return 1;
    }

    /* The AttributeError of a value without that attribute, by kind as CPython words it */
    static int no_attribute(VM *vm, Value v, const ObjString *name)
    {
        if (is_map(v) && as_map(v)->is_module)
        {
            char text[256];
            vm->module_missing_attr_text(as_map(v), name->chars, text, (int)sizeof(text));
            vm->runtime_error("%s", text);
        }
        else if (is_class(v))
            vm->runtime_error("AttributeError: type object '%s' has no attribute '%s'", as_class(v)->name->chars, name->chars);
        else
            vm->runtime_error("AttributeError: '%s' object has no attribute '%s'", zen_type_name(v), name->chars);
        return -1;
    }

    /* The (object, name) arguments of getattr and the others */
    static bool attr_arguments(VM *vm, const char *who, Value *args, int nargs, int need)
    {
        if (nargs < need)
            vm->runtime_error("TypeError: %s expected %s%d arguments, got %d", who, need == 2 && who[0] == 'g' ? "at least " : "",
                              need, nargs);
        else if (!is_string(args[1]))
            vm->runtime_error("TypeError: attribute name must be string, not '%s'", zen_type_name(args[1]));
        else
            return true;
        return false;
    }

    /* getattr(obj, name[, default]) / hasattr(obj, name): an instance's fields,
    ** native properties and methods, as `obj.name` resolves them. */
    static int nat_getattr(VM *vm, Value *args, int nargs)
    {
        if (!attr_arguments(vm, "getattr", args, nargs, 2)) return -1;
        Value v;
        int found = nargs >= 3 ? vm->find_attr(args[0], as_string(args[1]), &v) : vm->instance_attr(args[0], as_string(args[1]), &v);
        if (found == 0 && !is_instance(args[0]) && !is_class(args[0]))
            found = vm->builtin_method_value(args[0], as_string(args[1]), &v); /* getattr("a b", "split") */
        if (found < 0) return -1;
        if (found > 0) { args[0] = v; return 1; }
        if (nargs >= 3) { args[0] = args[2]; return 1; }
        return no_attribute(vm, args[0], as_string(args[1]));
    }
    static int nat_hasattr(VM *vm, Value *args, int nargs)
    {
        if (!attr_arguments(vm, "hasattr", args, nargs, 2)) return -1;
        args[0] = val_bool(vm->instance_has_attr(args[0], as_string(args[1])) ||
                           (is_obj(args[0]) && !is_instance(args[0]) && !is_class(args[0]) &&
                            vm->builtin_type_has_method(args[0], as_string(args[1])->chars)) ||
                           (!is_instance(args[0]) && zen_has_extra_method(args[0], as_string(args[1])->chars)));
        return 1;
    }
    static int nat_setattr(VM *vm, Value *args, int nargs)
    {
        if (!attr_arguments(vm, "setattr", args, nargs, 3)) return -1;
        int stored = vm->instance_set_attr(args[0], as_string(args[1]), args[2]);
        if (stored < 0) return -1;
        if (stored == 0) return no_attribute(vm, args[0], as_string(args[1]));
        args[0] = val_nil();
        return 1;
    }
    static int nat_delattr(VM *vm, Value *args, int nargs)
    {
        if (!attr_arguments(vm, "delattr", args, nargs, 2)) return -1;
        int deleted = vm->instance_delete_attr(args[0], as_string(args[1]));
        if (deleted < 0) return -1;
        if (deleted == 0) return no_attribute(vm, args[0], as_string(args[1]));
        args[0] = val_nil();
        return 1;
    }
    static int nat_issubclass(VM *vm, Value *args, int nargs)
    {
        if (nargs < 2 || !(is_class(args[0]) || is_native(args[0])))
        {
            vm->runtime_error("TypeError: issubclass() arg 1 must be a class");
            return -1;
        }
        bool result = false;
        const int count = is_array(args[1]) ? arr_count(as_array(args[1])) : 1;
        for (int i = 0; i < count && !result; i++)
        {
            const Value target = is_array(args[1]) ? as_array(args[1])->data[i] : args[1];
            if (py_isinstance_one(vm, val_nil(), target) < 0)
            {
                vm->runtime_error("TypeError: issubclass() arg 2 must be a class, a tuple of classes, or a union");
                return -1;
            }
            const char *name = is_class(target) ? as_class(target)->name->chars
                               : is_native(target) ? as_native(target)->name->chars : as_string(target)->chars;
            result = !strcmp(name, "object");
            if (is_native(args[0]) && as_native(args[0])->name) /* a builtin type */
                result |= !strcmp(name, as_native(args[0])->name->chars) ||
                          (!strcmp(name, "int") && !strcmp(as_native(args[0])->name->chars, "bool"));
            for (ObjClass *k = is_class(args[0]) && is_class(target) ? as_class(args[0]) : nullptr; k && !result; k = k->parent)
                result = k == as_class(target);
        }
        args[0] = val_bool(result);
        return 1;
    }

    /* id(x): the address of an object, as in CPython. A number, None and a bool have none: an odd one made from the value,
    ** so that `id(a) == id(b)` still says what `a is b` says. */
    static int nat_id(VM *vm, Value *args, int nargs)
    {
        if (!one_argument(vm, "id", nargs))
            return -1;
        const Value v = args[0];
        uint64_t n = 0;
        if (is_obj(v))
            n = (uint64_t)(uintptr_t)v.as.obj;
        else if (is_int(v))
            n = ((uint64_t)v.as.integer << 3) | 1;
        else if (is_bool(v))
            n = v.as.boolean ? 0x1003 : 0x2003;
        else if (is_nil(v))
            n = 0x3003;
        else
        {
            memcpy(&n, &v.as, sizeof n < sizeof v.as ? sizeof n : sizeof v.as);
            n |= 5;
        }
        args[0] = val_int((int64_t)(n & (uint64_t)INT64_MAX));
        return 1;
    }

    ZEN_SMALL_BEGIN
    /* vars(obj): a new dict with what the instance (or the module) holds; writing to it changes nothing in obj. */
    bool zen_vars(VM *vm, Value subject, Value *result)
    {
        GC *gc = &vm->get_gc();
        ObjMap *out = new_map(gc);
        if (is_instance(subject))
        {
            const ObjInstance *inst = as_instance(subject);
            const ObjClass *k = inst->klass;
            for (int32_t i = 0; i < inst->num_fields && i < k->num_fields; i++)
            {
                const Value v = inst->fields[i];
                if (!k->field_names[i] || is_missing_field(v))
                    continue;
                if (i < k->num_field_defaults && !is_unset_default(k->field_defaults[i]) && !is_missing_field(k->field_defaults[i]) && v.type == k->field_defaults[i].type &&
                    values_equal(v, k->field_defaults[i]))
                    continue; /* still what the class body gave it: a class variable */
                map_set(gc, out, val_obj((Obj *)k->field_names[i]), v);
            }
        }
        else if (is_map(subject) && as_map(subject)->is_module)
        {
            if (!zen_map_fill(vm, out, subject))
                return false;
        }
        else
        {
            vm->runtime_error("TypeError: vars() argument must have __dict__ attribute");
            return false;
        }
        *result = val_obj((Obj *)out);
        return true;
    }

    ZEN_SMALL_END
    static int nat_vars(VM *vm, Value *args, int nargs)
    {
        if (nargs == 1)
            return zen_vars(vm, args[0], &args[0]) ? 1 : -1;
        vm->runtime_error("TypeError: vars() without an object is not supported: a function's variables have no dict");
        return -1;
    }

    /* =========================================================
    ** format(fmt, ...) → string
    **
    ** C-style format: %d %i %u %x %X %o %f %e %g %s %c %%
    ** Width/precision: %10d %-8s %.2f %04x
    ** ========================================================= */
    /* a, b = seq in a sandbox: the length of seq must be what the targets take. */
    static int nat_unpack_check(VM *vm, Value *args, int nargs)
    {
        (void)nargs;
        if (!is_int(args[1]))
            return 1;
        const int64_t want = args[1].as.integer;
        int64_t got = -1;
        if (is_array(args[0])) got = arr_count(as_array(args[0]));
        else if (is_string(args[0])) got = as_string(args[0])->length;
        if (got < 0 || got == want)
            return 1;
        if (got > want)
            vm->runtime_error("ValueError: too many values to unpack (expected %lld)", (long long)want);
        else
            vm->runtime_error("ValueError: not enough values to unpack (expected %lld, got %lld)", (long long)want, (long long)got);
        return -1;
    }

    /* f(**mapping): copies the entries into the keyword map the call is building. */
    static int nat_kwupdate(VM *vm, Value *args, int nargs)
    {
        (void)nargs;
        ObjMap *dst = as_map(args[0]);
        ObjMap *src = vm->mapping_of(args[1]);
        if (!src)
        {
            if (!vm->had_error())
                vm->runtime_error("TypeError: argument after ** must be a mapping, not %s", zen_type_name(args[1]));
            return -1;
        }
        GC *gc = &vm->get_gc();
        for (int32_t i = 0; i < src->capacity; i++)
        {
            if (src->nodes[i].hash == 0xFFFFFFFFu)
                continue;
            if (!is_string(src->nodes[i].key))
            {
                vm->runtime_error("TypeError: keywords must be strings");
                return -1;
            }
            if (map_contains(dst, src->nodes[i].key))
            {
                vm->runtime_error("TypeError: got multiple values for keyword argument '%s'", as_string(src->nodes[i].key)->chars);
                return -1;
            }
            map_set(gc, dst, src->nodes[i].key, src->nodes[i].value);
        }
        return 0;
    }

    /* __method_kind__(method, kind): emitted after a @staticmethod (1) / @classmethod (2) is set on its class. */
    static int nat_method_kind(VM *, Value *args, int nargs)
    {
        if (nargs == 2 && is_closure(args[0]) && is_int(args[1]))
            as_closure(args[0])->func->method_kind = (uint8_t)to_integer(args[1]);
        return 0;
    }

    /* __cls_of__(x): the prologue of a @classmethod. An instance gives its class; a class (Cls.m(), super().m())
    ** stays. */
    static int nat_cls_of(VM *, Value *args, int nargs)
    {
        if (nargs == 1 && is_instance(args[0]))
            args[0] = val_obj((Obj *)as_instance(args[0])->klass);
        return 1;
    }

    ZEN_SMALL_BEGIN
    /* For a class whose parent the compiler did not know (class_layout_open_). `(cls)` gives it the parent's
    ** slots, which the parent's methods index; `(cls, name, value)` a class variable, in the slot of that name or a
    ** new one. */
    static int nat_class_open(VM *vm, Value *args, int nargs)
    {
        if (nargs < 1 || !is_class(args[0]))
            return 0;
        GC *gc = &vm->get_gc();
        ObjClass *klass = as_class(args[0]);
        const ObjClass *parent = klass->parent;
        if (nargs == 1)
        {
            if (!parent || klass->num_fields != 0 || parent->num_fields == 0)
                return 0;
            const int32_t n = parent->num_fields;
            klass->field_names = (ObjString **)zen_alloc(gc, sizeof(ObjString *) * (size_t)n);
            for (int32_t i = 0; i < n; i++)
            {
                klass->field_names[i] = parent->field_names[i];
                if (klass->field_names[i])
                    gc_write_barrier(gc, (Obj *)klass, (Obj *)klass->field_names[i]);
            }
            klass->num_fields = n;
            klass->first_dynamic_field = parent->first_dynamic_field;
            return 0;
        }
        if (nargs != 3 || !is_string(args[1]))
            return 0;
        ObjString *name = as_string(args[1]);
        int32_t slot = 0;
        while (slot < klass->num_fields && klass->field_names[slot] != name)
            slot++;
        if (slot == klass->num_fields)
        {
            klass->field_names = (ObjString **)zen_realloc(gc, klass->field_names, sizeof(ObjString *) * slot,
                                                           sizeof(ObjString *) * (slot + 1));
            klass->field_names[slot] = name;
            klass->num_fields = slot + 1;
            gc_write_barrier(gc, (Obj *)klass, (Obj *)name);
        }
        if (slot >= klass->first_dynamic_field)
            klass->first_dynamic_field = slot + 1;
        if (slot >= klass->num_field_defaults)
        {
            const int32_t had = klass->num_field_defaults;
            klass->field_defaults = (Value *)zen_realloc(gc, klass->field_defaults, sizeof(Value) * had,
                                                         sizeof(Value) * (slot + 1));
            for (int32_t i = had; i <= slot; i++)
                klass->field_defaults[i] = val_unset_default();
            klass->num_field_defaults = slot + 1;
        }
        const Value v = args[2];
        if (is_string(v))
            v.as.obj->flags |= OBJ_FLAG_SHARED;
        klass->field_defaults[slot] = v;
        if (v.type == VAL_OBJ)
            gc_write_barrier(gc, (Obj *)klass, v.as.obj);
        return 0;
    }

    /* from module import *  (a script module): its public names become globals. */
    static int nat_import_star(VM *vm, Value *args, int nargs)
    {
        (void)nargs;
        if (!is_map(args[0]))
            return 0;
        ObjMap *mod = as_map(args[0]);
        for (int32_t i = 0; i < mod->capacity; i++)
        {
            if (mod->nodes[i].hash == 0xFFFFFFFFu || !is_string(mod->nodes[i].key))
                continue;
            ObjString *name = as_string(mod->nodes[i].key);
            if (name->length == 0 || name->chars[0] == '_')
                continue;
            vm->def_global(name->chars, mod->nodes[i].value);
        }
        return 0;
    }

    ZEN_SMALL_END
    static int nat_format_spec(VM *vm, Value *args, int nargs)
    {
        /* A third argument is the !r / !s conversion of an f-string field. */
        if (nargs < 1 || nargs > 3 || (nargs >= 2 && !is_string(args[1])) || (nargs == 3 && !is_string(args[2])))
        {
            vm->runtime_error("TypeError: format() argument 2 must be str");
            return -1;
        }
        if (nargs == 3)
        {
            ct::String text;
            zen_append_value(vm, text, args[0], safe_string_chars(args[2])[0] != 's');
            if (vm->had_error())
                return -1;
            args[0] = val_obj((Obj *)vm->make_string(text.c_str(), (int)text.size()));
        }
        Value r;
        if (nargs >= 2)
            r = zen_format_value(vm, args[0], as_string(args[1])->chars, as_string(args[1])->length);
        else
            r = zen_format_value(vm, args[0], "", 0);
        if (vm->had_error())
            return -1;
        args[0] = r;
        return 1;
    }

    ZEN_SMALL_BEGIN
    /* "%-8.3s" of UTF-8 text as Python counts it: precision and width in
    ** characters (code points), not bytes. spec is "%[flags][width][.prec]x".
    ** Returns the byte length of the text part and the pads to put around it. */
    static void pct_text_layout(const char *spec, const char *sv, int sl, int *take, int *lpad, int *rpad)
    {
        const char *q = spec + 1;
        bool left = false;
        while (*q == '-' || *q == '+' || *q == '0' || *q == ' ' || *q == '#')
            left |= *q++ == '-';
        int64_t width = 0, prec = -1;
        while (*q >= '0' && *q <= '9' && width < 0x7FFFFFFF)
            width = width * 10 + (*q++ - '0');
        if (*q == '.')
        {
            prec = 0;
            for (q++; *q >= '0' && *q <= '9' && prec < 0x7FFFFFFF; q++)
                prec = prec * 10 + (*q - '0');
        }
        int bytes = 0;
        int64_t chars = 0;
        while (bytes < sl && (prec < 0 || chars < prec))
        {
            bytes++;
            while (bytes < sl && ((unsigned char)sv[bytes] & 0xC0) == 0x80)
                bytes++;
            chars++;
        }
        const int64_t pad = width > chars ? width - chars : 0;
        *take = bytes;
        *lpad = left ? 0 : (int)pad;
        *rpad = left ? (int)pad : 0;
    }

    ZEN_SMALL_END
    /* consumed: how many of args the printf-style form used, nargs when it is not that form. percent: `fmt % args`,
    ** always the printf-style form. */
    static int format_impl(VM *vm, Value *args, int nargs, int *consumed, bool percent = false)
    {
        *consumed = nargs;
        /* format(value, spec) as in Python; a leading string holding '%' is
        ** the printf-style form below. */
        if (!percent && nargs >= 1 && nargs <= 2 &&
            (!is_string(args[0]) || nargs == 1 ||
             (is_string(args[1]) && !memchr(as_string(args[0])->chars, '%', (size_t)as_string(args[0])->length))))
            return nat_format_spec(vm, args, nargs);
        if (nargs < 1 || !is_string(args[0]))
        {
            vm->runtime_error("format() expects (fmt_string, ...).");
            return -1;
        }

        ObjString *fmt = as_string(args[0]);
        const char *p = fmt->chars;
        const char *end = p + fmt->length;
        int arg_idx = 1; /* next arg to consume */

        /* Output buffer */
        int cap = 256;
        int len = 0;
        char *out = (char *)checked(malloc((size_t)cap), (size_t)cap);
        int64_t number = 0;

        /* false: the result would pass 2**31 - 1 bytes, or no memory */
        auto grow = [&](int need) {
            if ((int64_t)len + need > 0x7FFFFFFF)
                return false;
            if (len + need > cap)
            {
                int64_t c = cap;
                while (c < len + need)
                    c *= 2;
                cap = c > 0x7FFFFFFF ? 0x7FFFFFFF : (int)c;
                char *grown = (char *)realloc(out, (size_t)cap);
                if (!grown)
                    return false;
                out = grown;
            }
            return true;
        };
        /* snprintf's output: tmp_small, or the heap when it is longer (a width over 127) */
        char tmp_small[128];
        char *tmp = tmp_small;
        size_t tmp_cap = sizeof tmp_small;
#define FMT_TMP(...) FMT_WITH(snprintf, __VA_ARGS__)
#define FMT_WITH(print_, ...)                                         \
    do                                                                \
    {                                                                 \
        n = print_(tmp, tmp_cap, __VA_ARGS__);                        \
        if (n < 0)                                                    \
            goto too_large;                                           \
        if (n >= (int)tmp_cap)                                        \
        {                                                             \
            tmp = (char *)malloc((size_t)n + 1);                      \
            if (!tmp)                                                 \
            {                                                         \
                tmp = tmp_small;                                      \
                goto too_large;                                       \
            }                                                         \
            tmp_cap = (size_t)n + 1;                                  \
            n = print_(tmp, tmp_cap, __VA_ARGS__);                    \
        }                                                             \
    } while (0)

        while (p < end)
        {
            if (*p != '%')
            {
                if (!grow(1))
                    goto too_large;
                out[len++] = *p++;
                continue;
            }
            p++; /* skip '%' */
            if (p >= end)
                goto incomplete;

            /* %% → literal % */
            if (*p == '%')
            {
                if (!grow(1))
                    goto too_large;
                out[len++] = '%';
                p++;
                continue;
            }

            /* Parse flags: -, +, 0, space, # */
            char spec[32];
            int si = 0;
            spec[si++] = '%';

            while (p < end && (*p == '-' || *p == '+' || *p == '0' || *p == ' ' || *p == '#'))
            {
                if (si < 28)
                    spec[si++] = *p;
                p++;
            }
            /* The next argument in the place of a '*': its digits go in the spec. False: the error is set. */
            const auto star = [&](bool width) {
                p++;
                const Value v = arg_idx < nargs ? args[arg_idx] : val_nil();
                if (!is_int(v) && !is_bool(v))
                {
                    vm->runtime_error(arg_idx < nargs ? "TypeError: * wants int" : "TypeError: not enough arguments for format string");
                    return false;
                }
                arg_idx++;
                int64_t given = to_integer(v);
                if (given < 0 && width && si < 28)
                    spec[si++] = '-';
                if (given > 0x7FFFFFFF || given < -0x7FFFFFFF)
                {
                    vm->runtime_error(width ? "OverflowError: Python int too large to convert to C long" : "ValueError: precision too big");
                    return false;
                }
                given = given < 0 ? width ? -given : 0 : given;
                char digits[16];
                const int count = int_to_cstr(given, digits);
                for (int i = 0; i < count && si < 28 && (given || !width); i++)
                    spec[si++] = digits[i];
                return true;
            };
            /* Width */
            number = 0;
            if (p < end && *p == '*' && !star(true))
            {
                free(out);
                return -1;
            }
            while (p < end && *p >= '0' && *p <= '9')
            {
                if (si < 28)
                    spec[si++] = *p;
                number = number * 10 + (*p - '0');
                if (number > 0x7FFFFFFF)
                {
                    free(out);
                    vm->runtime_error("ValueError: width too big");
                    return -1;
                }
                p++;
            }
            /* Precision */
            if (p < end && *p == '.')
            {
                if (si < 28)
                    spec[si++] = *p;
                p++;
                number = 0;
                if (p < end && *p == '*' && !star(false))
                {
                    free(out);
                    return -1;
                }
                while (p < end && *p >= '0' && *p <= '9')
                {
                    if (si < 28)
                        spec[si++] = *p;
                    number = number * 10 + (*p - '0');
                    if (number > 0x7FFFFFFF)
                    {
                        free(out);
                        vm->runtime_error("ValueError: precision too big");
                        return -1;
                    }
                    p++;
                }
            }

            if (p >= end)
                goto incomplete;

            char conv = *p++;
            spec[si++] = conv;
            spec[si] = '\0';

            int n = 0;

            switch (conv)
            {
            case 'd':
            case 'i':
            case 'u':
            case 'x':
            case 'X':
            case 'o':
            {
                if (arg_idx >= nargs)
                {
                    free(out);
                    vm->runtime_error("TypeError: not enough arguments for format string (%%%c)", conv);
                    return -1;
                }
                {
                    const bool hex_oct = conv == 'x' || conv == 'X' || conv == 'o';
                    if (is_instance(args[arg_idx]) && call_dunder(vm, args[arg_idx], hex_oct ? "__index__" : "__int__", &args[arg_idx]) != 0 &&
                        vm->had_error())
                    {
                        free(out);
                        return -1;
                    }
                    const Value a = args[arg_idx];
                    if (!(is_int(a) || is_bool(a) || (is_float(a) && !hex_oct)))
                    {
                        free(out);
                        vm->runtime_error(hex_oct ? "TypeError: %%%c format: an integer is required, not %s"
                                                  : "TypeError: %%%c format: a real number is required, not %s",
                                          conv, zen_type_name(a));
                        return -1;
                    }
                }
                int64_t sval = is_int(args[arg_idx]) ? args[arg_idx].as.integer
                             : is_float(args[arg_idx]) ? (int64_t)args[arg_idx].as.number
                             : is_bool(args[arg_idx]) ? (args[arg_idx].as.boolean ? 1 : 0)
                             : 0;
                if (si == 2 && (conv == 'd' || conv == 'i' || conv == 'u'))
                {
                    /* plain %d: the digits straight into the output, no snprintf */
                    if (!grow(24))
                        goto too_large;
                    len += int_to_cstr(sval, out + len);
                    arg_idx++;
                    continue;
                }
                bool f_left = false, f_plus = false, f_space = false, f_zero = false, f_alt = false;
                int width = 0, prec = -1;
                const char *q = spec + 1;
                for (; *q == '-' || *q == '+' || *q == '0' || *q == ' ' || *q == '#'; q++)
                {
                    if (*q == '-') f_left = true;
                    else if (*q == '+') f_plus = true;
                    else if (*q == ' ') f_space = true;
                    else if (*q == '0') f_zero = true;
                    else f_alt = true;
                }
                for (; *q >= '0' && *q <= '9'; q++)
                    width = width * 10 + (*q - '0');
                if (*q == '.')
                {
                    prec = 0;
                    for (q++; *q >= '0' && *q <= '9'; q++)
                        prec = prec * 10 + (*q - '0');
                }
                bool neg = sval < 0;
                uint64_t mag = neg ? (uint64_t)0 - (uint64_t)sval : (uint64_t)sval;
                char digits[32];
                const char *dfmt = conv == 'x' ? "%llx" : conv == 'X' ? "%llX" : conv == 'o' ? "%llo" : "%llu";
                int dn = snprintf(digits, sizeof digits, dfmt, (unsigned long long)mag);
                const char *sign = neg ? "-" : f_plus ? "+" : f_space ? " " : "";
                const char *prefix = !f_alt || conv == 'u' || conv == 'd' || conv == 'i' ? "" : conv == 'x' ? "0x" : conv == 'X' ? "0X" : "0o";
                int zeros = prec > dn ? prec - dn : 0;
                int body = (int)strlen(sign) + (int)strlen(prefix) + zeros + dn;
                if (!f_left && f_zero && width > body)
                    zeros += width - body, body = width;
                int pad = width > body ? width - body : 0;
                if (zeros > 0)
                    FMT_TMP("%*s%s%s%0*d%s%*s", f_left ? 0 : pad, "", sign, prefix, zeros, 0, digits,
                            f_left ? pad : 0, "");
                else
                    FMT_TMP("%*s%s%s%s%*s", f_left ? 0 : pad, "", sign, prefix, digits, f_left ? pad : 0, "");
                arg_idx++;
                break;
            }
            case 'f':
            case 'e':
            case 'E':
            case 'g':
            case 'G':
            {
                if (arg_idx >= nargs)
                {
                    free(out);
                    vm->runtime_error("TypeError: not enough arguments for format string (%%%c)", conv);
                    return -1;
                }
                if (!is_float(args[arg_idx]) && !is_int(args[arg_idx]) && !is_bool(args[arg_idx]))
                {
                    free(out);
                    vm->runtime_error("TypeError: must be real number, not %s", zen_type_name(args[arg_idx]));
                    return -1;
                }
                double val = is_float(args[arg_idx]) ? args[arg_idx].as.number
                           : is_int(args[arg_idx]) ? (double)args[arg_idx].as.integer
                           : is_bool(args[arg_idx]) ? (args[arg_idx].as.boolean ? 1.0 : 0.0)
                           : 0.0;
                FMT_WITH(c_snprintf, spec, val); /* '.' whatever the locale */
                arg_idx++;
                break;
            }
            case 's':
            case 'r':
            {
                if (arg_idx >= nargs)
                {
                    free(out);
                    vm->runtime_error("TypeError: not enough arguments for format string (%%s)");
                    return -1;
                }
                /* %s: the text print() shows; %r: repr (strings quoted) */
                ct::String pys;
                py_append_value(vm, pys, args[arg_idx], conv == 'r');
                const char *sv = pys.c_str();
                int sl = (int)pys.size();

                /* If spec is just "%s", skip snprintf overhead */
                if (si == 2)
                {
                    if (!grow(sl))
                        goto too_large;
                    memcpy(out + len, sv, (size_t)sl);
                    len += sl;
                    arg_idx++;
                    continue;
                }
                {
                    int take, lpad, rpad;
                    pct_text_layout(spec, sv, sl, &take, &lpad, &rpad);
                    if ((int64_t)lpad + take + rpad > 0x7FFFFFFF || !grow(lpad + take + rpad))
                        goto too_large;
                    memset(out + len, ' ', (size_t)lpad);
                    memcpy(out + len + lpad, sv, (size_t)take);
                    memset(out + len + lpad + take, ' ', (size_t)rpad);
                    len += lpad + take + rpad;
                }
                arg_idx++;
                continue;
            }
            case 'c':
            {
                if (arg_idx >= nargs)
                {
                    free(out);
                    vm->runtime_error("TypeError: not enough arguments for format string (%%c)");
                    return -1;
                }
                /* one character: a code point as UTF-8, or a one-character string */
                char cb[5];
                const char *cv = cb;
                int cl = 0;
                Value a = args[arg_idx];
                if (is_int(a))
                {
                    const int64_t cp = a.as.integer;
                    if (cp < 0 || cp >= 0x110000)
                    {
                        free(out);
                        vm->runtime_error("OverflowError: %%c arg not in range(0x110000)");
                        return -1;
                    }
                    if (cp < 0x80) cb[cl++] = (char)cp;
                    else if (cp < 0x800) { cb[cl++] = (char)(0xC0 | (cp >> 6)); cb[cl++] = (char)(0x80 | (cp & 0x3F)); }
                    else if (cp < 0x10000) { cb[cl++] = (char)(0xE0 | (cp >> 12)); cb[cl++] = (char)(0x80 | ((cp >> 6) & 0x3F)); cb[cl++] = (char)(0x80 | (cp & 0x3F)); }
                    else { cb[cl++] = (char)(0xF0 | (cp >> 18)); cb[cl++] = (char)(0x80 | ((cp >> 12) & 0x3F)); cb[cl++] = (char)(0x80 | ((cp >> 6) & 0x3F)); cb[cl++] = (char)(0x80 | (cp & 0x3F)); }
                }
                else
                {
                    int chars = 0;
                    if (is_string(a))
                        for (int k = 0; k < as_string(a)->length; k++)
                            chars += ((unsigned char)as_string(a)->chars[k] & 0xC0) != 0x80;
                    if (chars != 1)
                    {
                        free(out);
                        vm->runtime_error("TypeError: %%c requires int or char");
                        return -1;
                    }
                    cv = as_string(a)->chars;
                    cl = as_string(a)->length;
                }
                spec[si - 1] = 'c';
                spec[si] = '\0';
                int take, lpad, rpad;
                pct_text_layout(spec, cv, cl, &take, &lpad, &rpad);
                take = cl; /* a precision does not cut %c */
                if ((int64_t)lpad + take + rpad > 0x7FFFFFFF || !grow(lpad + take + rpad))
                    goto too_large;
                memset(out + len, ' ', (size_t)lpad);
                memcpy(out + len + lpad, cv, (size_t)take);
                memset(out + len + lpad + take, ' ', (size_t)rpad);
                len += lpad + take + rpad;
                arg_idx++;
                continue;
            }
            default:
                free(out);
                if (conv == '(')
                    vm->runtime_error("TypeError: format requires a mapping");
                else
                    vm->runtime_error("ValueError: unsupported format character '%c' (0x%x)", conv, (unsigned)(unsigned char)conv);
                return -1;
            }

            /* every conversion but %s writes a character: none means snprintf ran out of memory */
            if (n <= 0 && conv != 's')
                goto too_large;
            if (n > 0)
            {
                if (!grow(n))
                    goto too_large;
                memcpy(out + len, tmp, (size_t)n);
                len += n;
            }
            if (tmp != tmp_small)
            {
                free(tmp);
                tmp = tmp_small;
                tmp_cap = sizeof tmp_small;
            }
        }

        *consumed = arg_idx;
        /* not interned, hash on first use: most formatted text is printed or joined, never a key */
        args[0] = val_obj((Obj *)create_string(&vm->get_gc(), out, len));
        free(out);
        return 1;
    incomplete:
        free(out);
        vm->runtime_error("ValueError: incomplete format");
        return -1;
    too_large:
        if (tmp != tmp_small)
            free(tmp);
        free(out);
        vm->runtime_error("MemoryError: formatted string too large");
        return -1;
#undef FMT_TMP
#undef FMT_WITH
    }

    static int nat_format(VM *vm, Value *args, int nargs)
    {
        int consumed;
        return format_impl(vm, args, nargs, &consumed);
    }

    /* =========================================================
    ** collect() → int (freed bytes)
    ** Force a garbage collection cycle.
    ** ========================================================= */
    static int nat_collect(VM *vm, Value *args, int nargs)
    {
        (void)nargs;
        GC *gc = &vm->get_gc();
        size_t before = gc->bytes_allocated;
        vm->collect_from_script();
        int64_t freed = (int64_t)(before - gc->bytes_allocated);
        args[0] = val_int(freed);
        return 1;
    }

    /* =========================================================
    ** gc pause
    ** pause() → nil
    ** ========================================================= */
    static int nat_gc_pause(VM *vm, Value *args, int nargs)
    {
        (void)args; (void)nargs;
        GC *gc = &vm->get_gc();
        gc_pause(gc);
        return 0;
    }

    /* =========================================================
    ** gc resume
    ** resume() → nil
    ** ========================================================= */
    static int nat_gc_resume(VM *vm, Value *args, int nargs)
    {
        (void)args; (void)nargs;
        GC *gc = &vm->get_gc();
        gc_resume(gc);
        return 0;
    }

    /* =========================================================
    ** mem_used() → int (bytes currently allocated by GC)
    ** ========================================================= */
    static int nat_mem_used(VM *vm, Value *args, int nargs)
    {
        (void)nargs;
        GC *gc = &vm->get_gc();
        args[0] = val_int((int64_t)gc->bytes_allocated);
        return 1;
    }

    /* =========================================================
    ** mem_info() → map { "used", "next_gc", "objects" }
    ** ========================================================= */
    static int nat_mem_info(VM *vm, Value *args, int nargs)
    {
        (void)nargs;
        GC *gc = &vm->get_gc();

        int64_t obj_count = 0;
        gc_for_each_obj(gc, [](Obj *, void *ud) { (*(int64_t *)ud)++; }, &obj_count);

        // map_set(gc, map, val_obj((Obj *)k_used), val_int((int64_t)gc->bytes_allocated));
        // map_set(gc, map, val_obj((Obj *)k_next), val_int((int64_t)gc->next_gc));
        // map_set(gc, map, val_obj((Obj *)k_objs), val_int(obj_count));

        args[0] = val_int(obj_count);
        args[1] = val_int((int64_t)gc->bytes_allocated);
        args[2] = val_int((int64_t)gc->next_gc);
        return 3;
    }

    /* =========================================================
    ** gc_tune(min_bytes, factor) → nil
    ** Out-of-range values are clamped (min >= 64 KB, factor >= 1.0).
    ** ========================================================= */
    static int nat_gc_tune(VM *vm, Value *args, int nargs)
    {
        (void)nargs;
        if (!(is_int(args[0]) || is_float(args[0])) || !(is_int(args[1]) || is_float(args[1])))
        {
            vm->runtime_error("gc_tune(min_bytes, factor) expects two numbers");
            return -1;
        }
        double mn = is_int(args[0]) ? (double)args[0].as.integer : args[0].as.number;
        double f = is_int(args[1]) ? (double)args[1].as.integer : args[1].as.number;
        size_t min_bytes = mn <= 0 ? 0 : (mn >= 1e15 ? (size_t)1e15 : (size_t)mn);
        vm->set_gc_tuning(min_bytes, (float)f);
        return 0;
    }

    /* =========================================================
    ** gc_stats() → map { bytes, next_gc, objects, collections,
    **                    min_threshold, grow_factor }
    ** next_gc is the pending threshold (the saved one while paused, which is
    ** always the case inside a native call).
    ** ========================================================= */
    static int nat_gc_stats(VM *vm, Value *args, int nargs)
    {
        (void)nargs;
        GC *gc = &vm->get_gc();
        int64_t obj_count = 0;
        gc_for_each_obj(gc, [](Obj *, void *ud) { (*(int64_t *)ud)++; }, &obj_count);

        ObjMap *m = new_map(gc);
        args[0] = val_obj((Obj *)m); /* rooted in the args window */
        size_t pending = gc->pause_depth > 0 ? gc->pause_saved_next_gc : gc->next_gc;
        struct { const char *k; Value v; } rows[] = {
            {"bytes", val_int((int64_t)gc->bytes_allocated)},
            {"next_gc", val_int((int64_t)pending)},
            {"objects", val_int(obj_count)},
            {"collections", val_int((int64_t)gc->collections)},
            {"min_threshold", val_int((int64_t)gc->min_threshold)},
            {"grow_factor", val_float((double)gc->grow_factor)},
        };
        for (auto &r : rows)
            map_set(gc, m, val_obj((Obj *)vm->make_string(r.k)), r.v);
        return 1;
    }

    /* clock() → float seconds since process start (monotonic) */
    static int nat_clock(VM *vm, Value *args, int nargs)
    {
        (void)vm; (void)nargs;
        args[0] = val_float(platform_monotonic_seconds());
        return 1;
    }
 



    /* =========================================================
    ** enumerate(iterable) → [[0,v0],[1,v1],...]
    ** ========================================================= */
    static int nat_enumerate(VM *vm, Value *args, int nargs)
    {
        GC *gc = &vm->get_gc();
        if (nargs < 1)
        {
            vm->runtime_error("TypeError: enumerate() missing required argument 'iterable'");
            return -1;
        }
        Value start_value = val_int(0);
        if (nargs >= 2)
            start_value = args[1];
        else
            kwarg_get(vm, "start", &start_value);
        if (!is_int(start_value))
        {
            vm->runtime_error("TypeError: '%s' object cannot be interpreted as an integer", zen_type_name(start_value));
            return -1;
        }
        int64_t n = start_value.as.integer;

        ObjArray *result = new_array(gc);
        const bool ok = for_each_item(vm, args[0], [&](Value item) {
            ObjArray *pair = new_tuple(gc, 2);
            array_push(gc, pair, val_int(n++));
            array_push(gc, pair, item);
            array_push(gc, result, val_obj((Obj *)pair));
            return true;
        });
        if (!ok)
            return -1;

        args[0] = val_obj((Obj *)result);
        return 1;
    }

    /* =========================================================
    ** zip(a, b, ...) → [[a0,b0],[a1,b1],...]
    ** ========================================================= */
    static int nat_zip(VM *vm, Value *args, int nargs)
    {
        GC *gc = &vm->get_gc();
        ObjArray *result = new_array(gc);
        Value strict;
        const bool check = kwarg_get(vm, "strict", &strict) && py_truthy(vm, strict);

        /* One item from each in turn, as CPython: zip(it, it) pairs neighbours, and one endless generator is fine. */
        ct::Vector<IterWalk> walks;
        for (int a = 0; a < nargs; a++)
            walks.push_back(IterWalk(args[a]));
        while (nargs > 0)
        {
            ObjArray *tuple = new_tuple(gc, nargs);
            int a = 0, r = 1;
            Value item;
            for (; a < nargs && (r = walks[(size_t)a].next(vm, &item)) > 0; a++)
                array_push(gc, tuple, item);
            if (r < 0)
                return -1;
            if (r > 0)
            {
                array_push(gc, result, val_obj((Obj *)tuple));
                continue;
            }
            if (!check)
                break;
            /* strict: argument a ended first; the ones before it gave one more, the ones after it must have ended too */
            bool longer = false;
            if (a == 0)
                for (a = 1; a < nargs && !longer; a += !longer)
                {
                    if ((r = walks[(size_t)a].next(vm, &item)) < 0)
                        return -1;
                    longer = r > 0;
                }
            if (a == nargs)
                break;
            vm->runtime_error("ValueError: zip() argument %d is %s than argument%s%d", a + 1, longer ? "longer" : "shorter",
                              a == 1 ? " " : "s 1-", a);
            return -1;
        }
        args[0] = val_obj((Obj *)result);
        return 1;
    }

    /* =========================================================
    ** map(fn, iterable, ...) → [fn(a0, b0), fn(a1, b1), ...]
    ** ========================================================= */
    static int nat_map(VM *vm, Value *args, int nargs)
    {
        if (nargs < 2)
        {
            vm->runtime_error("TypeError: map() must have at least two arguments.");
            return -1;
        }
        GC *gc = &vm->get_gc();
        const Value fn = args[0];
        ObjArray *result = new_array(gc);
        if (nargs == 2)
        {
            const bool ok = for_each_item(vm, args[1], [&](Value item) {
                const Value r = vm->call_fn(fn, &item, 1);
                if (vm->had_error())
                    return false;
                array_push(gc, result, r);
                return true;
            });
            if (!ok)
                return -1;
        }
        else
        {
            ct::Vector<IterWalk> walks;
            ct::Vector<Value> items;
            for (int a = 1; a < nargs; a++)
                walks.push_back(IterWalk(args[a]));
            items.resize(walks.size());
            for (;;)
            {
                int r = 1;
                for (size_t a = 0; a < walks.size() && r > 0; a++)
                    r = walks[a].next(vm, &items[a]);
                if (r < 0)
                    return -1;
                if (r == 0)
                    break;
                const Value v = vm->call_fn(fn, items.data(), nargs - 1);
                if (vm->had_error())
                    return -1;
                array_push(gc, result, v);
            }
        }
        args[0] = val_obj((Obj *)result);
        return 1;
    }

    /* =========================================================
    ** filter(fn, iterable) → [v for v in iterable if fn(v)]; fn None keeps the true ones
    ** ========================================================= */
    static int nat_filter(VM *vm, Value *args, int nargs)
    {
        (void)nargs;
        GC *gc = &vm->get_gc();
        const Value fn = args[0];
        ObjArray *result = new_array(gc);
        const bool ok = for_each_item(vm, args[1], [&](Value item) {
            Value r = item; /* a native fn leaves its result in its argument */
            if (!is_nil(fn))
                r = vm->call_fn(fn, &r, 1);
            if (vm->had_error())
                return false;
            const bool keep = py_truthy(vm, r);
            if (vm->had_error())
                return false;
            if (keep)
                array_push(gc, result, item);
            return true;
        });
        if (!ok)
            return -1;
        args[0] = val_obj((Obj *)result);
        return 1;
    }

    /* =========================================================
    ** Registration table
    ** ========================================================= */

    /* ---- Typed Array constructors ---- */
    /* Int8Array(n), Uint8Array(n), Float32Array([1,2,3]), etc. */

    static int nat_typed_array(VM *vm, Value *args, int nargs, BufferType btype)
    {
        if (nargs != 1) { vm->runtime_error("typed array expects 1 argument"); return -1; }
        GC *gc = &vm->get_gc();
        Value arg = args[0];

        if (is_int(arg)) {
            int64_t count64 = arg.as.integer; /* not narrowed first: 2**32 must not wrap to 0 */
            if (count64 < 0) { vm->runtime_error("buffer size must be non-negative"); return -1; }
            if (count64 > INT32_MAX / 8) { vm->runtime_error("MemoryError: buffer size too large"); return -1; }
            int32_t count = (int32_t)count64;
            ObjBuffer *buf = new_buffer(gc, btype, count);
            args[0] = val_obj((Obj *)buf);
            return 1;
        }
        if (is_array(arg)) {
            ObjArray *src = as_array(arg);
            int32_t count = arr_count(src);
            ObjBuffer *buf = new_buffer(gc, btype, count);
            for (int32_t i = 0; i < count; i++) {
                double v = 0;
                if (is_int(src->data[i])) v = (double)src->data[i].as.integer;
                else if (is_float(src->data[i])) v = src->data[i].as.number;
                buffer_set(buf, i, v);
            }
            args[0] = val_obj((Obj *)buf);
            return 1;
        }
        vm->runtime_error("typed array expects int or array argument");
        return -1;
    }

    static int nat_Int8Array(VM *vm, Value *args, int n)    { return nat_typed_array(vm, args, n, BUF_INT8); }
    static int nat_Int16Array(VM *vm, Value *args, int n)   { return nat_typed_array(vm, args, n, BUF_INT16); }
    static int nat_Int32Array(VM *vm, Value *args, int n)   { return nat_typed_array(vm, args, n, BUF_INT32); }
    static int nat_Uint8Array(VM *vm, Value *args, int n)   { return nat_typed_array(vm, args, n, BUF_UINT8); }
    static int nat_Uint16Array(VM *vm, Value *args, int n)  { return nat_typed_array(vm, args, n, BUF_UINT16); }
    static int nat_Uint32Array(VM *vm, Value *args, int n)  { return nat_typed_array(vm, args, n, BUF_UINT32); }
    static int nat_Float32Array(VM *vm, Value *args, int n) { return nat_typed_array(vm, args, n, BUF_FLOAT32); }
    static int nat_Float64Array(VM *vm, Value *args, int n) { return nat_typed_array(vm, args, n, BUF_FLOAT64); }


    /* =========================================================
    ** Python core builtins: abs, min, max, round, sum, sorted, reversed,
    ** any, all, list, tuple, set, dict, bool, repr, chr, hex, oct, bin,
    ** divmod, pow, callable. Iterables are arrays, strings (characters),
    ** maps (keys) and sets.
    ** ========================================================= */
#define ZEN_INTLIKE_V(v) ((v).type == VAL_INT || (v).type == VAL_BOOL)
    static void py_reverse(ct::Vector<Value> &v)
    {
        for (size_t i = 0, j = v.size(); i + 1 < j; i++, j--)
        {
            Value t = v[i];
            v[i] = v[j - 1];
            v[j - 1] = t;
        }
    }
    static bool py_truthy(VM *vm, Value v)
    {
        if (is_instance(v) && VM::instance_has_truth_method(v))
            return vm->instance_truth(v);
        if (is_array(v)) return arr_count(as_array(v)) > 0;
        if (is_string(v)) return as_string(v)->length > 0;
        if (is_map(v)) return as_map(v)->count > 0;
        if (is_set(v)) return as_set(v)->count > 0;
        if (is_range(v))
        {
            ObjRange *r = as_range(v);
            return r->step > 0 ? r->start < r->stop : (r->step < 0 && r->start > r->stop);
        }
        return is_truthy(v);
    }

    /* limit: stop after that many items (a generator is left where it stopped).
    ** One loop for each kind of iterable, over the step `for` and VM::iter_step take
    ** (iter_steps.h). The native runs with the collector paused, so what a generator
    ** yields stays alive in `out` until it is returned. */
    static bool py_collect(VM *vm, Value v, ct::Vector<Value> &out, const char *who, size_t limit)
    {
        if (is_array(v))
        {
            ObjArray *a = as_array(v);
            out.clear();
            out.reserve((size_t)arr_count(a));
            for (int32_t i = 0; i < arr_count(a); i++)
                out.push_back(a->data[i]);
            return true;
        }
        Value item;
        int64_t pos = 0;
        if (is_string(v))
        {
            while (out.size() < limit && iter_step_string(&vm->get_gc(), v, pos, item))
                out.push_back(item);
            return true;
        }
        if (is_map(v))
        {
            while (out.size() < limit && iter_step_table(as_map(v), pos, item) > 0)
                out.push_back(item);
            return true;
        }
        if (is_set(v))
        {
            while (out.size() < limit && iter_step_table(as_set(v), pos, item) > 0)
                out.push_back(item);
            return true;
        }
        if (is_range(v))
        {
            while (out.size() < limit && iter_step_range(as_range(v), pos, item))
                out.push_back(item);
            return true;
        }
        if (is_fiber(v))
        {
            while (out.size() < limit && vm->generator_next(as_fiber(v), &item))
                out.push_back(item);
            return !vm->had_error();
        }
        if (is_instance(v))
        {
            Value src = v, idx = val_int(0);
            while (out.size() < limit)
            {
                const int r = vm->iter_step(&src, &idx, &item);
                if (r < 0)
                    return false;
                if (r == 0)
                    break;
                if (r == 2)
                {
                    if (!is_instance(src))
                        return py_collect(vm, src, out, who, limit);
                    continue;
                }
                out.push_back(item);
            }
            return true;
        }
        Value idx = val_int(0);
        return vm->iter_step(&v, &idx, &item) == 2 && py_collect(vm, v, out, who, limit); /* a class of enum.py */
    }

    bool zen_spread_to_array(VM *vm, Value v, Value *out)
    {
        GC *gc = &vm->get_gc();
        ct::Vector<Value> items;
        gc_pause(gc);
        const bool ok = py_collect(vm, v, items, "spread", (size_t)-1);
        if (ok)
            *out = py_array_from(vm, items);
        gc_resume(gc);
        return ok;
    }

    static Value py_array_from(VM *vm, const ct::Vector<Value> &items)
    {
        GC *gc = &vm->get_gc();
        ObjArray *r = new_array(gc);
        for (const Value &x : items)
            array_push(gc, r, x);
        return val_obj((Obj *)r);
    }

    /* `a, b = seq` / `a, *m, b = seq`: the items of any iterable into count
    ** slots starting at dst (star = index of the starred one, or -1; it takes a
    ** new list). The messages are CPython's. dst may be the slot seq came from. */
    bool zen_unpack_values(VM *vm, Value seq, Value *dst, int count, int star)
    {
        GC *gc = &vm->get_gc();
        ct::Vector<Value> tmp;
        const Value *items;
        int n;
        if (is_array(seq))
        {
            items = as_array(seq)->data;
            n = arr_count(as_array(seq));
        }
        else if (is_buffer(seq))
        {
            ObjBuffer *buf = as_buffer(seq);
            for (int32_t i = 0; i < buf->count; i++)
            {
                const double d = buffer_get(buf, i);
                tmp.push_back(buf->btype >= BUF_FLOAT32 ? val_float(d) : val_int((int64_t)d));
            }
            items = tmp.data();
            n = (int)tmp.size();
        }
        else if (is_vec(seq))
        {
            tmp.push_back(val_float(seq.vx));
            tmp.push_back(val_float(seq.as.v.y));
            if (is_vec3(seq))
                tmp.push_back(val_float(seq.as.v.z));
            items = tmp.data();
            n = (int)tmp.size();
        }
        else if (is_string(seq) || is_map(seq) || is_set(seq) || is_range(seq) || is_fiber(seq) ||
                 (is_instance(seq) && vm->instance_iterable(seq)))
        {
            gc_pause(gc);
            /* without a star one more than count is enough to know it is too many */
            const bool ok = py_collect(vm, seq, tmp, "unpack", star < 0 ? (size_t)count + 1 : (size_t)-1);
            gc_resume(gc);
            if (!ok)
                return false;
            items = tmp.data();
            n = (int)tmp.size();
        }
        else
        {
            vm->runtime_error("TypeError: cannot unpack non-iterable %s object", zen_type_name(seq));
            return false;
        }
        if (star < 0 ? n != count : n < count - 1)
        {
            if (n > count && star < 0)
                vm->runtime_error("ValueError: too many values to unpack (expected %d)", count);
            else
                vm->runtime_error("ValueError: not enough values to unpack (expected %s%d, got %d)",
                                  star < 0 ? "" : "at least ", star < 0 ? count : count - 1, n);
            return false;
        }
        if (star < 0)
        {
            for (int i = 0; i < count; i++)
                dst[i] = items[i];
            return true;
        }
        const int after = count - 1 - star;
        gc_pause(gc);
        ObjArray *mid = new_array(gc);
        for (int i = star; i < n - after; i++)
            array_push(gc, mid, items[i]);
        for (int i = 0; i < star; i++)
            dst[i] = items[i];
        for (int j = 0; j < after; j++)
            dst[star + 1 + j] = items[n - after + j];
        dst[star] = val_obj((Obj *)mid);
        gc_resume(gc);
        return true;
    }

    /* str() takes __str__ and falls back to __repr__; repr() only __repr__. */
    static ZEN_NOINLINE void py_append_instance(VM *vm, ct::String &out, Value v, bool repr)
    {
        /* Calling more script code would clear the error already raised. */
        if (vm->had_error()) return;
        ObjInstance *inst = as_instance(v);
        const char *who = "__str__";
        Value r;
        if (!repr && !is_nil(inst->klass->operator_slots[VM::SLOT_STR]))
            r = vm->invoke_operator(v, VM::SLOT_STR, nullptr, 0);
        else
        {
            Value fn;
            who = "__repr__";
            if (!vm->find_instance_method(v, who, &fn))
            {
                out += '<'; out += inst->klass->name->chars; out += " object>";
                return;
            }
            r = vm->call_method(v, fn, nullptr, 0);
        }
        if (vm->had_error()) return;
        if (!is_string(r))
        {
            vm->runtime_error("TypeError: %s returned non-string (type %s)", who, zen_type_name(r));
            return;
        }
        out.append(as_string(r)->chars, (size_t)as_string(r)->length);
    }

    /* repr() of a string, quoted and escaped as CPython does it. */
    static ZEN_NOINLINE void py_append_quoted(ct::String &out, const char *s, int len)
    {
        const char quote = memchr(s, '\'', (size_t)len) && !memchr(s, '"', (size_t)len) ? '"' : '\'';
        out += quote;
        for (int i = 0; i < len; i++)
        {
            const unsigned char c = (unsigned char)s[i];
            const unsigned char next = i + 1 < len ? (unsigned char)s[i + 1] : 0;
            /* U+0080..U+00A0 and U+00AD are not printable */
            const bool high = c == 0xC2 && ((next >= 0x80 && next <= 0xA0) || next == 0xAD);
            if (c == (unsigned char)quote || c == '\\') { out += '\\'; out += (char)c; }
            else if (c == '\n') out += "\\n";
            else if (c == '\r') out += "\\r";
            else if (c == '\t') out += "\\t";
            else if (c < 0x20 || c == 0x7F || high)
            {
                char hex[8];
                snprintf(hex, sizeof hex, "\\x%02x", high ? next : c);
                out += hex;
                i += high;
            }
            else out += (char)c;
        }
        out += quote;
    }

    /* Text of a value exactly as print() shows it (repr: strings quoted). */
    static void py_append_value(VM *vm, ct::String &out, Value v, bool repr)
    {
        char buf[64];
        PrintGuard guard;
        if ((is_array(v) || is_map(v) || is_set(v)) && !guard.enter(v.as.obj))
        {
            if (PrintGuard::too_deep())
            {
                if (!vm->had_error())
                    vm->runtime_error("RecursionError: maximum recursion depth exceeded while getting the repr of an object");
                return;
            }
            out += is_tuple(v) ? "(...)" : is_array(v) ? "[...]" : "{...}";
            return;
        }
        if (is_nil(v)) out += "None";
        else if (is_bool(v)) out += v.as.boolean ? "True" : "False";
        else if (is_int(v)) out.append(buf, (size_t)int_to_cstr(v.as.integer, buf));
        else if (is_float(v)) { format_float_py(v.as.number, buf, sizeof buf); out += buf; }
        else if (is_vec(v)) { format_vec_py(v, buf, sizeof buf); out += buf; }
        else if (is_string(v))
        {
            ObjString *str = as_string(v);
            if (repr)
                py_append_quoted(out, str->chars, str->length);
            else
                out.append(str->chars, (size_t)str->length);
        }
        else if (is_array(v))
        {
            ObjArray *a = as_array(v);
            const bool tuple = is_tuple(v);
            out += tuple ? '(' : '[';
            for (int32_t i = 0; i < arr_count(a); i++)
            {
                if (i) out += ", ";
                py_append_value(vm, out, a->data[i], true);
            }
            if (tuple && arr_count(a) == 1)
                out += ',';
            out += tuple ? ')' : ']';
        }
        else if (is_map(v))
        {
            ObjMap *m = as_map(v);
            out += '{';
            bool first = true;
            for (int32_t i = 0; i < m->capacity; i++)
            {
                if (m->nodes[i].hash == 0xFFFFFFFFu) continue;
                if (!first) out += ", ";
                first = false;
                py_append_value(vm, out, m->nodes[i].key, true);
                out += ": ";
                py_append_value(vm, out, m->nodes[i].value, true);
            }
            out += '}';
        }
        else if (is_set(v))
        {
            ObjSet *st = as_set(v);
            if (st->count == 0) { out += "set()"; return; }
            out += '{';
            bool first = true;
            for (int32_t i = 0; i < st->capacity; i++)
            {
                if (st->nodes[i].hash == 0xFFFFFFFFu) continue;
                if (!first) out += ", ";
                first = false;
                py_append_value(vm, out, st->nodes[i].key, true);
            }
            out += '}';
        }
        else if (is_instance(v)) py_append_instance(vm, out, v, repr);
        else if (is_class(v)) { out += "<class '"; out += as_class(v)->name->chars; out += "'>"; }
        else if (is_bound_method(v))
        {
            ObjBoundMethod *bm = as_bound_method(v);
            ObjString *mn = is_closure(bm->method) ? as_closure(bm->method)->func->name
                          : is_native(bm->method) ? as_native(bm->method)->name : nullptr;
            out += "<bound method ";
            /* script methods are already named "Class.name"; natives are bare */
            if (is_instance(bm->receiver) && !(mn && strchr(mn->chars, '.')))
            { out += as_instance(bm->receiver)->klass->name->chars; out += '.'; }
            out += mn ? mn->chars : "?";
            out += '>';
        }
        else if (is_range(v))
        {
            const ObjRange *r = (const ObjRange *)v.as.obj;
            char rb[80];
            if (r->step == 1) snprintf(rb, sizeof rb, "range(%lld, %lld)", (long long)r->start, (long long)r->stop);
            else snprintf(rb, sizeof rb, "range(%lld, %lld, %lld)", (long long)r->start, (long long)r->stop, (long long)r->step);
            out += rb;
        }
        else if (is_native(v) && as_native(v)->name)
        {
            const char *name = as_native(v)->name->chars;
            out += is_builtin_type_name(name) ? "<class '" : "<built-in function ";
            out += name;
            out += is_builtin_type_name(name) ? "'>" : ">";
        }
        else out += "<object>";
    }

    void zen_append_value(VM *vm, ct::String &out, Value v, bool repr)
    {
        py_append_value(vm, out, v, repr);
    }

    static int nat_repr(VM *vm, Value *args, int nargs)
    {
        if (!one_argument(vm, "repr", nargs))
            return -1;
        ct::String out;
        py_append_value(vm, out, args[0], true);
        args[0] = val_obj((Obj *)vm->make_string(out.c_str(), (int)out.size()));
        return 1;
    }

    int VM::debug_value_text(Value value, char *out, int capacity)
    {
        if (!out || capacity <= 0)
            return 0;
        ct::String text;
        const bool failed = had_error_;
        had_error_ = false;
        py_append_value(this, text, value, true);
        had_error_ = failed;
        const int length = (int)text.size() < capacity - 1 ? (int)text.size() : capacity - 1;
        memcpy(out, text.c_str(), (size_t)length);
        out[length] = '\0';
        return length;
    }

    static int nat_abs(VM *vm, Value *args, int nargs)
    {
        if (nargs < 1) { one_argument(vm, "abs", 0); return -1; }
        Value v = args[0];
        if (is_int(v))
        {
            if (v.as.integer == INT64_MIN)
            {
                vm->runtime_error("OverflowError: abs() of the smallest 64-bit integer does not fit in 64 bits");
                return -1;
            }
            args[0] = val_int(v.as.integer < 0 ? -v.as.integer : v.as.integer);
        }
        else if (is_float(v)) args[0] = val_float(fabs(v.as.number));
        else if (is_bool(v)) args[0] = val_int(v.as.boolean ? 1 : 0);
        else
        {
            const int done = call_dunder(vm, v, "__abs__", &args[0]);
            if (done == 0)
                vm->runtime_error("TypeError: bad operand type for abs(): '%s'", zen_type_name(v));
            return done > 0 ? 1 : -1;
        }
        return 1;
    }

    static int nat_minmax(VM *vm, Value *args, int nargs, bool want_max)
    {
        if (nargs < 1)
        {
            vm->runtime_error("TypeError: %s expected at least 1 argument, got 0", want_max ? "max" : "min");
            return -1;
        }
        /* max(a, b, ...) of plain numbers, no keywords: no list, no calls. Ints beyond 2^53 are
        ** not exact as doubles, so those take the general path. */
        if (nargs >= 2 && !vm->kwargs())
        {
            bool plain = true;
            for (int i = 0; i < nargs && plain; i++)
            {
                if (is_float(args[i]))
                    continue;
                plain = is_int(args[i]) && (uint64_t)(args[i].as.integer + (1LL << 53)) <= (uint64_t)(1LL << 54);
            }
            if (plain)
            {
                double best = is_float(args[0]) ? args[0].as.number : (double)args[0].as.integer;
                int best_at = 0;
                for (int i = 1; i < nargs; i++)
                {
                    const double k = is_float(args[i]) ? args[i].as.number : (double)args[i].as.integer;
                    if (want_max ? best < k : k < best)
                    {
                        best = k;
                        best_at = i;
                    }
                }
                args[0] = args[best_at];
                return 1;
            }
        }
        ct::Vector<Value> items;
        if (nargs == 1)
        {
            if (!py_collect(vm, args[0], items, want_max ? "max" : "min")) return -1;
        }
        else
            items.assign(args, args + nargs);
        Value dflt;
        if (items.empty())
        {
            if (kwarg_get(vm, "default", &dflt)) { args[0] = dflt; return 1; }
            vm->runtime_error("ValueError: %s() iterable argument is empty", want_max ? "max" : "min");
            return -1;
        }
        Value keyfn;
        bool has_key = kwarg_get(vm, "key", &keyfn) && !is_nil(keyfn);
        Value best = items[0];
        Value best_key = best;
        /* a native key leaves its result in its argument: it gets a copy */
        if (has_key) { Value arg = best; best_key = vm->call_fn(keyfn, &arg, 1); if (vm->had_error()) return -1; }
        for (size_t i = 1; i < items.size(); i++)
        {
            Value k = items[i];
            if (has_key) { Value arg = items[i]; k = vm->call_fn(keyfn, &arg, 1); if (vm->had_error()) return -1; }
            const int better = want_max ? zen_order(vm, best_key, k, false) : zen_order(vm, k, best_key, false);
            if (better < 0) return -1;
            if (better) { best = items[i]; best_key = k; }
        }
        args[0] = best;
        return 1;
    }
    static int nat_min(VM *vm, Value *args, int nargs) { return nat_minmax(vm, args, nargs, false); }
    static int nat_max(VM *vm, Value *args, int nargs) { return nat_minmax(vm, args, nargs, true); }

    static int nat_round(VM *vm, Value *args, int nargs)
    {
        if (nargs < 1) { vm->runtime_error("TypeError: round() missing required argument 'number' (pos 1)"); return -1; }
        if (!is_numeric_like(args[0]))
        {
            const Value self = args[0];
            const int done = call_dunder(vm, self, "__round__", &args[0], nargs >= 2 && !is_nil(args[1]) ? &args[1] : nullptr);
            if (done == 0)
                vm->runtime_error("TypeError: type %s doesn't define __round__ method", zen_type_name(self));
            return done > 0 ? 1 : -1;
        }
        if (nargs >= 2 && !is_nil(args[1]) && !ZEN_INTLIKE_V(args[1]))
        {
            vm->runtime_error("TypeError: '%s' object cannot be interpreted as an integer", zen_type_name(args[1]));
            return -1;
        }
        const double x = to_number(args[0]);
        if (nargs >= 2 && !is_nil(args[1]))
        {
            const int64_t nd = to_integer(args[1]);
            if (ZEN_INTLIKE_V(args[0]))
            {
                /* an int stays exact: to 10**-nd, half to even (through a double, 2**53 + 1 lost its last digit) */
                const int64_t v = to_integer(args[0]);
                if (nd >= 0)
                {
                    args[0] = val_int(v);
                    return 1;
                }
                if (nd < -18)
                {
                    args[0] = val_int(0);
                    return 1;
                }
                int64_t p = 1;
                for (int64_t k = 0; k < -nd; k++)
                    p *= 10;
                int64_t q = v / p, r = v % p;
                if (r < 0) { r += p; q--; }
                if (r * 2 > p || (r * 2 == p && (q & 1)))
                    q++;
                int64_t out;
                if (mul_overflow_i64(q, p, &out))
                {
                    vm->runtime_error("OverflowError: round() result does not fit in a 64-bit integer");
                    return -1;
                }
                args[0] = val_int(out);
                return 1;
            }
            if (!zen_isfinite(x) || x == 0.0)
            {
                args[0] = val_float(x);
                return 1;
            }
            if (nd >= 0)
            {
                /* printf rounds the exact binary value, as Python does (round(2.675, 2) == 2.67, not 2.68).
                ** 340 places keep every digit a double has; the 64-byte buffer cut 1e300 to 1e+62. */
                char buf[720];
                c_snprintf(buf, sizeof buf, "%.*f", (int)(nd > 340 ? 340 : nd), x);
                args[0] = val_float(c_strtod(buf, nullptr));
                return 1;
            }
            const double scale = nd < -308 ? HUGE_VAL : pow(10.0, (double)-nd);
            const double r = nearbyint(x / scale) * scale;
            args[0] = val_float(zen_isfinite(r) ? r : copysign(0.0, x));
            return 1;
        }
        if (ZEN_INTLIKE_V(args[0]))
        {
            args[0] = val_int(to_integer(args[0]));
            return 1;
        }
        if (x != x)
        {
            vm->runtime_error("ValueError: cannot convert float NaN to integer");
            return -1;
        }
        const double r = nearbyint(x);
        if (!(r > -9223372036854775808.0 && r < 9223372036854775808.0))
        {
            vm->runtime_error("OverflowError: cannot convert float %s to a 64-bit integer", zen_isinf(x) ? "infinity" : "value");
            return -1;
        }
        args[0] = val_int((int64_t)r);
        return 1;
    }

    static int nat_sum(VM *vm, Value *args, int nargs)
    {
        if (nargs < 1) { vm->runtime_error("TypeError: sum() takes at least 1 positional argument (0 given)"); return -1; }
        Value acc = nargs >= 2 ? args[1] : val_int(0);
        if (is_string(acc))
        {
            vm->runtime_error("TypeError: sum() can't sum strings [use ''.join(seq) instead]");
            return -1;
        }
        double carry = 0.0; /* what the float additions lost, added at the end (Neumaier), as CPython does since 3.12 */
        bool own = false;   /* acc is a list made here: the next one is added in place */
        const bool ok = for_each_item(vm, args[0], [&](Value x) {
            if (ZEN_INTLIKE_V(acc) && ZEN_INTLIKE_V(x))
            {
                const int64_t a = to_integer(acc), b = to_integer(x);
                const int64_t r = (int64_t)((uint64_t)a + (uint64_t)b);
                if (((a ^ r) & (b ^ r)) < 0)
                {
                    vm->runtime_error("OverflowError: %lld + %lld does not fit in a 64-bit integer", (long long)a, (long long)b);
                    return false;
                }
                acc = val_int(r);
                return true;
            }
            if (is_numeric_like(acc) && is_numeric_like(x))
            {
                const double a = to_number(acc), b = to_number(x), t = a + b;
                if (is_float(acc) || is_float(x))
                    carry += fabs(a) >= fabs(b) ? (a - t) + b : (b - t) + a;
                acc = val_float(t);
                return true;
            }
            if (is_array(acc) && is_array(x))
            {
                GC *gc = &vm->get_gc();
                if (!own)
                {
                    ObjArray *copy = new_array(gc);
                    array_same_kind(copy, as_array(acc));
                    array_push_n(gc, copy, as_array(acc)->data, arr_count(as_array(acc)));
                    acc = val_obj((Obj *)copy);
                    own = true;
                }
                array_push_n(gc, as_array(acc), as_array(x)->data, arr_count(as_array(x)));
                return true;
            }
            if (is_float(acc) && carry != 0.0 && zen_isfinite(carry)) /* an object takes over: it gets the exact float so far */
            {
                acc = val_float(acc.as.number + carry);
                carry = 0.0;
            }
            Value next;
            const int done = call_dunders(vm, acc, x, "__add__", "__radd__", &next);
            if (done == 0 && is_array(acc))
                vm->runtime_error("TypeError: can only concatenate list (not \"%s\") to list", zen_type_name(x));
            else if (done == 0)
                vm->runtime_error("TypeError: unsupported operand type(s) for +: '%s' and '%s'", zen_type_name(acc), zen_type_name(x));
            acc = next;
            own = false;
            return done > 0;
        });
        if (!ok) return -1;
        if (is_float(acc) && carry != 0.0 && zen_isfinite(carry))
            acc = val_float(acc.as.number + carry);
        args[0] = acc;
        return 1;
    }

    /* A new list sorted by list.sort (VM::sort_list): the same fast paths for numbers and strings,
    ** and the keys kept where the collector sees them. */
    static int nat_sorted(VM *vm, Value *args, int nargs)
    {
        if (nargs < 1) { vm->runtime_error("TypeError: sorted expected 1 argument, got 0"); return -1; }
        ct::Vector<Value> items;
        if (!py_collect(vm, args[0], items, "sorted")) return -1;
        Value kv;
        bool reverse = (nargs >= 2 && py_truthy(vm, args[1])) || (kwarg_get(vm, "reverse", &kv) && py_truthy(vm, kv));
        Value keyfn;
        if (!kwarg_get(vm, "key", &keyfn))
            keyfn = val_nil();
        args[0] = py_array_from(vm, items);
        if (!vm->sort_list(as_array(args[0]), keyfn, reverse)) return -1;
        return 1;
    }

    ZEN_SMALL_BEGIN
    static int nat_reversed(VM *vm, Value *args, int nargs)
    {
        if (!one_argument(vm, "reversed", nargs)) return -1;
        ct::Vector<Value> items;
        const Value v = args[0];
        if (is_instance(v))
        {
            const int done = call_dunder(vm, v, "__reversed__", &args[0]);
            if (done != 0)
                return done > 0 && py_collect(vm, args[0], items, "reversed") ? (args[0] = py_array_from(vm, items), 1) : -1;
            Value n, item, at;
            const int sized = call_dunder(vm, v, "__len__", &n);
            if (sized < 0)
                return -1;
            if (sized > 0 && is_int(n) && vm->find_instance_method(v, "__getitem__", &at))
            {
                for (int64_t i = n.as.integer - 1; i >= 0; i--)
                {
                    at = val_int(i);
                    if (call_dunder(vm, v, "__getitem__", &item, &at) < 0)
                        return -1;
                    items.push_back(item);
                }
                args[0] = py_array_from(vm, items);
                return 1;
            }
        }
        if (is_instance(v) || is_set(v) || is_fiber(v))
        {
            vm->runtime_error("TypeError: '%s' object is not reversible", zen_type_name(v));
            return -1;
        }
        if (!py_collect(vm, args[0], items, "reversed")) return -1;
        py_reverse(items);
        args[0] = py_array_from(vm, items);
        return 1;
    }

    ZEN_SMALL_END
    /* any() and all() stop at the item that decides, so an endless generator is fine. */
    static int any_all(VM *vm, Value *args, bool want)
    {
        bool found = false;
        const bool ok = for_each_item(vm, args[0], [&](Value item) {
            found = py_truthy(vm, item) == want;
            return !found && !vm->had_error();
        });
        if (!ok)
            return -1;
        args[0] = val_bool(found == want);
        return 1;
    }
    static int nat_any(VM *vm, Value *args, int nargs)
    {
        return one_argument(vm, "any", nargs) ? any_all(vm, args, true) : -1;
    }
    static int nat_all(VM *vm, Value *args, int nargs)
    {
        return one_argument(vm, "all", nargs) ? any_all(vm, args, false) : -1;
    }

    static int nat_list(VM *vm, Value *args, int nargs)
    {
        ct::Vector<Value> items;
        if (nargs >= 1 && !py_collect(vm, args[0], items, "list")) return -1;
        args[0] = py_array_from(vm, items);
        return 1;
    }
    static int nat_tuple(VM *vm, Value *args, int nargs)
    {
        if (nargs >= 1 && is_tuple(args[0]))
            return 1;
        GC *gc = &vm->get_gc();
        if (nargs >= 1 && is_array(args[0]))
        {
            const ObjArray *from = as_array(args[0]);
            ObjArray *t = new_tuple(gc, arr_count(from));
            array_push_n(gc, t, from->data, arr_count(from));
            args[0] = val_obj((Obj *)t);
            return 1;
        }
        if (nat_list(vm, args, nargs) < 0)
            return -1;
        as_array(args[0])->obj.flags |= OBJ_FLAG_TUPLE;
        return 1;
    }
    /* A script's __hash__ or __eq__ failed in the set or dict a native is filling: the error is set. */
    static bool key_failed(VM *vm)
    {
        if (!vm->key_error_)
            return false;
        vm->key_error_ = false;
        return true;
    }
    static int nat_set(VM *vm, Value *args, int nargs)
    {
        GC *gc = &vm->get_gc();
        ObjSet *st = new_set(gc);
        if (nargs >= 1 && !zen_set_fill(vm, st, args[0]))
            return -1;
        args[0] = val_obj((Obj *)st);
        return 1;
    }

    bool zen_set_fill(VM *vm, ObjSet *st, Value src)
    {
        ct::Vector<Value> items; /* copied first: src may be st, or change st */
        if (!py_collect(vm, src, items, "set"))
            return false;
        for (const Value &x : items)
            set_add(&vm->get_gc(), st, x);
        return !key_failed(vm);
    }

    ZEN_SMALL_BEGIN
    bool zen_map_fill(VM *vm, ObjMap *m, Value src)
    {
        GC *gc = &vm->get_gc();
        Value fn;
        if (is_map(src))
        {
            ObjMap *from = as_map(src);
            for (int32_t i = 0; from != m && i < from->capacity; i++)
                if (from->nodes[i].hash != 0xFFFFFFFFu)
                    map_set(gc, m, from->nodes[i].key, from->nodes[i].value);
            return !key_failed(vm);
        }
        ct::Vector<Value> items;
        if (vm->find_instance_method(src, "keys", &fn))
        {
            /* a mapping of the script's own: its keys(), each read with __getitem__ */
            const Value keys = vm->call_method(src, fn, nullptr, 0);
            if (vm->had_error() || !py_collect(vm, keys, items, "dict"))
                return false;
            if (!vm->find_instance_method(src, "__getitem__", &fn))
            {
                vm->runtime_error("TypeError: '%s' object is not subscriptable", zen_type_name(src));
                return false;
            }
            for (const Value &key : items)
            {
                Value arg = key;
                const Value v = vm->call_method(src, fn, &arg, 1);
                if (vm->had_error())
                    return false;
                map_set(gc, m, key, v);
            }
            return !key_failed(vm);
        }
        if (!py_collect(vm, src, items, "dict"))
            return false;
        ct::Vector<Value> parts;
        for (size_t n = 0; n < items.size(); n++)
        {
            const Value pair = items[n];
            const bool sequence = is_array(pair) || is_string(pair) || is_map(pair) || is_set(pair) || is_range(pair) ||
                                  is_fiber(pair) || (is_instance(pair) && vm->instance_iterable(pair));
            if (!sequence)
            {
                vm->runtime_error("TypeError: cannot convert dictionary update sequence element #%d to a sequence", (int)n);
                return false;
            }
            parts.clear();
            if (!py_collect(vm, pair, parts, "dict"))
                return false;
            if (parts.size() != 2)
            {
                vm->runtime_error("ValueError: dictionary update sequence element #%d has length %d; 2 is required", (int)n,
                                  (int)parts.size());
                return false;
            }
            map_set(gc, m, parts[0], parts[1]);
        }
        return !key_failed(vm);
    }

    ZEN_SMALL_END
    static int nat_dict(VM *vm, Value *args, int nargs)
    {
        ObjMap *m = new_map(&vm->get_gc());
        if (nargs >= 1 && !zen_map_fill(vm, m, args[0]))
            return -1;
        if (vm->kwargs() && !zen_map_fill(vm, m, val_obj((Obj *)vm->kwargs()))) /* dict(a=1, b=2) */
            return -1;
        args[0] = val_obj((Obj *)m);
        return 1;
    }
    static int nat_bool(VM *vm, Value *args, int nargs)
    {
        const bool truth = nargs >= 1 && py_truthy(vm, args[0]);
        if (vm->had_error())
            return -1;
        args[0] = val_bool(truth);
        return 1;
    }

    ZEN_SMALL_BEGIN
    static int nat_basefmt(VM *vm, Value *args, int nargs, const char *prefix, int base)
    {
        const char *name = base == 16 ? "hex" : base == 8 ? "oct" : "bin";
        if (!one_argument(vm, name, nargs))
            return -1;
        const Value v0 = args[0];
        if (call_dunder(vm, v0, "__index__", &args[0]) < 0)
            return -1;
        if (!(is_int(args[0]) || is_bool(args[0])))
        {
            vm->runtime_error("TypeError: '%s' object cannot be interpreted as an integer", zen_type_name(v0));
            return -1;
        }
        int64_t v = to_integer(args[0]);
        char digits[80];
        int n = 0;
        uint64_t u = v < 0 ? (uint64_t)(-(v + 1)) + 1 : (uint64_t)v;
        do { int d = (int)(u % (uint64_t)base); digits[n++] = (char)(d < 10 ? '0' + d : 'a' + d - 10); u /= (uint64_t)base; } while (u);
        ct::String out;
        if (v < 0) out += '-';
        out += prefix;
        while (n) out += digits[--n];
        args[0] = val_obj((Obj *)vm->make_string(out.c_str(), (int)out.size()));
        return 1;
    }
    ZEN_SMALL_END
    static int nat_hex(VM *vm, Value *args, int nargs) { return nat_basefmt(vm, args, nargs, "0x", 16); }
    static int nat_oct(VM *vm, Value *args, int nargs) { return nat_basefmt(vm, args, nargs, "0o", 8); }
    static int nat_bin(VM *vm, Value *args, int nargs) { return nat_basefmt(vm, args, nargs, "0b", 2); }

    static int nat_divmod(VM *vm, Value *args, int nargs)
    {
        if (nargs < 2) { vm->runtime_error("TypeError: divmod expected 2 arguments, got %d", nargs); return -1; }
        Value a = args[0], b = args[1];
        ct::Vector<Value> pair;
        if (ZEN_INTLIKE_V(a) && ZEN_INTLIKE_V(b))
        {
            int64_t x = to_integer(a), y = to_integer(b);
            if (y == 0) { vm->runtime_error("ZeroDivisionError: integer division or modulo by zero"); return -1; }
            int64_t q, r;
            if (y == -1)
            {
                if (x == INT64_MIN) /* traps (UB); CPython's answer does not fit in 64 bits */
                {
                    vm->runtime_error("OverflowError: integer division result too large for a 64-bit integer");
                    return -1;
                }
                q = -x;
                r = 0;
            }
            else
            {
                q = x / y; r = x % y;
                if (r != 0 && ((r < 0) != (y < 0))) { q--; r += y; }
            }
            pair.push_back(val_int(q)); pair.push_back(val_int(r));
        }
        else
        {
            if (!is_numeric_like(a) || !is_numeric_like(b))
            {
                const int done = call_dunders(vm, a, b, "__divmod__", "__rdivmod__", &args[0]);
                if (done == 0)
                    vm->runtime_error("TypeError: unsupported operand type(s) for divmod(): '%s' and '%s'", zen_type_name(a),
                                      zen_type_name(b));
                return done > 0 ? 1 : -1;
            }
            double x = to_number(a), y = to_number(b);
            if (y == 0.0) { vm->runtime_error("ZeroDivisionError: float divmod()"); return -1; }
            double r;
            const double q = float_floordiv(x, y, &r);
            pair.push_back(val_float(q)); pair.push_back(val_float(r));
        }
        args[0] = py_array_from(vm, pair);
        as_array(args[0])->obj.flags |= OBJ_FLAG_TUPLE;
        return 1;
    }

    /* (a * b) % m for int64 without a 128-bit intermediate — __int128 is a
       GCC/Clang extension, not available on MSVC. "Peasant" multiplication:
       double a and conditionally add, reducing mod m at every step so the
       running values never reach m and the doubling itself never overflows
       uint64_t (2*(m-1) < 2^64 for any m that fits in int64_t). Assumes
       0 <= a < m and b >= 0, same as the __int128 version it replaces. */
    static inline int64_t mulmod64(int64_t a_, int64_t b_, int64_t m_)
    {
        uint64_t m = (uint64_t)m_, a = (uint64_t)a_, b = (uint64_t)b_, result = 0;
        while (b > 0)
        {
            if (b & 1) { result += a; if (result >= m) result -= m; }
            a += a; if (a >= m) a -= m;
            b >>= 1;
        }
        return (int64_t)result;
    }

    static int nat_pow(VM *vm, Value *args, int nargs)
    {
        if (nargs < 2) { vm->runtime_error("TypeError: pow() missing required argument 'exp' (pos 2)"); return -1; }
        if (nargs == 2 && (is_instance(args[0]) || is_instance(args[1])))
        {
            Value r;
            const int done = call_dunders(vm, args[0], args[1], "__pow__", "__rpow__", &r);
            if (done != 0)
            {
                args[0] = r;
                return done;
            }
        }
        for (int k = 0; k < nargs && k < 3; k++)
            if (!is_numeric_like(args[k]) && !(k == 2 && is_nil(args[k])))
            {
                if (nargs == 2)
                    vm->runtime_error("TypeError: unsupported operand type(s) for ** or pow(): '%s' and '%s'",
                                      zen_type_name(args[0]), zen_type_name(args[1]));
                else
                    vm->runtime_error("TypeError: unsupported operand type(s) for ** or pow(): '%s', '%s', '%s'",
                                      zen_type_name(args[0]), zen_type_name(args[1]), zen_type_name(args[2]));
                return -1;
            }
        if (nargs >= 3 && !is_nil(args[2]))
        {
            if (!ZEN_INTLIKE_V(args[0]) || !ZEN_INTLIKE_V(args[1]) || !ZEN_INTLIKE_V(args[2]))
            {
                vm->runtime_error("TypeError: pow() 3rd argument not allowed unless all arguments are integers");
                return -1;
            }
            int64_t b = to_integer(args[0]), e = to_integer(args[1]), m = to_integer(args[2]);
            if (m == 0) { vm->runtime_error("ValueError: pow() 3rd argument cannot be 0"); return -1; }
            if (e < 0) { vm->runtime_error("ValueError: pow() with a negative exponent and a modulus is not supported"); return -1; }
            /* on |m|, then the sign of m as Python gives it; m == 1 is 0, not 1 */
            const int64_t am = m < 0 ? (m == INT64_MIN ? INT64_MAX : -m) : m;
            if (m == INT64_MIN)
            {
                vm->runtime_error("OverflowError: pow() modulus does not fit in 64 bits");
                return -1;
            }
            int64_t r = 1 % am;
            b %= am;
            if (b < 0) b += am;
            while (e > 0) { if (e & 1) r = mulmod64(r, b, am); b = mulmod64(b, b, am); e >>= 1; }
            if (m < 0 && r != 0) r -= am;
            args[0] = val_int(r);
            return 1;
        }
        if (ZEN_INTLIKE_V(args[0]) && ZEN_INTLIKE_V(args[1]) && to_integer(args[1]) >= 0)
        {
            /* by squaring, as `**`: a result past 64 bits becomes a float, as `**` does */
            int64_t b = to_integer(args[0]), e = to_integer(args[1]), r = 1;
            bool overflow = false;
            while (e > 0 && !overflow)
            {
                if ((e & 1) && mul_overflow_i64(r, b, &r)) overflow = true;
                e >>= 1;
                if (e > 0 && mul_overflow_i64(b, b, &b)) overflow = true;
            }
            if (!overflow)
            {
                args[0] = val_int(r);
                return 1;
            }
        }
        const double x = to_number(args[0]), y = to_number(args[1]);
        if (x == 0.0 && y < 0.0)
        {
            vm->runtime_error("ZeroDivisionError: 0.0 cannot be raised to a negative power");
            return -1;
        }
        const double r = pow(x, y);
        if (std::isinf(r) && std::isfinite(x) && std::isfinite(y))
        {
            vm->runtime_error("OverflowError: (34, 'Numerical result out of range')");
            return -1;
        }
        args[0] = val_float(r);
        return 1;
    }

    /* len(x) written as a call is the OP_LEN intrinsic; this is len as a
    ** value, for key=len, map(len, ...) and callable(len). */
    static int nat_len(VM *vm, Value *args, int nargs)
    {
        Value v = nargs >= 1 ? args[0] : val_nil();
        if (is_string(v)) args[0] = val_int(safe_string_len(v));
        else if (is_array(v)) args[0] = val_int(arr_count(as_array(v)));
        else if (is_map(v)) args[0] = val_int(as_map(v)->count);
        else if (is_set(v)) args[0] = val_int(as_set(v)->count);
        else if (is_buffer(v)) args[0] = val_int(as_buffer(v)->count);
        else if (is_range(v))
        {
            const uint64_t n = range_count(as_range(v));
            if (n > (uint64_t)INT64_MAX)
            {
                vm->runtime_error("OverflowError: range has more than 2**63 - 1 items");
                return -1;
            }
            args[0] = val_int((int64_t)n);
        }
        else if (is_instance(v) && !is_nil(as_instance(v)->klass->operator_slots[VM::SLOT_LEN]))
        {
            Value r = vm->invoke_operator(v, VM::SLOT_LEN, nullptr, 0);
            if (vm->had_error()) return -1;
            args[0] = r;
        }
        else
        {
            vm->runtime_error("TypeError: object of type '%s' has no len()", zen_type_name(v));
            return -1;
        }
        return 1;
    }

    static int nat_callable(VM *vm, Value *args, int nargs)
    {
        if (!one_argument(vm, "callable", nargs))
            return -1;
        Value v = args[0];
        args[0] = val_bool(vm->is_callable(v));
        return 1;
    }

    static bool unhashable_value(Value v, int depth, Value *bad)
    {
        if (is_map(v) || is_set(v) || is_buffer(v))
        {
            *bad = v;
            return true;
        }
        if (is_instance(v))
        {
            ObjClass *k = as_instance(v)->klass;
            if (is_nil(k->operator_slots[VM::SLOT_HASH]) && !is_nil(k->operator_slots[VM::SLOT_EQ]))
            {
                *bad = v;
                return true;
            }
        }
        else if (is_array(v) && depth < 32)
        {
            ObjArray *a = as_array(v);
            for (int i = 0; i < arr_count(a); i++)
                if (unhashable_value(a->data[i], depth + 1, bad))
                    return true;
        }
        return false;
    }

    /* hash(x): equal values hash equal (1, 1.0 and True alike). A list is the tuple it stands for, so it hashes by value. */
    static int nat_hash(VM *vm, Value *args, int nargs)
    {
        if (!one_argument(vm, "hash", nargs))
            return -1;
        Value v = args[0];
        Value bad;
        if (unhashable_value(v, 0, &bad))
        {
            vm->runtime_error("TypeError: unhashable type: '%s'", zen_type_name(bad));
            return -1;
        }
        /* As in Python, a number that equals an int hashes as that int, and hash(obj) is what
        ** obj.__hash__() returns (CPython turns -1 into -2 and reduces past 2**61; Zen does not). */
        if (is_int(v))
            return 1;
        if (is_bool(v))
        {
            args[0] = val_int(v.as.boolean ? 1 : 0);
            return 1;
        }
        if (is_float(v))
        {
            const double d = v.as.number;
            if (d >= -9223372036854775808.0 && d < 9223372036854775808.0 && d == (double)(int64_t)d)
            {
                args[0] = val_int((int64_t)d);
                return 1;
            }
        }
        if (is_instance(v) && !is_nil(as_instance(v)->klass->operator_slots[VM::SLOT_HASH]))
        {
            int64_t ih;
            if (!instance_hash_value(as_instance(v), &ih))
            {
                vm->key_error_ = false;
                return -1;
            }
            args[0] = val_int(ih);
            return 1;
        }
        const uint32_t h = value_key_hash(v);
        if (vm->key_error_)
        {
            vm->key_error_ = false;
            return -1;
        }
        /* The number an int key of the same hash has (244002641 undoes the factor hash_value multiplies ints by), so
        ** an object whose __hash__ returns hash("name") is looked up where the key "name" is. */
        args[0] = val_int((int64_t)(uint32_t)(h * 244002641u));
        return 1;
    }

    ZEN_SMALL_BEGIN
    /* "fmt" % rhs for OP_MOD: rhs is one value or a tuple (array) of them. */
    Value zen_percent_format(VM *vm, Value fmt, Value rhs)
    {
        ct::Vector<Value> a;
        if ((is_map(rhs) || VM::stands_for(rhs) == STANDS_FOR_DICT) && is_string(fmt) && strstr(as_string(fmt)->chars, "%("))
        {
            /* "%(name)s" % mapping: each %(name) becomes a plain % and the value joins the arguments */
            ObjMap *const named = vm->mapping_of(rhs);
            if (!named)
                return val_nil();
            ct::String rewritten;
            a.push_back(fmt);
            const char *f = as_string(fmt)->chars;
            const char *fend = f + as_string(fmt)->length;
            while (f < fend)
            {
                if (*f != '%')
                {
                    rewritten.push_back(*f++);
                    continue;
                }
                rewritten.push_back(*f++);
                if (f < fend && *f == '%')
                {
                    rewritten.push_back(*f++);
                    continue;
                }
                if (f >= fend || *f != '(')
                    continue;
                const char *close = (const char *)memchr(f, ')', (size_t)(fend - f));
                if (!close)
                {
                    vm->runtime_error("ValueError: incomplete format key");
                    return val_nil();
                }
                ObjString *key = vm->make_string(f + 1, (int)(close - f - 1));
                bool found = false;
                Value v = map_get(named, val_obj((Obj *)key), &found);
                if (!found)
                {
                    vm->runtime_error("KeyError: '%s'", key->chars);
                    return val_nil();
                }
                a.push_back(v);
                f = close + 1;
            }
            a[0] = val_obj((Obj *)vm->make_string(rewritten.c_str(), (int)rewritten.size()));
            int n = nat_format(vm, a.data(), (int)a.size());
            return n > 0 ? a[0] : val_nil();
        }
        /* up to 16 values on the C stack: a ct::Vector here was a malloc for every "%d" % x */
        Value small[17];
        Value *args = small;
        int count = 1;
        /* A list of several values still gives them one by one, as zenpy always took it; with more of them than the
        ** format reads, or with fewer than two, it is the one value it is in Python. */
        const bool spread = is_tuple(rhs) || (is_array(rhs) && arr_count(as_array(rhs)) > 1);
        const int32_t many = spread ? arr_count(as_array(rhs)) : 1;
        if (many > 16)
        {
            a.push_back(fmt);
            for (int32_t k = 0; k < many; k++)
                a.push_back(as_array(rhs)->data[k]);
            args = a.data();
            count = (int)a.size();
        }
        else
        {
            small[0] = fmt;
            if (spread)
                for (int32_t k = 0; k < many; k++)
                    small[count++] = as_array(rhs)->data[k];
            else
                small[count++] = rhs;
        }
        int consumed;
        int n = format_impl(vm, args, count, &consumed, is_string(fmt));
        if (n > 0 && consumed == 2 && consumed < count && !is_tuple(rhs))
        {
            args[0] = fmt;
            args[1] = rhs;
            count = 2;
            n = format_impl(vm, args, count, &consumed, is_string(fmt));
        }
        if (n > 0 && consumed < count && !is_map(rhs))
        {
            vm->runtime_error("TypeError: not all arguments converted during string formatting");
            return val_nil();
        }
        return n > 0 ? args[0] : val_nil();
    }

    ZEN_SMALL_END
    /* Keyword arguments of the native call in progress (vm->kwargs()). */
    static bool kwarg_get(VM *vm, const char *name, Value *out)
    {
        ObjMap *kw = vm->kwargs();
        if (!kw)
            return false;
        bool found = false;
        Value v = map_get(kw, val_obj((Obj *)vm->make_string(name)), &found);
        if (found)
            *out = v;
        return found;
    }

    /* Vec2(x, y) / Vec3(x, y, z): value-type vectors. No arguments is the
    ** zero vector; otherwise exactly 2 (3) numbers, ints converted to float. */
    static int vec_ctor(VM *vm, Value *args, int nargs, int dim)
    {
        const char *nm = dim == 3 ? "Vec3" : "Vec2";
        if (nargs != 0 && nargs != dim)
        {
            vm->runtime_error("%s() takes 0 or %d arguments, got %d", nm, dim, nargs);
            return -1;
        }
        float c[3] = {0.0f, 0.0f, 0.0f};
        for (int k = 0; k < nargs; k++)
        {
            if (!(is_int(args[k]) || is_float(args[k])))
            {
                vm->runtime_error("%s(): argument %d must be a number", nm, k + 1);
                return -1;
            }
            c[k] = (float)to_number(args[k]);
        }
        args[0] = dim == 3 ? val_vec3(c[0], c[1], c[2]) : val_vec2(c[0], c[1]);
        return 1;
    }
    static int nat_Vec2(VM *vm, Value *args, int nargs) { return vec_ctor(vm, args, nargs, 2); }
    static int nat_Vec3(VM *vm, Value *args, int nargs) { return vec_ctor(vm, args, nargs, 3); }

    /* dir(obj): the sorted names of a module, a class or an instance (fields, properties, methods and
    ** those of the parents). The names of a built-in type's methods (str, list, dict) are not listed. */
    static void dir_add(GC *gc, ObjArray *out, Value name)
    {
        if (!is_string(name))
            return;
        for (int i = 0; i < arr_count(out); i++)
            if (values_equal(out->data[i], name))
                return;
        array_push(gc, out, name);
    }

    ZEN_SMALL_BEGIN
    static void dir_add_map_keys(GC *gc, ObjArray *out, ObjMap *map)
    {
        for (int32_t i = 0; i < map->capacity; i++)
        {
            if (map->nodes[i].hash == 0xFFFFFFFFu)
                continue;
            dir_add(gc, out, map->nodes[i].key);
        }
    }

    static void dir_add_class(GC *gc, ObjArray *out, ObjClass *klass, const ObjInstance *inst = nullptr)
    {
        for (ObjClass *k = klass; k; k = k->parent)
        {
            if (k->methods)
                dir_add_map_keys(gc, out, k->methods);
            for (int i = 0; (!inst || k == klass) && i < k->num_fields; i++)
                if (k->field_names && k->field_names[i] &&
                    !is_missing_field(inst && i < inst->num_fields ? inst->fields[i]
                                         : i < k->num_field_defaults ? k->field_defaults[i] : val_nil()))
                    dir_add(gc, out, val_obj((Obj *)k->field_names[i]));
            for (int i = 0; i < k->num_props; i++)
                if (k->props[i].name)
                    dir_add(gc, out, val_obj((Obj *)k->props[i].name));
        }
    }

    static int nat_dir(VM *vm, Value *args, int nargs)
    {
        if (nargs != 1)
        {
            vm->runtime_error("TypeError: dir() takes exactly one argument (%d given)", nargs);
            return -1;
        }
        GC *gc = &vm->get_gc();
        const Value subject = args[0];
        ObjArray *out = new_array(gc);
        args[0] = val_obj((Obj *)out); /* rooted before anything else is allocated */
        if (is_map(subject) && as_map(subject)->is_module)
            dir_add_map_keys(gc, out, as_map(subject));
        else if (is_class(subject))
            dir_add_class(gc, out, as_class(subject));
        else if (is_instance(subject))
            dir_add_class(gc, out, as_instance(subject)->klass, as_instance(subject));
        else
        {
            vm->runtime_error("TypeError: dir() supports modules, classes and instances, not '%s'", zen_type_name(subject));
            return -1;
        }
        for (int i = 1; i < arr_count(out); i++) /* insertion sort: the lists are short */
        {
            Value v = out->data[i];
            int j = i - 1;
            while (j >= 0 && strcmp(as_string(out->data[j])->chars, as_string(v)->chars) > 0)
            {
                out->data[j + 1] = out->data[j];
                j--;
            }
            out->data[j + 1] = v;
        }
        return 1;
    }

    ZEN_SMALL_END
    /* __print_to__(value, out): one piece of print(..., file=out), out.write(str(value)) on whatever has a write
    ** method; out None is the standard output. */
    static int nat_print_to(VM *vm, Value *args, int)
    {
        Value write = val_nil();
        if (!is_nil(args[1]))
        {
            const int found = vm->instance_attr(args[1], vm->make_string("write"), &write);
            if (found == 0)
                vm->runtime_error("AttributeError: '%s' object has no attribute 'write'", zen_type_name(args[1]));
            if (found <= 0)
                return -1;
        }
        if (!is_string(args[0]))
        {
            ct::String text;
            zen_append_value(vm, text, args[0], false);
            if (vm->had_error())
                return -1;
            args[0] = val_obj((Obj *)vm->make_string(text.c_str(), (int)text.size()));
        }
        if (is_nil(args[1]))
            zen_write(as_string(args[0])->chars, (size_t)as_string(args[0])->length);
        else
            vm->call_fn(write, args, 1);
        return vm->had_error() ? -1 : 0;
    }

    static const NativeReg base_functions[] = {
        {"Vec2", nat_Vec2, -1},
        {"Vec3", nat_Vec3, -1},
        {"str", nat_str, 1},
        {"repr", nat_repr, 1},
        {"abs", nat_abs, 1, ZEN_NATIVE_GC_SAFE},
        {"min", nat_min, -1},
        {"max", nat_max, -1},
        {"round", nat_round, -1, ZEN_NATIVE_MAX(2)},
        {"sum", nat_sum, -1, ZEN_NATIVE_MAX(2)},
        {"sorted", nat_sorted, -1, ZEN_NATIVE_MAX(1)},
        {"reversed", nat_reversed, 1},
        {"any", nat_any, 1},
        {"all", nat_all, 1},
        {"list", nat_list, -1, ZEN_NATIVE_MAX(1)},
        {"tuple", nat_tuple, -1, ZEN_NATIVE_MAX(1)},
        {"set", nat_set, -1, ZEN_NATIVE_MAX(1)},
        {"frozenset", nat_set, -1, ZEN_NATIVE_MAX(1)}, /* a set, as a tuple is a list */
        {"dict", nat_dict, -1, ZEN_NATIVE_MAX(1)},
        {"bool", nat_bool, -1, ZEN_NATIVE_MAX(1)},
        {"chr", nat_char, 1},
        {"hex", nat_hex, 1},
        {"oct", nat_oct, 1},
        {"bin", nat_bin, 1},
        {"divmod", nat_divmod, 2},
        {"pow", nat_pow, -1, ZEN_NATIVE_MAX(3)},
        {"callable", nat_callable, 1},
        {"len", nat_len, 1},
        {"hash", nat_hash, 1},
        {"id", nat_id, 1, ZEN_NATIVE_GC_SAFE},
        {"vars", nat_vars, -1, ZEN_NATIVE_MAX(1)},
        {"getattr", nat_getattr, -1, ZEN_NATIVE_MAX(3)},
        {"hasattr", nat_hasattr, 2},
        {"setattr", nat_setattr, 3},
        {"delattr", nat_delattr, 2},
        {"issubclass", nat_issubclass, 2},
        {"int", nat_int, -1, ZEN_NATIVE_GC_SAFE | ZEN_NATIVE_MAX(2)},
        {"float", nat_float, 1, ZEN_NATIVE_GC_SAFE},
        {"char", nat_char, 1},
        {"ord", nat_ord, 1},
        {"typeof", nat_typeof, 1},
        {"isNil", nat_isNil, 1},
        {"isBool", nat_isBool, 1},
        {"isInt", nat_isInt, 1},
        {"isFloat", nat_isFloat, 1},
        {"isNumber", nat_isNumber, 1},
        {"isString", nat_isString, 1},
        {"isArray", nat_isArray, 1},
        {"isMap", nat_isMap, 1},
        {"isFunction", nat_isFunction, 1},
        {"input", nat_input, -1, ZEN_NATIVE_MAX(1)},
        {"assert", nat_assert, -1},
        {"error", nat_error, 1},
        {"range", nat_range, -1, ZEN_NATIVE_MAX(3)},
        {"type", nat_type, 1},
        {"isinstance", nat_isinstance, 2},
        {"format", nat_format, -1},
        {"__format__", nat_format_spec, -1},
        {"__print_to__", nat_print_to, 2},
        {"__kwupdate__", nat_kwupdate, 2},
        {"__unpack_check__", nat_unpack_check, 2},
        {"__import_star__", nat_import_star, 1},
        {"__class_open__", nat_class_open, -1},
        {"__method_kind__", nat_method_kind, 2},
        {"__cls_of__", nat_cls_of, 1},
        {"collect", nat_collect, 0},
        {"gc_pause", nat_gc_pause, 0},
        {"gc_resume", nat_gc_resume, 0},
        {"mem_used", nat_mem_used, 0},
        {"mem_info", nat_mem_info, 0},
        {"gc_tune", nat_gc_tune, 2},
        {"gc_stats", nat_gc_stats, 0},
        {"clock",    nat_clock,    0},
        {"enumerate", nat_enumerate, -1, ZEN_NATIVE_MAX(2)},
        {"zip",      nat_zip,      -1},
        {"map",      nat_map,      -1},
        {"filter",   nat_filter,   2},
        {"open",     zen_open_file, -1},
        {"Int8Array",    nat_Int8Array,    1},
        {"Int16Array",   nat_Int16Array,   1},
        {"Int32Array",   nat_Int32Array,   1},
        {"Uint8Array",   nat_Uint8Array,   1},
        {"Uint16Array",  nat_Uint16Array,  1},
        {"Uint32Array",  nat_Uint32Array,  1},
        {"Float32Array", nat_Float32Array, 1},
        {"Float64Array", nat_Float64Array, 1},
        {"dir",          nat_dir,          -1},
    };

    /* =========================================================
    ** Signal class — GDScript-style event system.
    **
    **   s = Signal()
    **   s.connect(callback)
    **   s.emit(args...)
    **   s.disconnect(callback)
    **   s.count()
    **
    ** Field 0 ("_listeners") = ObjArray of listener closures.
    ** GC-safe: the array is a normal field, traced automatically.
    ** ========================================================= */

    /* signal.__init__: create the listeners array in field 0 */
    static int signal_init(VM *vm, Value *args, int /*nargs*/)
    {
        ObjInstance *inst = as_instance(args[-1]);
        inst->fields[0] = val_obj((Obj *)new_array(&vm->get_gc()));
        return 0;
    }

    /* The listeners array of a Signal, or null (with the error raised) when the script left field 0 unset or
    ** replaced it: a subclass whose __init__ does not call Signal's, `s._listeners = 5`. */
    static ObjArray *signal_get_listeners(VM *vm, Value self)
    {
        ObjInstance *inst = as_instance(self);
        if (inst->num_fields < 1 || !is_array(inst->fields[0]))
        {
            vm->runtime_error("Signal: the listeners list is missing (does a subclass __init__ skip Signal.__init__?)");
            return nullptr;
        }
        return as_array(inst->fields[0]);
    }

    /* signal.connect(fn) */
    static int signal_connect(VM *vm, Value *args, int nargs)
    {
        if (nargs < 1 || (!is_closure(args[0]) && !is_native(args[0]) && !is_bound_method(args[0])))
        { vm->runtime_error("Signal.connect: expected callable"); return -1; }
        ObjArray *listeners = signal_get_listeners(vm, args[-1]);
        if (!listeners) return -1;
        array_push(&vm->get_gc(), listeners, args[0]);
        return 0;
    }

    /* signal.disconnect(fn) */
    static int signal_disconnect(VM *vm, Value *args, int nargs)
    {
        if (nargs < 1) { vm->runtime_error("Signal.disconnect: expected callable"); return -1; }
        ObjArray *listeners = signal_get_listeners(vm, args[-1]);
        if (!listeners) return -1;
        Value target = args[0];
        int count = arr_count(listeners);
        for (int i = 0; i < count; i++)
        {
            /* `sig.disconnect(self.on_x)` builds a fresh bound method, so
            ** two bound methods match when receiver and method do. */
            bool same = listeners->data[i].as.obj == target.as.obj;
            if (!same && is_bound_method(target) && is_bound_method(listeners->data[i]))
            {
                ObjBoundMethod *x = as_bound_method(listeners->data[i]);
                ObjBoundMethod *y = as_bound_method(target);
                same = x->method.as.obj == y->method.as.obj &&
                       values_equal(x->receiver, y->receiver);
            }
            if (same)
            {
                for (int j = i; j < count - 1; j++)
                    listeners->data[j] = listeners->data[j + 1];
                listeners->end--;
                args[0] = val_bool(true);
                return 1;
            }
        }
        args[0] = val_bool(false);
        return 1;
    }

    /* signal.emit(args...) — calls all listeners with forwarded args */
    static int signal_emit(VM *vm, Value *args, int nargs)
    {
        ObjArray *listeners = signal_get_listeners(vm, args[-1]);
        if (!listeners) return -1;
        /* A listener may disconnect itself or another one: the count is read again each time. */
        for (int i = 0; i < arr_count(listeners); i++)
        {
            const int before = arr_count(listeners);
            ct::Vector<Value> own; /* a native listener leaves its result in its first argument */
            for (int a = 0; a < nargs; a++)
                own.push_back(args[a]);
            vm->call_fn(listeners->data[i], own.data(), nargs);
            if (vm->had_error()) return -1;
            if (arr_count(listeners) < before)
                i -= before - arr_count(listeners); /* the ones after it moved down */
            if (i < -1)
                i = -1;
        }
        return 0;
    }

    /* signal.count() → int */
    static int signal_count(VM *vm, Value *args, int /*nargs*/)
    {
        ObjArray *listeners = signal_get_listeners(vm, args[-1]);
        if (!listeners) return -1;
        args[0] = val_int(arr_count(listeners));
        return 1;
    }

    /* signal.clear() */
    static int signal_clear(VM *vm, Value *args, int /*nargs*/)
    {
        ObjArray *listeners = signal_get_listeners(vm, args[-1]);
        if (!listeners) return -1;
        listeners->end = listeners->data;
        return 0;
    }

    ZEN_SMALL_BEGIN
    static void base_lib_init(VM *vm)
    {
        zen_define_file_class(vm);

        vm->def_class("Signal")
            .field("_listeners")
            .method("__init__",   signal_init,       0)
            .method("connect",    signal_connect,    1)
            .method("disconnect", signal_disconnect,  1)
            .method("emit",       signal_emit,       -1)
            .method("count",      signal_count,       0)
            .method("clear",      signal_clear,       0)
            .end();

        vm->define_exceptions();
        vm->define_iterator();

        /* The script the host runs is __main__; import_script_module sets
        ** the module's own name while a module runs. */
        vm->def_global("__name__", val_obj((Obj *)vm->make_string("__main__")));
    }
    ZEN_SMALL_END

    const NativeLib zen_lib_base = {
        "base",
        base_functions,
        (int)(sizeof(base_functions) / sizeof(base_functions[0])), /* num_functions */
        nullptr, /* constants */
        0,    /* num_constants */
        base_lib_init, /* init_func */
    };

} /* namespace zen */
