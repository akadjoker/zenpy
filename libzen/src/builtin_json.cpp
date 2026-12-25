/* =========================================================
** builtin_json.cpp — "json" module for Zen
**
** Full JSON parser/serializer.
** Supports: parse(string) → value, stringify(value, indent?) → string
** No external deps — pure C implementation.
**
** Usage:
**   import json
**   var obj = json.parse('{"name":"zen","version":1}')
**   print(obj["name"])   // zen
**
**   var s = json.stringify(obj)       // compact
**   var s = json.stringify(obj, 2)    // pretty, 2 spaces
**   var s = json.stringify(obj, true) // pretty, 2 spaces default
** ========================================================= */

#include "module.h"
#include <ct/vector.hpp>
#include "vm.h"
#include "memory.h"
#include "text_internal.h"
#include "native_args.h"
#include "c_number.h"
#include <cstring>
#include <cstdlib>
#include <cstdio>
#include <cmath>
#include <cerrno>
#include <ct/string.hpp>

namespace zen
{

    /* =========================================================
    ** String buffer — growable char buffer (no STL)
    ** ========================================================= */

    /* Output buffer for stringify: ct::String (was a hand-rolled StrBuf). */
    typedef ct::String StrBuf;

    static void sb_init(StrBuf *sb) { sb->reserve(256); }
    static void sb_free(StrBuf *sb) { sb->clear(); }
    static void sb_putc(StrBuf *sb, char c) { sb->push_back(c); }
    static void sb_puts(StrBuf *sb, const char *s, int n) { sb->append(s, (ct::String::size_type)n); }

    /* =========================================================
    ** Stringify — value → JSON string
    ** ========================================================= */

    static constexpr int kMaxJsonDepth = 1000; /* arrays and objects, read or written */

    struct StringifyCtx
    {
        VM *vm;
        GC *gc;
        bool pretty;
        int indent_width;
        bool python_style; /* dumps(): ", " and ": " between items, 1.0 stays 1.0, floats read back exactly */
        bool sort_keys = false; /* dumps(sort_keys=True): each dict's keys in order (all strings, or all numbers) */
        bool allow_nan = true, skip_keys = false; /* dumps' own keywords */
        bool ascii = false;     /* dumps(ensure_ascii=True), the default: \\uXXXX for what is not ASCII */
        const char *indent_text = nullptr; /* dumps(indent="\t"): repeated indent_width times a level */
        const char *item_sep = ",", *key_sep = ":";
        Value fallback = val_nil(); /* dumps(default=f): f(obj) for what has no JSON form */
        Value encoder = val_nil();  /* dumps(cls=C): an instance of C, whose default() does the same */
        /* Cycle detection: simple stack of pointers */
        const void *stack[kMaxJsonDepth];
        int stack_depth;
        char error[256];
    };

    static void sb_indent(StringifyCtx *ctx, StrBuf *sb, int depth)
    {
        for (int k = 0; ctx->indent_text && k < depth; k++)
            sb->append(ctx->indent_text);
        if (!ctx->indent_text && ctx->indent_width > 0 && depth > 0)
            sb->append((ct::String::size_type)(depth * ctx->indent_width), ' ');
    }

    static bool ctx_push(StringifyCtx *ctx, const void *ptr)
    {
        for (int i = 0; i < ctx->stack_depth; i++)
        {
            if (ctx->stack[i] == ptr)
            {
                snprintf(ctx->error, sizeof(ctx->error), "Circular reference detected");
                return false;
            }
        }
        if (ctx->stack_depth >= kMaxJsonDepth)
        {
            snprintf(ctx->error, sizeof(ctx->error), "nesting too deep (>%d)", kMaxJsonDepth);
            return false;
        }
        ctx->stack[ctx->stack_depth++] = ptr;
        return true;
    }

    static void ctx_pop(StringifyCtx *ctx)
    {
        ctx->stack_depth--;
    }

    static void json_escape_string(StrBuf *sb, const char *s, int len, bool ascii)
    {
        sb_putc(sb, '"');
        for (int i = 0; i < len; i++)
        {
            unsigned char c = (unsigned char)s[i];
            switch (c)
            {
            case '"':
                sb_puts(sb, "\\\"", 2);
                break;
            case '\\':
                sb_puts(sb, "\\\\", 2);
                break;
            case '\b':
                sb_puts(sb, "\\b", 2);
                break;
            case '\f':
                sb_puts(sb, "\\f", 2);
                break;
            case '\n':
                sb_puts(sb, "\\n", 2);
                break;
            case '\r':
                sb_puts(sb, "\\r", 2);
                break;
            case '\t':
                sb_puts(sb, "\\t", 2);
                break;
            default:
                if (ascii && c >= 0x7F)
                {
                    int more = c >= 0xF0 ? 3 : c >= 0xE0 ? 2 : c >= 0xC0 ? 1 : 0;
                    uint32_t cp = more ? c & (0x3Fu >> more) : c;
                    for (; more > 0 && i + 1 < len && ((unsigned char)s[i + 1] & 0xC0) == 0x80; more--)
                        cp = (cp << 6) | ((unsigned char)s[++i] & 0x3Fu);
                    char buf[16];
                    int n;
                    if (cp >= 0x10000)
                        n = snprintf(buf, sizeof(buf), "\\u%04x\\u%04x", (unsigned)(0xD800 + ((cp - 0x10000) >> 10)),
                                     (unsigned)(0xDC00 + ((cp - 0x10000) & 0x3FF)));
                    else
                        n = snprintf(buf, sizeof(buf), "\\u%04x", (unsigned)cp);
                    sb_puts(sb, buf, n);
                }
                else if (c < 0x20)
                {
                    char buf[8];
                    snprintf(buf, sizeof(buf), "\\u%04x", (unsigned)c);
                    sb_puts(sb, buf, 6);
                }
                else
                {
                    sb_putc(sb, (char)c);
                }
                break;
            }
        }
        sb_putc(sb, '"');
    }

    static bool json_stringify_value(StringifyCtx *ctx, StrBuf *sb, Value val, int depth);

    static bool json_stringify_array(StringifyCtx *ctx, StrBuf *sb, ObjArray *arr, int depth)
    {
        if (!ctx_push(ctx, arr))
            return false;

        sb_putc(sb, '[');

        if (arr_count(arr) > 0)
        {
            if (ctx->pretty)
                sb_putc(sb, '\n');

            for (int i = 0; i < arr_count(arr); i++) /* default() may have changed the list */
            {
                if (ctx->pretty)
                    sb_indent(ctx, sb, depth + 1);

                if (!json_stringify_value(ctx, sb, arr->data[i], depth + 1))
                {
                    ctx_pop(ctx);
                    return false;
                }

                if (i + 1 < arr_count(arr))
                {
                    sb->append(ctx->item_sep);
                }

                if (ctx->pretty)
                    sb_putc(sb, '\n');
            }

            if (ctx->pretty)
                sb_indent(ctx, sb, depth);
        }

        sb_putc(sb, ']');
        ctx_pop(ctx);
        return true;
    }

    ZEN_SMALL_BEGIN
    static bool finite_or_error(StringifyCtx *ctx, double d)
    {
        if (zen_isfinite(d))
            return true;
        snprintf(ctx->error, sizeof(ctx->error), "Out of range float values are not JSON compliant: %s", d != d ? "nan" : d > 0 ? "inf" : "-inf");
        return false;
    }

    static bool key_less(Value a, Value b, bool text)
    {
        if (!text)
            return to_number(a) < to_number(b);
        const ObjString *x = as_string(a), *y = as_string(b);
        const int c = memcmp(x->chars, y->chars, (size_t)(x->length < y->length ? x->length : y->length));
        return c != 0 ? c < 0 : x->length < y->length;
    }

    /* A merge sort from the bottom up: sort.hpp's would be 3 KB for this one use. */
    static void sort_by_key(const MapNode *nodes, ct::Vector<int32_t> &order, bool text)
    {
        const size_t n = order.size();
        ct::Vector<int32_t> from;
        for (size_t half = 1; half < n; half *= 2)
        {
            from = order;
            for (size_t at = 0; at < n;)
            {
                size_t a = at, b = at + half < n ? at + half : n;
                const size_t middle = b, end = b + half < n ? b + half : n;
                for (; at < end; at++)
                    order[at] = b < end && (a == middle || key_less(nodes[from[b]].key, nodes[from[a]].key, text)) ? from[b++] : from[a++];
            }
        }
    }
    ZEN_SMALL_END

    static bool json_stringify_map(StringifyCtx *ctx, StrBuf *sb, ObjMap *map, int depth)
    {
        if (!ctx_push(ctx, map))
            return false;

        sb_putc(sb, '{');

        if (map->count > 0)
        {
            if (ctx->pretty)
                sb_putc(sb, '\n');

            /* the nodes in insertion order, or sorted by key */
            ct::Vector<int32_t> order;
            for (int32_t i = 0; i < map->capacity; i++)
                if (map->nodes[i].hash != 0xFFFFFFFFu)
                    order.push_back(i);
            if (ctx->sort_keys && order.size() > 1)
            {
                bool all_str = true, all_num = true;
                for (size_t k = 0; k < order.size(); k++)
                {
                    const Value key = map->nodes[order[k]].key;
                    all_str = all_str && is_string(key);
                    all_num = all_num && (is_int(key) || is_float(key));
                }
                if (!all_str && !all_num)
                {
                    snprintf(ctx->error, sizeof(ctx->error), "sort_keys: '<' not supported between the keys of one dict");
                    ctx_pop(ctx);
                    return false;
                }
                sort_by_key(map->nodes, order, all_str);
            }

            bool first = true;
            for (size_t oi = 0; oi < order.size(); oi++)
            {
                if (order[oi] >= map->capacity || map->nodes[order[oi]].hash == 0xFFFFFFFFu)
                    continue; /* default() changed the dict */
                const MapNode *n = &map->nodes[order[oi]];
                if (ctx->skip_keys && !is_string(n->key) && !is_int(n->key) && !is_float(n->key) && !is_bool(n->key) && !is_nil(n->key))
                    continue;

                if (!first)
                {
                    sb->append(ctx->item_sep);
                    if (ctx->pretty)
                        sb_putc(sb, '\n');
                }

                if (ctx->pretty)
                    sb_indent(ctx, sb, depth + 1);

                /* Key must be string in JSON */
                if (is_string(n->key))
                {
                    ObjString *ks = as_string(n->key);
                    json_escape_string(sb, ks->chars, ks->length, ctx->ascii);
                }
                else if (is_int(n->key))
                {
                    char buf[32];
                    int kl = snprintf(buf, sizeof(buf), "\"%lld\"", (long long)n->key.as.integer);
                    sb_puts(sb, buf, kl);
                }
                else if (is_float(n->key))
                {
                    char buf[64];
                    if (!ctx->allow_nan && !finite_or_error(ctx, n->key.as.number))
                    {
                        ctx_pop(ctx);
                        return false;
                    }
                    const int kl = ctx->python_style ? format_float_py(n->key.as.number, buf, sizeof(buf))
                                                     : c_snprintf(buf, sizeof(buf), "%.17g", n->key.as.number);
                    sb_putc(sb, '"');
                    sb_puts(sb, buf, kl);
                    sb_putc(sb, '"');
                }
                else if (is_bool(n->key))
                {
                    sb_puts(sb, n->key.as.boolean ? "\"true\"" : "\"false\"", n->key.as.boolean ? 6 : 7);
                }
                else if (is_nil(n->key))
                {
                    sb_puts(sb, "\"null\"", 6);
                }
                else
                {
                    snprintf(ctx->error, sizeof(ctx->error), "keys must be str, int, float, bool or None, not %s",
                             zen_type_name(n->key));
                    ctx_pop(ctx);
                    return false;
                }

                sb->append(ctx->key_sep);

                if (!json_stringify_value(ctx, sb, n->value, depth + 1))
                {
                    ctx_pop(ctx);
                    return false;
                }

                first = false;
            }

            if (ctx->pretty)
            {
                sb_putc(sb, '\n');
                sb_indent(ctx, sb, depth);
            }
        }

        sb_putc(sb, '}');
        ctx_pop(ctx);
        return true;
    }

    static bool json_stringify_value(StringifyCtx *ctx, StrBuf *sb, Value val, int depth)
    {
        switch (val.type)
        {
        case VAL_NIL:
            sb_puts(sb, "null", 4);
            return true;
        case VAL_BOOL:
            if (val.as.boolean)
                sb_puts(sb, "true", 4);
            else
                sb_puts(sb, "false", 5);
            return true;
        case VAL_INT:
        {
            char buf[32];
            int n = snprintf(buf, sizeof(buf), "%lld", (long long)val.as.integer);
            sb_puts(sb, buf, n);
            return true;
        }
        case VAL_FLOAT:
        {
            double d = val.as.number;
            if (!ctx->allow_nan && !finite_or_error(ctx, d))
                return false;
            if (!zen_isfinite(d) && ctx->python_style) /* JavaScript's names, as CPython (allow_nan=True) */
            {
                sb->append(d != d ? "NaN" : d > 0 ? "Infinity" : "-Infinity");
                return true;
            }
            if (!zen_isfinite(d))
            {
                snprintf(ctx->error, sizeof(ctx->error), "cannot serialize NaN or Infinity");
                return false;
            }
            char buf[64];
            int n = 0;
            if (ctx->python_style)
                n = format_float_py(d, buf, sizeof(buf));
            else
                n = c_snprintf(buf, sizeof(buf), "%.17g", d);
            sb_puts(sb, buf, n);
            return true;
        }
        case VAL_VEC2:
        case VAL_VEC3:
        {
            /* A vector is written as the array of its components; parsing
            ** never produces one. Shortest digits that read back as the
            ** same float (0.1f -> 0.1, not 0.10000000149011612). */
            const float c[3] = {val.vx, val.as.v.y, val.as.v.z};
            const int dim = val.type == VAL_VEC3 ? 3 : 2;
            for (int k = 0; k < dim; k++)
                if (!zen_isfinite((double)c[k]))
                {
                    snprintf(ctx->error, sizeof(ctx->error), "cannot serialize NaN or Infinity");
                    return false;
                }
            sb_putc(sb, '[');
            for (int k = 0; k < dim; k++)
            {
                if (k)
                    sb_puts(sb, ctx->pretty ? ", " : ",", ctx->pretty ? 2 : 1);
                char buf[32];
                int n = 0;
                if (ctx->python_style)
                    n = format_float32_py(c[k], buf, sizeof(buf));
                else
                    for (int prec = 1; prec <= 9; prec++)
                    {
                        n = c_snprintf(buf, sizeof(buf), "%.*g", prec, (double)c[k]);
                        if (c_strtof(buf, nullptr) == c[k])
                            break;
                    }
                sb_puts(sb, buf, n);
            }
            sb_putc(sb, ']');
            return true;
        }
        case VAL_OBJ:
        {
            Obj *obj = val.as.obj;
            switch (obj->type)
            {
            case OBJ_STRING:
            {
                ObjString *s = (ObjString *)obj;
                json_escape_string(sb, s->chars, s->length, ctx->ascii);
                return true;
            }
            case OBJ_ARRAY:
                return json_stringify_array(ctx, sb, (ObjArray *)obj, depth);
            case OBJ_MAP:
                return json_stringify_map(ctx, sb, (ObjMap *)obj, depth);
            default:
                break;
            }
            break;
        }
        default:
            break;
        }
        if (VM::stands_for(val) != STANDS_FOR_NONE) /* class Scope(dict), a member of IntEnum */
        {
            if (!ctx_push(ctx, val.as.obj))
                return false;
            const Value plain = ctx->vm->plain_value(val);
            const bool ok = !ctx->vm->had_error() && !is_instance(plain) && json_stringify_value(ctx, sb, plain, depth);
            ctx_pop(ctx);
            return ok;
        }
        if (is_nil(ctx->fallback) && is_nil(ctx->encoder))
        {
            snprintf(ctx->error, sizeof(ctx->error), "Object of type %.200s is not JSON serializable", zen_type_name(val));
            return false;
        }
        if (is_obj(val) && !ctx_push(ctx, val.as.obj)) /* a default() that answers its own argument */
            return false;
        Value arg = val; /* a native default leaves its result here */
        Value method;
        const bool own = is_nil(ctx->fallback) && ctx->vm->find_instance_method(ctx->encoder, "default", &method);
        const Value other = own ? ctx->vm->call_method(ctx->encoder, method, &arg, 1) : ctx->vm->call_fn(ctx->fallback, &arg, 1);
        const bool ok = !ctx->vm->had_error() && json_stringify_value(ctx, sb, other, depth);
        if (is_obj(val))
            ctx_pop(ctx);
        return ok;
    }

    /* =========================================================
    ** Parser — JSON string → Zen value
    ** ========================================================= */

    struct JsonParser
    {
        VM *vm;
        GC *gc;
        const char *src;
        int len;
        int pos;
        int depth; /* arrays and objects open: 100000 `[` ran the C stack out */
        bool too_deep;
        char error[256];
        /* the items of the arrays and objects still open, so each is built at its
        ** final size: nothing collects while json.loads runs */
        ct::Vector<Value> items;
        const Value *hooks = nullptr; /* loads(object_hook=...): five functions, None for those not given */
    };
    enum { HOOK_OBJECT, HOOK_FLOAT, HOOK_INT, HOOK_CONSTANT, HOOK_PAIRS, HOOK_COUNT };

    static void jp_skip_ws(JsonParser *p)
    {
        while (p->pos < p->len)
        {
            char c = p->src[p->pos];
            if (c == ' ' || c == '\t' || c == '\r' || c == '\n')
                p->pos++;
            else
                break;
        }
    }

    static bool jp_consume(JsonParser *p, char expected)
    {
        if (p->pos < p->len && p->src[p->pos] == expected)
        {
            p->pos++;
            return true;
        }
        return false;
    }

    ZEN_SMALL_BEGIN
    /* The first error, with CPython's words for the place; characters are counted, not bytes. `at`: not the read position */
    static void jp_error(JsonParser *p, const char *msg, int at = -1)
    {
        if (p->error[0] != '\0')
            return;
        if (at < 0)
            at = p->pos;
        int line = 1, col = 1, chars = 0;
        for (int i = 0; i < at && i < p->len; i++)
        {
            if (((unsigned char)p->src[i] & 0xC0) == 0x80)
                continue;
            chars++;
            col++;
            if (p->src[i] == '\n')
            {
                line++;
                col = 1;
            }
        }
        snprintf(p->error, sizeof(p->error), "%s: line %d column %d (char %d)", msg, line, col, chars);
    }

    static bool jp_hooked(const JsonParser *p, int hook) { return p->hooks && !is_nil(p->hooks[hook]); }
    /* *v becomes what the hook gives for it; false: it raised */
    static bool jp_call_hook(JsonParser *p, int hook, Value *v)
    {
        Value arg = *v;
        *v = p->vm->call_fn(p->hooks[hook], &arg, 1);
        return !p->vm->had_error();
    }
    static bool jp_text_hook(JsonParser *p, int hook, int start, Value *out)
    {
        *out = val_obj((Obj *)create_string(p->gc, p->src + start, p->pos - start));
        return jp_call_hook(p, hook, out);
    }
    /* object_pairs_hook, or else object_hook, on an object of n items */
    static bool jp_object_hook(JsonParser *p, size_t base, size_t n, Value *out)
    {
        if (!jp_hooked(p, HOOK_PAIRS))
            return !jp_hooked(p, HOOK_OBJECT) || jp_call_hook(p, HOOK_OBJECT, out);
        ObjArray *pairs = new_array(p->gc);
        for (size_t i = base; i < base + n; i += 2)
        {
            ObjArray *pair = new_tuple(p->gc, 2);
            array_push_n(p->gc, pair, p->items.data() + i, 2);
            array_push(p->gc, pairs, val_obj((Obj *)pair));
        }
        *out = val_obj((Obj *)pairs);
        return jp_call_hook(p, HOOK_PAIRS, out);
    }

    ZEN_SMALL_END
    /* outside the region: a function keeps the attribute of its first declaration */
    static bool jp_parse_value(JsonParser *p, Value *out);
    static bool jp_parse_array_items(JsonParser *p, Value *out);
    static bool jp_parse_object_items(JsonParser *p, Value *out);

    /* Encode a Unicode codepoint to UTF-8 into buf, returns bytes written */
    static int utf8_encode(int cp, char *buf)
    {
        if (cp < 0x80)
        {
            buf[0] = (char)cp;
            return 1;
        }
        if (cp < 0x800)
        {
            buf[0] = (char)(0xC0 | (cp >> 6));
            buf[1] = (char)(0x80 | (cp & 0x3F));
            return 2;
        }
        if (cp < 0x10000)
        {
            buf[0] = (char)(0xE0 | (cp >> 12));
            buf[1] = (char)(0x80 | ((cp >> 6) & 0x3F));
            buf[2] = (char)(0x80 | (cp & 0x3F));
            return 3;
        }
        buf[0] = (char)(0xF0 | (cp >> 18));
        buf[1] = (char)(0x80 | ((cp >> 12) & 0x3F));
        buf[2] = (char)(0x80 | ((cp >> 6) & 0x3F));
        buf[3] = (char)(0x80 | (cp & 0x3F));
        return 4;
    }

    ZEN_SMALL_BEGIN
    static int jp_parse_hex4(JsonParser *p)
    {
        if (p->pos + 4 > p->len)
        {
            jp_error(p, "expected 4 hex digits");
            return -1;
        }
        int val = 0;
        for (int i = 0; i < 4; i++)
        {
            char c = p->src[p->pos++];
            int nibble;
            if (c >= '0' && c <= '9')
                nibble = c - '0';
            else if (c >= 'a' && c <= 'f')
                nibble = c - 'a' + 10;
            else if (c >= 'A' && c <= 'F')
                nibble = c - 'A' + 10;
            else
            {
                jp_error(p, "invalid hex digit in \\u escape");
                return -1;
            }
            val = (val << 4) | nibble;
        }
        return val;
    }

    ZEN_SMALL_END
    static bool jp_parse_string(JsonParser *p, char **out, int *out_len)
    {
        if (!jp_consume(p, '"'))
        {
            jp_error(p, "Expecting property name enclosed in double quotes");
            return false;
        }

        const int start = p->pos - 1;
        /* Temporary buffer for parsed string content */
        int cap = 64;
        int len = 0;
        char *buf = (char *)malloc((size_t)cap);

        while (p->pos < p->len)
        {
            char c = p->src[p->pos++];
            if (c == '"')
            {
                *out = buf;
                *out_len = len;
                return true;
            }

            if (c == '\\')
            {
                if (p->pos >= p->len)
                {
                    jp_error(p, "incomplete escape");
                    free(buf);
                    return false;
                }
                char esc = p->src[p->pos++];
                char decoded;
                switch (esc)
                {
                case '"':
                    decoded = '"';
                    break;
                case '\\':
                    decoded = '\\';
                    break;
                case '/':
                    decoded = '/';
                    break;
                case 'b':
                    decoded = '\b';
                    break;
                case 'f':
                    decoded = '\f';
                    break;
                case 'n':
                    decoded = '\n';
                    break;
                case 'r':
                    decoded = '\r';
                    break;
                case 't':
                    decoded = '\t';
                    break;
                case 'u':
                {
                    int hi = jp_parse_hex4(p);
                    if (hi < 0)
                    {
                        free(buf);
                        return false;
                    }
                    int codepoint = hi;
                    /* Surrogate pair */
                    if (hi >= 0xD800 && hi <= 0xDBFF)
                    {
                        if (p->pos + 2 > p->len || p->src[p->pos] != '\\' || p->src[p->pos + 1] != 'u')
                        {
                            jp_error(p, "expected low surrogate");
                            free(buf);
                            return false;
                        }
                        p->pos += 2;
                        int lo = jp_parse_hex4(p);
                        if (lo < 0)
                        {
                            free(buf);
                            return false;
                        }
                        if (lo < 0xDC00 || lo > 0xDFFF)
                        {
                            jp_error(p, "invalid low surrogate");
                            free(buf);
                            return false;
                        }
                        codepoint = 0x10000 + ((hi - 0xD800) << 10) + (lo - 0xDC00);
                    }
                    else if (hi >= 0xDC00 && hi <= 0xDFFF)
                    {
                        jp_error(p, "unexpected low surrogate");
                        free(buf);
                        return false;
                    }
                    char utf8[4];
                    int n = utf8_encode(codepoint, utf8);
                    if (len + n > cap)
                    {
                        cap = (cap + n) * 2;
                        buf = (char *)realloc(buf, (size_t)cap);
                    }
                    memcpy(buf + len, utf8, (size_t)n);
                    len += n;
                    continue; /* skip the putc below */
                }
                default:
                    jp_error(p, "Invalid \\escape", p->pos - 2);
                    free(buf);
                    return false;
                }
                c = decoded;
            }
            else if ((unsigned char)c < 0x20)
            {
                jp_error(p, "Invalid control character at", p->pos - 1);
                free(buf);
                return false;
            }

            if (len + 1 > cap)
            {
                cap *= 2;
                buf = (char *)realloc(buf, (size_t)cap);
            }
            buf[len++] = c;
        }

        jp_error(p, "Unterminated string starting at", start);
        free(buf);
        return false;
    }

    static bool jp_parse_number(JsonParser *p, Value *out)
    {
        int start = p->pos;

        if (p->pos < p->len && p->src[p->pos] == '-')
            p->pos++;

        const auto digit_at = [p](int at) { return at < p->len && p->src[at] >= '0' && p->src[at] <= '9'; };
        if (!digit_at(p->pos))
        {
            jp_error(p, "Expecting value", start);
            return false;
        }

        /* As CPython reads one: `01`, `1.` and `1e` end after the 0 or the 1, and what follows is the error. */
        if (p->src[p->pos] == '0')
            p->pos++;
        else
            while (digit_at(p->pos))
                p->pos++;

        bool has_frac = false, has_exp = false;
        if (p->pos < p->len && p->src[p->pos] == '.' && digit_at(p->pos + 1))
        {
            has_frac = true;
            p->pos++;
            while (digit_at(p->pos))
                p->pos++;
        }
        if (p->pos < p->len && (p->src[p->pos] == 'e' || p->src[p->pos] == 'E'))
        {
            const bool sign = p->pos + 1 < p->len && (p->src[p->pos + 1] == '+' || p->src[p->pos + 1] == '-');
            if (digit_at(p->pos + 1 + sign))
            {
                has_exp = true;
                p->pos += 1 + sign;
                while (digit_at(p->pos))
                    p->pos++;
            }
        }

        const int hook = has_frac || has_exp ? HOOK_FLOAT : HOOK_INT;
        if (p->hooks && jp_hooked(p, hook))
            return jp_text_hook(p, hook, start, out);

        /* The number's text, however long: 70 digits were cut at 63. */
        const int nlen = p->pos - start;
        char small[64];
        char *tmp = nlen < (int)sizeof(small) ? small : (char *)malloc((size_t)nlen + 1);
        if (!tmp)
        {
            jp_error(p, "number too long");
            return false;
        }
        memcpy(tmp, p->src + start, (size_t)nlen);
        tmp[nlen] = '\0';

        /* Integer if no fraction/exponent: one that does not fit in 64 bits is an error, not a rounded float */
        if (!has_frac && !has_exp)
        {
            const bool neg = tmp[0] == '-';
            uint64_t mag = 0;
            const int st = parse_digits_u64(tmp + neg, tmp + nlen, 10, false, &mag);
            if (tmp != small)
                free(tmp);
            if (st != 1 || mag > (uint64_t)INT64_MAX + (neg ? 1 : 0))
            {
                jp_error(p, "integer out of range for 64 bits");
                return false;
            }
            *out = val_int(neg ? (int64_t)(0 - mag) : (int64_t)mag);
            return true;
        }

        /* Float */
        errno = 0;
        char *end = nullptr;
        double d = c_strtod(tmp, &end);
        const bool bad = !end || *end != '\0' || !zen_isfinite(d);
        if (tmp != small)
            free(tmp);
        if (bad)
        {
            jp_error(p, "number out of range");
            return false;
        }
        *out = val_float(d);
        return true;
    }

    static bool jp_parse_literal(JsonParser *p, const char *lit, int n, Value val, Value *out)
    {
        if (p->pos + n > p->len || memcmp(p->src + p->pos, lit, (size_t)n) != 0)
        {
            jp_error(p, "Expecting value");
            return false;
        }
        p->pos += n;
        *out = val;
        return true;
    }

    static bool jp_parse_array(JsonParser *p, Value *out)
    {
        if (++p->depth > kMaxJsonDepth)
        {
            p->depth--;
            p->too_deep = true;
            jp_error(p, "nesting too deep");
            return false;
        }
        bool ok = jp_parse_array_items(p, out);
        p->depth--;
        return ok;
    }

    static bool jp_parse_array_items(JsonParser *p, Value *out)
    {
        p->pos++; /* skip '[' */
        jp_skip_ws(p);
        if (jp_consume(p, ']'))
        {
            *out = val_obj((Obj *)new_array(p->gc));
            return true;
        }

        const size_t base = p->items.size();
        for (;;)
        {
            Value elem;
            if (!jp_parse_value(p, &elem))
                return false;
            p->items.push_back(elem);

            jp_skip_ws(p);
            if (jp_consume(p, ']'))
            {
                const int32_t n = (int32_t)(p->items.size() - base);
                ObjArray *arr = new_array_inline(p->gc, n);
                array_push_n(p->gc, arr, p->items.data() + base, n);
                p->items.resize(base);
                *out = val_obj((Obj *)arr);
                return true;
            }
            if (!jp_consume(p, ','))
            {
                jp_error(p, "Expecting ',' delimiter");
                return false;
            }
            jp_skip_ws(p);
        }
    }

    static bool jp_parse_object(JsonParser *p, Value *out)
    {
        if (++p->depth > kMaxJsonDepth)
        {
            p->depth--;
            p->too_deep = true;
            jp_error(p, "nesting too deep");
            return false;
        }
        bool ok = jp_parse_object_items(p, out);
        p->depth--;
        return ok;
    }

    static bool jp_parse_object_items(JsonParser *p, Value *out)
    {
        p->pos++; /* skip '{' */
        jp_skip_ws(p);
        const size_t base = p->items.size();
        if (jp_consume(p, '}'))
        {
            *out = val_obj((Obj *)new_map(p->gc));
            return !p->hooks || jp_object_hook(p, base, 0, out);
        }

        for (;;)
        {
            /* Key must be string */
            char *key_buf = nullptr;
            int key_len = 0;
            if (!jp_parse_string(p, &key_buf, &key_len))
                return false;

            ObjString *key_str = create_string(p->gc, key_buf, key_len);
            free(key_buf);

            jp_skip_ws(p);
            if (!jp_consume(p, ':'))
            {
                jp_error(p, "Expecting ':' delimiter");
                return false;
            }

            Value val;
            if (!jp_parse_value(p, &val))
                return false;

            p->items.push_back(val_obj((Obj *)key_str));
            p->items.push_back(val);

            jp_skip_ws(p);
            if (jp_consume(p, '}'))
            {
                const size_t n = p->items.size() - base;
                ObjMap *map = new_map(p->gc);
                map_reserve(p->gc, map, (int32_t)(n / 2));
                for (size_t i = base; i < base + n; i += 2) /* a repeated key keeps its last value, as in CPython */
                    map_set(p->gc, map, p->items[i], p->items[i + 1]);
                *out = val_obj((Obj *)map);
                const bool ok = !p->hooks || jp_object_hook(p, base, n, out);
                p->items.resize(base);
                return ok;
            }
            if (!jp_consume(p, ','))
            {
                jp_error(p, "Expecting ',' delimiter");
                return false;
            }
            jp_skip_ws(p);
        }
    }

    static bool jp_parse_constant(JsonParser *p, const char *lit, int n, double d, Value *out)
    {
        const int start = p->pos;
        return jp_parse_literal(p, lit, n, val_float(d), out) &&
               (!jp_hooked(p, HOOK_CONSTANT) || jp_text_hook(p, HOOK_CONSTANT, start, out));
    }

    static bool jp_parse_value(JsonParser *p, Value *out)
    {
        jp_skip_ws(p);
        if (p->pos >= p->len)
        {
            jp_error(p, "Expecting value");
            return false;
        }

        char c = p->src[p->pos];
        switch (c)
        {
        case '"':
        {
            char *str = nullptr;
            int slen = 0;
            if (!jp_parse_string(p, &str, &slen))
                return false;
            *out = val_obj((Obj *)create_string(p->gc, str, slen));
            free(str);
            return true;
        }
        case '{':
            return jp_parse_object(p, out);
        case '[':
            return jp_parse_array(p, out);
        case 't':
            return jp_parse_literal(p, "true", 4, val_bool(true), out);
        case 'f':
            return jp_parse_literal(p, "false", 5, val_bool(false), out);
        case 'n':
            return jp_parse_literal(p, "null", 4, val_nil(), out);
        case 'N':
            return jp_parse_constant(p, "NaN", 3, (double)NAN, out);
        case 'I':
            return jp_parse_constant(p, "Infinity", 8, HUGE_VAL, out);
        default:
            if (c == '-' && p->pos + 1 < p->len && p->src[p->pos + 1] == 'I')
                return jp_parse_constant(p, "-Infinity", 9, -HUGE_VAL, out);
            if (c == '-' || (c >= '0' && c <= '9'))
                return jp_parse_number(p, out);
            jp_error(p, "Expecting value");
            return false;
        }
    }

    /* ---- JSONDecodeError: a ValueError whose msg, pos, lineno and colno are read from its text ---- */

    static const char *const kDecodeError = "json.JSONDecodeError"; /* a hidden global: one class per VM */

    /* what: 0 msg, 1 lineno, 2 colno, 3 pos */
    static int decode_error_part(VM *vm, Value *args, int what)
    {
        const ObjInstance *self = as_instance(args[-1]);
        const Value list = self->fields[0]; /* args */
        const char *text = is_array(list) && arr_count(as_array(list)) > 0 && is_string(as_array(list)->data[0])
                               ? as_cstring(as_array(list)->data[0]) : "";
        const char *place = nullptr;
        for (const char *p = strstr(text, ": line "); p; p = strstr(p + 1, ": line "))
            place = p;
        int part[4] = {0, 1, 1, 0};
        if (place)
            sscanf(place, ": line %d column %d (char %d)", &part[1], &part[2], &part[3]);
        args[0] = what > 0 ? val_int(part[what])
                           : val_obj((Obj *)vm->make_string(text, (int)(place ? place - text : (ptrdiff_t)strlen(text))));
        return 1;
    }
    static int decode_error_msg(VM *vm, Value *args, int) { return decode_error_part(vm, args, 0); }
    static int decode_error_lineno(VM *vm, Value *args, int) { return decode_error_part(vm, args, 1); }
    static int decode_error_colno(VM *vm, Value *args, int) { return decode_error_part(vm, args, 2); }
    static int decode_error_pos(VM *vm, Value *args, int) { return decode_error_part(vm, args, 3); }

    ZEN_SMALL_BEGIN
    static ObjClass *decode_error_class(VM *vm)
    {
        int at = vm->find_global(kDecodeError);
        if (at < 0)
        {
            ObjClass *klass = vm->def_class("JSONDecodeError")
                                  .parent(vm->exception_class(VM::EXC_VALUE))
                                  .field("args")
                                  .field("__traceback__")
                                  .property("msg", decode_error_msg)
                                  .property("lineno", decode_error_lineno)
                                  .property("colno", decode_error_colno)
                                  .property("pos", decode_error_pos)
                                  .end(false);
            vm->def_global(kDecodeError, val_obj((Obj *)klass));
            at = vm->find_global(kDecodeError);
        }
        return as_class(vm->get_global(at));
    }

    ZEN_SMALL_END
    static int decode_error(VM *vm, const char *text)
    {
        ObjClass *klass = decode_error_class(vm);
        const Value exc = vm->make_exception(VM::EXC_VALUE, text);
        as_instance(exc)->klass = klass; /* the same fields */
        vm->raise_value(exc, false);
        return -1;
    }

    ZEN_SMALL_BEGIN
    /* =========================================================
    ** json.parse(string, object_hook=None, parse_float=None, parse_int=None, parse_constant=None,
    ** object_pairs_hook=None) → value; load() reads `file` first
    ** ========================================================= */
    static int json_parse_text(VM *vm, Value *args, int nargs, const char *fname, bool file)
    {
        const NativeSignature sig = {fname, {file ? "fp" : "s", "object_hook", "parse_float", "parse_int", "parse_constant", "object_pairs_hook"},
                                     6, 1, ARGS_DEF, 1};
        Value v[NativeSignature::kMax];
        bool given[NativeSignature::kMax];
        NativeRoots roots(vm, HOOK_COUNT + 1);
        if (!native_bind(vm, sig, args, nargs, v, given) || !roots.ok())
            return -1;
        bool hooked = false;
        for (int i = 0; i < HOOK_COUNT; i++)
        {
            roots[i] = v[i + 1];
            hooked = hooked || !is_nil(v[i + 1]);
        }
        if (file)
        {
            if (!is_instance(v[0]))
            {
                vm->runtime_error("AttributeError: '%s' object has no attribute 'read'", zen_type_name(v[0]));
                return -1;
            }
            v[0] = vm->invoke(v[0], "read", nullptr, 0);
            if (vm->had_error())
                return -1;
        }
        if (!is_string(v[0]))
        {
            vm->runtime_error("TypeError: the JSON object must be str, bytes or bytearray, not %s (json.%s)", zen_type_name(v[0]), fname);
            return -1;
        }
        args[0] = v[0];

        ObjString *input = as_string(args[0]);

        JsonParser p;
        p.vm = vm;
        p.gc = &vm->get_gc();
        p.src = input->chars;
        p.len = input->length;
        p.pos = 0;
        p.depth = 0;
        p.too_deep = false;
        p.error[0] = '\0';
        p.hooks = hooked ? roots.slots() : nullptr;

        Value result;
        if (hooked)
            gc_pause(p.gc); /* the script runs with half the values only in p.items */
        const bool ok = jp_parse_value(&p, &result);
        if (hooked)
            gc_resume(p.gc);
        if (!ok)
        {
            if (vm->had_error()) /* a hook raised */
                return -1;
            return p.too_deep ? (vm->runtime_error("RecursionError: %s", p.error), -1) : decode_error(vm, p.error);
        }

        /* Check trailing chars */
        jp_skip_ws(&p);
        if (p.pos != p.len)
        {
            jp_error(&p, "Extra data");
            return decode_error(vm, p.error);
        }

        args[0] = result;
        return 1;
    }

    ZEN_SMALL_END
    static int nat_json_parse(VM *vm, Value *args, int nargs)
    {
        return json_parse_text(vm, args, nargs, "parse", false);
    }

    /* json.loads(string) → value: parse() under the name Python gives it */
    static int nat_json_loads(VM *vm, Value *args, int nargs)
    {
        return json_parse_text(vm, args, nargs, "loads", false);
    }

    ZEN_SMALL_BEGIN
    /* =========================================================
    ** json.stringify(value, indent?) → string
    **   indent: true (default 2), int (spaces), or omit (compact)
    ** ========================================================= */
    static int nat_json_stringify(VM *vm, Value *args, int nargs)
    {
        if ((unsigned)(nargs - 1) > 1u)
        {
            vm->runtime_error("json.stringify() expects (value[, indent])");
            return -1;
        }

        StringifyCtx ctx;
        ctx.vm = vm;
        ctx.gc = &vm->get_gc();
        ctx.pretty = false;
        ctx.indent_width = 0;
        ctx.python_style = false;
        ctx.stack_depth = 0;
        ctx.error[0] = '\0';

        if (nargs >= 2)
        {
            if (is_bool(args[1]))
            {
                ctx.pretty = args[1].as.boolean;
                ctx.indent_width = ctx.pretty ? 2 : 0;
            }
            else if (is_int(args[1]))
            {
                int w = (int)args[1].as.integer;
                if (w < 0)
                    w = 0;
                if (w > 16)
                    w = 16;
                ctx.indent_width = w;
                ctx.pretty = w > 0;
            }
        }

        if (ctx.pretty)
            ctx.key_sep = ": ";

        StrBuf sb;
        sb_init(&sb);

        if (!json_stringify_value(&ctx, &sb, args[0], 0))
        {
            sb_free(&sb);
            vm->runtime_error("%s: json.stringify: %s", strstr(ctx.error, "serializable") ? "TypeError" : strstr(ctx.error, "too deep") ? "RecursionError" : "ValueError", ctx.error);
            return -1;
        }

        args[0] = val_obj((Obj *)vm->make_string(sb.data(), (int)sb.size()));
        sb_free(&sb);
        return 1;
    }

    /* =========================================================
    ** json.dumps(value, indent=None, sort_keys=False, ensure_ascii=True, separators=None, default=None) → string, as
    ** Python's: ", " and ": " between items, indent=N for N spaces per level (0 only puts each item on its own line) or
    ** the text of a level, None for one line.
    ** ========================================================= */
    static int nat_json_dumps(VM *vm, Value *args, int nargs)
    {
        /* json.dump() sends one argument; Python's own dumps takes no more by position, zenpy's also the indent */
        if (nargs < 1 || nargs > 2)
        {
            vm->runtime_error("TypeError: json.dumps() takes a value and an optional indent (%d given)", nargs);
            return -1;
        }
        StringifyCtx ctx;
        ctx.vm = vm;
        ctx.gc = &vm->get_gc();
        ctx.pretty = false;
        ctx.indent_width = 0;
        ctx.python_style = true;
        ctx.stack_depth = 0;
        ctx.error[0] = '\0';
        ctx.ascii = true;

        Value indent = nargs == 2 ? args[1] : val_nil(), separators = val_nil(), encoder = val_nil();
        ObjMap *kw = vm->kwargs();
        for (int32_t i = 0; kw && i < kw->capacity; i++)
        {
            if (kw->nodes[i].hash == 0xFFFFFFFFu || !is_string(kw->nodes[i].key))
                continue;
            const char *key = as_string(kw->nodes[i].key)->chars;
            const Value v = kw->nodes[i].value;
            if (!strcmp(key, "sort_keys"))
                ctx.sort_keys = is_truthy(v);
            else if (!strcmp(key, "ensure_ascii"))
                ctx.ascii = is_truthy(v);
            else if (!strcmp(key, "allow_nan"))
                ctx.allow_nan = is_truthy(v);
            else if (!strcmp(key, "skipkeys"))
                ctx.skip_keys = is_truthy(v);
            else if (!strcmp(key, "separators"))
                separators = v;
            else if (!strcmp(key, "default"))
                ctx.fallback = v;
            else if (!strcmp(key, "indent") && nargs == 1)
                indent = v;
            else if (!strcmp(key, "cls") && (is_nil(v) || is_class(v)))
                encoder = v;
            else
            {
                vm->runtime_error("TypeError: json.dumps() got an unexpected keyword argument '%s'; it takes indent, sort_keys, "
                                  "ensure_ascii, allow_nan, skipkeys, separators, default and cls", key);
                return -1;
            }
        }

        if (is_string(indent))
            ctx.indent_text = as_cstring(indent);
        else if (is_int(indent))
            ctx.indent_width = indent.as.integer < 0 ? 0 : indent.as.integer > 64 ? 64 : (int)indent.as.integer;
        else if (!is_nil(indent))
        {
            vm->runtime_error("TypeError: json.dumps(): indent must be an int, a str or None, not '%s'", zen_type_name(indent));
            return -1;
        }
        ctx.pretty = !is_nil(indent);
        ctx.item_sep = ctx.pretty ? "," : ", ";
        ctx.key_sep = ": ";
        if (!is_nil(separators))
        {
            const ObjArray *pair = is_array(separators) ? as_array(separators) : nullptr;
            if (!pair || arr_count(pair) != 2 || !is_string(pair->data[0]) || !is_string(pair->data[1]))
            {
                vm->runtime_error("TypeError: json.dumps(): separators must be (item_separator, key_separator)");
                return -1;
            }
            ctx.item_sep = as_cstring(pair->data[0]);
            ctx.key_sep = as_cstring(pair->data[1]);
        }

        if (is_class(encoder))
        {
            ctx.encoder = vm->make_instance(as_class(encoder), nullptr, 0);
            if (vm->had_error())
                return -1;
        }

        StrBuf sb;
        sb_init(&sb);
        /* default() runs with the lists and dicts above it half written, and may take them apart: nothing is freed meanwhile */
        const bool calls = !is_nil(ctx.encoder) || !is_nil(ctx.fallback);
        if (calls)
            gc_pause(ctx.gc);
        const bool done = json_stringify_value(&ctx, &sb, args[0], 0);
        if (calls)
            gc_resume(ctx.gc);
        if (!done)
        {
            if (!vm->had_error()) /* else default() raised */
                vm->runtime_error("%s: %s",
                                  strstr(ctx.error, "serializable") || strstr(ctx.error, "not supported") || strstr(ctx.error, "keys must be")
                                      ? "TypeError"
                                  : strstr(ctx.error, "too deep") ? "RecursionError" : "ValueError",
                                  ctx.error);
            return -1;
        }
        args[0] = val_obj((Obj *)vm->make_string(sb.data(), (int)sb.size()));
        return 1;
    }

    /* json.dump(value, fp, indent=None): dumps, then fp.write(text). Any object with a write method. */
    static int nat_json_dump(VM *vm, Value *args, int nargs)
    {
        if (nargs != 2)
        {
            vm->runtime_error("TypeError: json.dump() takes a value and a file (%d given)", nargs);
            return -1;
        }
        const Value fp = args[1];
        if (!is_instance(fp))
        {
            vm->runtime_error("AttributeError: '%s' object has no attribute 'write'", zen_type_name(fp));
            return -1;
        }
        if (nat_json_dumps(vm, args, 1) < 0) /* the indent keyword is still in vm->kwargs() for it */
            return -1;
        Value text = args[0];
        vm->invoke(fp, "write", &text, 1);
        if (vm->had_error())
            return -1;
        return 0;
    }

    /* json.load(fp, ...): loads(fp.read(), ...) */
    static int nat_json_load(VM *vm, Value *args, int nargs)
    {
        return json_parse_text(vm, args, nargs, "load", true);
    }

    /* =========================================================
    ** Registration
    ** ========================================================= */

    static const NativeReg json_functions[] = {
        {"parse", nat_json_parse, -1},
        {"stringify", nat_json_stringify, -1},
        {"loads", nat_json_loads, -1},
        {"dumps", nat_json_dumps, -1},
        {"dump", nat_json_dump, -1},
        {"load", nat_json_load, -1},
        {nullptr, nullptr, 0}
    };

    ZEN_SMALL_END
    /* JSONEncoder().default(o), what a subclass gives dumps(cls=...) in its place */
    static int encoder_default(VM *vm, Value *args, int nargs)
    {
        vm->runtime_error("TypeError: Object of type %s is not JSON serializable", nargs ? zen_type_name(args[0]) : "NoneType");
        return -1;
    }

    ZEN_SMALL_BEGIN
    static void json_lib_init(VM *vm)
    {
        vm->module_define("JSONDecodeError", val_obj((Obj *)decode_error_class(vm)));
        vm->module_define("JSONEncoder", val_obj((Obj *)vm->def_class("JSONEncoder").method("default", encoder_default, 1).end(false)));
    }
    ZEN_SMALL_END

    extern const NativeLib zen_lib_json = {
        "json",
        json_functions,
        6,
        nullptr, 0, json_lib_init
    };

} /* namespace zen */
