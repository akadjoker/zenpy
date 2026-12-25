/* =========================================================
** builtin_methods.cpp — the methods of the builtin types that are not worth a case in
** execute(): OP_INVOKE comes here for a name its tables do not have (set.update, dict.popitem,
** int.bit_length), for a form its fast case does not take (startswith with a tuple, find with an
** end) and for a method taken from the type itself (str.lower(s), dict.fromkeys(keys)).
** ========================================================= */

#include <ct/vector.hpp>
#include <ct/string.hpp>
#include <cmath>
#include <cstring>
#include "vm.h"
#include "memory.h"
#include "text_internal.h"
#include "iter_steps.h"

namespace zen
{
    namespace
    {
        ZEN_SMALL_BEGIN
        /* One call: 1 done (*out set), 0 the type has no such method, -1 the error is set */
        struct MethodCall
        {
            VM *vm;
            GC *gc;
            Value self;
            const char *name;
            Value *args;
            int nargs;
            Value *out;

            bool is(const char *n) const { return strcmp(name, n) == 0; }
            int give(Value v)
            {
                *out = v;
                return 1;
            }
            int give_text(const char *s, int len) { return give(val_obj((Obj *)create_string(gc, s, len))); }
            /* The number of arguments, or the TypeError CPython gives. */
            bool count(int min, int max)
            {
                if (nargs >= min && nargs <= max)
                    return true;
                if (max == 0)
                    vm->runtime_error("TypeError: %s() takes no arguments (%d given)", name, nargs);
                else if (min == max)
                    vm->runtime_error("TypeError: %s() takes exactly %d argument%s (%d given)", name, min, min == 1 ? "" : "s", nargs);
                else
                    vm->runtime_error("TypeError: %s() takes %s %d argument%s (%d given)", name, nargs < min ? "at least" : "at most",
                                      nargs < min ? min : max, (nargs < min ? min : max) == 1 ? "" : "s", nargs);
                return false;
            }
        };

        /* The optional start and end arguments of a search, from args[at], as the slice [*lo:*hi] of `len` items. */
        bool search_bounds(MethodCall &c, int at, int64_t len, int64_t *lo, int64_t *hi)
        {
            int64_t v[2] = {0, len};
            for (int k = 0; k < 2 && at + k < c.nargs; k++)
            {
                const Value a = c.args[at + k];
                if (is_nil(a))
                    continue;
                if (!is_int(a) && !is_bool(a))
                {
                    c.vm->runtime_error("TypeError: slice indices must be integers or None or have an __index__ method");
                    return false;
                }
                v[k] = to_integer(a);
                if (v[k] < 0)
                    v[k] = v[k] + len < 0 ? 0 : v[k] + len;
            }
            *lo = v[0];
            *hi = v[1] > len ? len : v[1];
            return true;
        }

        const char *last_match(const char *text, int64_t len, const ObjString *sub)
        {
            for (int64_t k = len - sub->length; k >= 0; k--)
                if (memcmp(text + k, sub->chars, (size_t)sub->length) == 0)
                    return text + k;
            return nullptr;
        }

        /* find, index, rfind, rindex and count with their start and end */
        int str_search(MethodCall &c, const ObjString *s)
        {
            if (!c.count(1, 3))
                return -1;
            if (!is_string(c.args[0]))
            {
                c.vm->runtime_error("TypeError: must be str, not %s", zen_type_name(c.args[0]));
                return -1;
            }
            const ObjString *sub = as_string(c.args[0]);
            int64_t lo, hi;
            if (!search_bounds(c, 1, s->length, &lo, &hi))
                return -1;
            if (c.is("count"))
            {
                int64_t n = 0;
                if (sub->length == 0)
                {
                    for (int64_t k = lo; k < hi; k++) /* between the characters, not the bytes */
                        n += ((unsigned char)s->chars[k] & 0xC0) != 0x80;
                    return c.give(val_int(lo <= hi ? n + 1 : 0));
                }
                for (const char *p = s->chars + lo; lo < hi && p < s->chars + hi; p += sub->length, n++)
                    if (!(p = find_sep(p, (int)(s->chars + hi - p), sub->chars, sub->length)))
                        break;
                return c.give(val_int(n));
            }
            const bool right = c.name[0] == 'r';
            const char *at = nullptr;
            if (lo <= hi && sub->length <= hi - lo)
            {
                if (sub->length == 0)
                    at = s->chars + (right ? hi : lo);
                else if (right)
                    at = last_match(s->chars + lo, hi - lo, sub);
                else
                    at = find_sep(s->chars + lo, (int)(hi - lo), sub->chars, sub->length);
            }
            if (!at && (c.is("index") || c.is("rindex")))
            {
                c.vm->runtime_error("ValueError: substring not found");
                return -1;
            }
            return c.give(val_int(at ? (int64_t)(at - s->chars) : -1));
        }

        /* startswith and endswith: one string or a tuple of them, with start and end */
        int str_affix(MethodCall &c, const ObjString *s, bool prefix)
        {
            if (!c.count(1, 3))
                return -1;
            int64_t lo, hi;
            if (!search_bounds(c, 1, s->length, &lo, &hi))
                return -1;
            const bool many = is_array(c.args[0]);
            const int n = many ? arr_count(as_array(c.args[0])) : 1;
            for (int i = 0; i < n; i++)
            {
                const Value v = many ? as_array(c.args[0])->data[i] : c.args[0];
                if (!is_string(v))
                {
                    c.vm->runtime_error(many ? "TypeError: tuple for %s must only contain str, not %s"
                                             : "TypeError: %s first arg must be str or a tuple of str, not %s",
                                        prefix ? "startswith" : "endswith", zen_type_name(v));
                    return -1;
                }
                const ObjString *part = as_string(v);
                if (part->length <= hi - lo &&
                    memcmp(s->chars + (prefix ? lo : hi - part->length), part->chars, (size_t)part->length) == 0)
                    return c.give(val_bool(true));
            }
            return c.give(val_bool(false));
        }

        ZEN_SMALL_END
        /* The text as CPython's is...() see it: ASCII classes, and the bytes of any other character count as letters. */
        int str_test(MethodCall &c, const ObjString *s)
        {
            const char *n = c.name + 2;
            const bool ident = !strcmp(n, "identifier"), title = !strcmp(n, "title"), ascii = !strcmp(n, "ascii"),
                       printable = !strcmp(n, "printable");
            if (!ident && !title && !ascii && !printable && strcmp(n, "decimal") != 0 && strcmp(n, "numeric") != 0)
                return 0;
            if (!c.count(0, 0))
                return -1;
            bool ok = s->length > 0 || ascii || printable;
            bool in_word = false, cased = false;
            for (int i = 0; i < s->length && ok; i++)
            {
                const unsigned char ch = (unsigned char)s->chars[i];
                const bool upper = ch >= 'A' && ch <= 'Z', lower = ch >= 'a' && ch <= 'z', digit = ch >= '0' && ch <= '9';
                if (ident)
                    ok = upper || lower || ch == '_' || ch >= 0x80 || (digit && i > 0);
                else if (ascii)
                    ok = ch < 0x80;
                else if (printable)
                    ok = ch >= 0x20 && ch != 0x7F;
                else if (title)
                {
                    ok = upper ? !in_word : !lower || in_word;
                    in_word = upper || lower || ch >= 0x80;
                    cased |= upper || lower;
                }
                else
                    ok = digit;
            }
            return c.give(val_bool(ok && (cased || !title)));
        }

        ZEN_SMALL_BEGIN
        int64_t code_point(const char *&p, const char *end)
        {
            const unsigned char b = (unsigned char)*p++;
            if (b < 0xC0)
                return b;
            int more = b >= 0xF0 ? 3 : b >= 0xE0 ? 2 : 1;
            int64_t cp = b & (0x3F >> more);
            for (; more > 0 && p < end && ((unsigned char)*p & 0xC0) == 0x80; more--)
                cp = (cp << 6) | ((unsigned char)*p++ & 0x3F);
            return cp;
        }

        void append_code_point(ct::String &out, int64_t cp)
        {
            if (cp < 0x80)
                out += (char)cp;
            else if (cp < 0x800)
                out += (char)(0xC0 | (cp >> 6));
            else if (cp < 0x10000)
            {
                out += (char)(0xE0 | (cp >> 12));
                out += (char)(0x80 | ((cp >> 6) & 0x3F));
            }
            else
            {
                out += (char)(0xF0 | (cp >> 18));
                out += (char)(0x80 | ((cp >> 12) & 0x3F));
                out += (char)(0x80 | ((cp >> 6) & 0x3F));
            }
            if (cp >= 0x80)
                out += (char)(0x80 | (cp & 0x3F));
        }

        int str_translate(MethodCall &c, const ObjString *s)
        {
            if (!c.count(1, 1))
                return -1;
            if (!is_map(c.args[0]))
            {
                c.vm->runtime_error("TypeError: translate() needs a dict, as str.maketrans() makes it, not '%s'",
                                    zen_type_name(c.args[0]));
                return -1;
            }
            ct::String out;
            const char *p = s->chars, *end = p + s->length;
            while (p < end)
            {
                const char *from = p;
                bool found = false;
                const Value to = map_get(as_map(c.args[0]), val_int(code_point(p, end)), &found);
                if (!found)
                    out.append(from, (size_t)(p - from));
                else if (is_string(to))
                    out.append(as_string(to)->chars, (size_t)as_string(to)->length);
                else if (is_int(to) && to.as.integer >= 0 && to.as.integer < 0x110000)
                    append_code_point(out, to.as.integer);
                else if (!is_nil(to))
                {
                    c.vm->runtime_error("TypeError: character mapping must return integer, None or str");
                    return -1;
                }
            }
            return c.give_text(out.c_str(), (int)out.size());
        }

        /* str.maketrans({"a": "b", ...}) or str.maketrans("abc", "xyz"[, "to delete"]) */
        int str_maketrans(MethodCall &c)
        {
            if (!c.count(1, 3))
                return -1;
            ObjMap *table = new_map(c.gc);
            if (c.nargs == 1)
            {
                if (!is_map(c.args[0]))
                {
                    c.vm->runtime_error("TypeError: if you give only one argument to maketrans it must be a dict");
                    return -1;
                }
                const ObjMap *from = as_map(c.args[0]);
                for (int32_t i = 0; i < from->capacity; i++)
                {
                    if (from->nodes[i].hash == 0xFFFFFFFFu)
                        continue;
                    Value key = from->nodes[i].key;
                    if (is_string(key))
                    {
                        const char *p = as_string(key)->chars, *end = p + as_string(key)->length;
                        const int64_t cp = p < end ? code_point(p, end) : -1;
                        if (cp < 0 || p != end)
                        {
                            c.vm->runtime_error("ValueError: string keys in translate table must be of length 1");
                            return -1;
                        }
                        key = val_int(cp);
                    }
                    map_set(c.gc, table, key, from->nodes[i].value);
                }
                return c.give(val_obj((Obj *)table));
            }
            for (int k = 0; k < c.nargs; k++)
                if (!is_string(c.args[k]))
                {
                    c.vm->runtime_error("TypeError: maketrans() argument %d must be str, not %s", k + 1, zen_type_name(c.args[k]));
                    return -1;
                }
            const char *p = as_string(c.args[0])->chars, *p_end = p + as_string(c.args[0])->length;
            const char *q = as_string(c.args[1])->chars, *q_end = q + as_string(c.args[1])->length;
            while (p < p_end && q < q_end)
            {
                const int64_t from = code_point(p, p_end);
                map_set(c.gc, table, val_int(from), val_int(code_point(q, q_end)));
            }
            if (p < p_end || q < q_end)
            {
                c.vm->runtime_error("ValueError: the first two maketrans arguments must have equal length");
                return -1;
            }
            if (c.nargs == 3)
            {
                p = as_string(c.args[2])->chars;
                p_end = p + as_string(c.args[2])->length;
                while (p < p_end)
                    map_set(c.gc, table, val_int(code_point(p, p_end)), val_nil());
            }
            return c.give(val_obj((Obj *)table));
        }

        int str_expandtabs(MethodCall &c, const ObjString *s)
        {
            if (!c.count(0, 1))
                return -1;
            if (c.nargs == 1 && !is_int(c.args[0]))
            {
                c.vm->runtime_error("TypeError: '%s' object cannot be interpreted as an integer", zen_type_name(c.args[0]));
                return -1;
            }
            const int64_t size = c.nargs == 1 ? c.args[0].as.integer : 8;
            ct::String out;
            int64_t column = 0;
            for (int i = 0; i < s->length; i++)
            {
                const unsigned char ch = (unsigned char)s->chars[i];
                if (ch == '\t')
                {
                    const int64_t pad = size > 0 ? size - column % size : 0;
                    if (pad > 0x7FFFFFFF - (int64_t)out.size())
                    {
                        c.vm->runtime_error("OverflowError: new string is too long");
                        return -1;
                    }
                    out.append((size_t)pad, ' ');
                    column += pad;
                    continue;
                }
                out += (char)ch;
                if (ch == '\n' || ch == '\r')
                    column = 0;
                else
                    column += (ch & 0xC0) != 0x80;
            }
            return c.give_text(out.c_str(), (int)out.size());
        }

        /* s.encode() and s.decode(): a zen string is UTF-8 bytes already, so what a script passes on to hashlib, zlib or a
        ** file opened with "wb" is the string itself. */
        int str_recode(MethodCall &c, const ObjString *s)
        {
            if (!c.count(0, 2))
                return -1;
            ct::String want;
            if (c.nargs >= 1 && is_string(c.args[0]))
                for (int i = 0; i < as_string(c.args[0])->length; i++)
                    if (as_string(c.args[0])->chars[i] != '-' && as_string(c.args[0])->chars[i] != '_')
                        want += (char)(as_string(c.args[0])->chars[i] | 0x20);
            const bool ascii = want == "ascii";
            if (c.nargs >= 1 && !ascii && want != "utf8")
            {
                c.vm->runtime_error("ValueError: %s() knows 'utf-8' and 'ascii' only (strings are UTF-8 bytes)", c.name);
                return -1;
            }
            for (int i = 0; ascii && i < s->length; i++)
                if ((unsigned char)s->chars[i] >= 0x80)
                {
                    c.vm->runtime_error("ValueError: 'ascii' codec can't %s byte 0x%02x in position %d: ordinal not in range(128)",
                                        c.name, (unsigned char)s->chars[i], i);
                    return -1;
                }
            return c.give(c.self);
        }

        int str_method(MethodCall &c)
        {
            const ObjString *s = as_string(c.self);
            if (c.is("startswith") || c.is("starts_with"))
                return str_affix(c, s, true);
            if (c.is("endswith") || c.is("ends_with"))
                return str_affix(c, s, false);
            if (c.is("find") || c.is("rfind") || c.is("index") || c.is("rindex") || c.is("count"))
                return str_search(c, s);
            if (c.is("removeprefix") || c.is("removesuffix"))
            {
                if (!c.count(1, 1))
                    return -1;
                if (!is_string(c.args[0]))
                {
                    c.vm->runtime_error("TypeError: %s() argument must be str, not %s", c.name, zen_type_name(c.args[0]));
                    return -1;
                }
                const ObjString *part = as_string(c.args[0]);
                const int left = s->length - part->length;
                const bool prefix = c.is("removeprefix");
                if (left < 0 || part->length == 0 || memcmp(s->chars + (prefix ? 0 : left), part->chars, (size_t)part->length) != 0)
                    return c.give(c.self);
                return c.give_text(s->chars + (prefix ? part->length : 0), left);
            }
            if (c.is("casefold")) /* as lower(): ASCII letters only */
            {
                if (!c.count(0, 0))
                    return -1;
                ct::String low;
                low.append(s->chars, (size_t)s->length);
                for (size_t i = 0; i < low.size(); i++)
                    if (low[i] >= 'A' && low[i] <= 'Z')
                        low[i] = (char)(low[i] + 32);
                return c.give_text(low.c_str(), s->length);
            }
            if (c.is("expandtabs"))
                return str_expandtabs(c, s);
            if (c.is("translate"))
                return str_translate(c, s);
            if (c.is("maketrans"))
                return str_maketrans(c);
            if (c.is("encode") || c.is("decode"))
                return str_recode(c, s);
            if (c.is("format_map"))
            {
                if (!c.count(1, 1))
                    return -1;
                ObjMap *const named = c.vm->mapping_of(c.args[0]);
                if (!named)
                {
                    if (!c.vm->had_error())
                        c.vm->runtime_error("TypeError: format_map() needs a dict, not '%s'", zen_type_name(c.args[0]));
                    return -1;
                }
                *c.out = zen_str_format(c.vm, as_string(c.self), nullptr, 0, named);
                return c.vm->had_error() ? -1 : 1;
            }
            return c.name[0] == 'i' && c.name[1] == 's' ? str_test(c, s) : 0;
        }

        int list_method(MethodCall &c)
        {
            ObjArray *list = as_array(c.self);
            if (c.is("index"))
            {
                if (!c.count(1, 3))
                    return -1;
                int64_t lo, hi;
                if (!search_bounds(c, 1, arr_count(list), &lo, &hi))
                    return -1;
                for (int64_t i = lo; i < hi && i < arr_count(list); i++)
                {
                    const bool same = values_deep_equal(list->data[i], c.args[0]);
                    if (c.vm->key_error_)
                        return -1;
                    if (same)
                        return c.give(val_int(i));
                }
                ct::String text;
                zen_append_value(c.vm, text, c.args[0], true);
                if (!c.vm->had_error())
                    c.vm->runtime_error("ValueError: %s is not in list", text.c_str());
                return -1;
            }
            if (c.is("extend"))
            {
                Value items;
                if (!c.count(1, 1) || !zen_spread_to_array(c.vm, c.args[0], &items))
                    return -1;
                array_push_n(c.gc, list, as_array(items)->data, arr_count(as_array(items)));
                return c.give(val_nil());
            }
            return 0;
        }

        /* dict.fromkeys(keys, value=None) */
        int dict_fromkeys(MethodCall &c)
        {
            if (!c.count(1, 2))
                return -1;
            ObjMap *m = new_map(c.gc);
            const Value value = c.nargs >= 2 ? c.args[1] : val_nil();
            const bool ok = for_each_item(c.vm, c.args[0], [&](Value key) {
                map_set(c.gc, m, key, value);
                return !c.vm->key_error_;
            });
            return ok ? c.give(val_obj((Obj *)m)) : -1;
        }

        int dict_method(MethodCall &c)
        {
            ObjMap *m = as_map(c.self);
            if (c.is("fromkeys"))
                return dict_fromkeys(c);
            if (!c.is("popitem"))
                return 0;
            if (!c.count(0, 0))
                return -1;
            /* the newest entry; the table takes its place back, or emptying a big dict would walk the freed tail each time */
            int32_t i = m->free_head - 1;
            while (i >= 0 && m->nodes[i].hash == 0xFFFFFFFFu)
                i--;
            if (i < 0)
            {
                c.vm->runtime_error("KeyError: popitem(): dictionary is empty");
                return -1;
            }
            ObjArray *pair = new_tuple(c.gc, 2);
            array_push(c.gc, pair, m->nodes[i].key);
            array_push(c.gc, pair, m->nodes[i].value);
            if (map_delete(m, pair->data[0]))
                m->free_head = i;
            return c.give(val_obj((Obj *)pair));
        }

        /* An argument of a set method as a set: itself, or a new one with the items of any iterable. */
        ObjSet *as_operand(MethodCall &c, Value v)
        {
            if (is_set(v))
                return as_set(v);
            ObjSet *made = new_set(c.gc);
            return zen_set_fill(c.vm, made, v) ? made : nullptr;
        }

        /* Drops from s the items whose presence in `other` is `present`. */
        void drop_items(ObjSet *s, ObjSet *other, bool present)
        {
            if (present && s != other && other->count < s->count) /* a sieve takes a few items from a big set, many times */
            {
                for (int32_t i = 0; i < other->capacity; i++)
                    if (other->nodes[i].hash != 0xFFFFFFFFu)
                        set_remove(s, other->nodes[i].key);
                return;
            }
            for (int32_t i = 0; i < s->capacity; i++)
            {
                if (s->nodes[i].hash == 0xFFFFFFFFu)
                    continue;
                const Value key = s->nodes[i].key;
                if (s == other ? present : set_contains(other, key) == present)
                    set_remove(s, key);
            }
        }

        int set_method(MethodCall &c)
        {
            ObjSet *s = as_set(c.self);
            const bool subset = c.is("issubset"), superset = c.is("issuperset");
            if (subset || superset || c.is("isdisjoint"))
            {
                if (!c.count(1, 1))
                    return -1;
                ObjSet *other = as_operand(c, c.args[0]);
                if (!other)
                    return -1;
                if (subset ? s->count > other->count : superset && s->count < other->count)
                    return c.give(val_bool(false));
                const bool swap = superset || (!subset && other->count < s->count);
                ObjSet *walk = swap ? other : s, *look = swap ? s : other;
                bool ok = true;
                for (int32_t i = 0; i < walk->capacity && ok; i++)
                    if (walk->nodes[i].hash != 0xFFFFFFFFu)
                        ok = set_contains(look, walk->nodes[i].key) == (subset || superset);
                return c.vm->key_error_ ? -1 : c.give(val_bool(ok));
            }
            if (c.is("pop"))
            {
                if (!c.count(0, 0))
                    return -1;
                if (s->count == 0)
                {
                    c.vm->runtime_error("KeyError: pop from an empty set");
                    return -1;
                }
                /* down from the node freed last: the next pop is one step away, so a set used as a work list stays O(1) */
                int32_t i = s->free_head < 0 ? s->capacity : s->free_head;
                do
                    i = i > 0 ? i - 1 : s->capacity - 1;
                while (s->nodes[i].hash == 0xFFFFFFFFu);
                const Value item = s->nodes[i].key;
                set_remove(s, item);
                return c.give(item);
            }

            /* union and update, ...: the same work on a copy or on the set itself */
            enum { UNION, INTERSECTION, DIFFERENCE, SYMMETRIC, COPY } kind;
            bool in_place = false;
            if (c.is("union") || (in_place = c.is("update")))
                kind = UNION;
            else if (c.is("intersection") || (in_place = c.is("intersection_update")))
                kind = INTERSECTION;
            else if (c.is("difference") || (in_place = c.is("difference_update")))
                kind = DIFFERENCE;
            else if (c.is("symmetric_difference") || (in_place = c.is("symmetric_difference_update")))
                kind = SYMMETRIC;
            else if (c.is("copy"))
                kind = COPY;
            else
                return 0;
            if ((kind == SYMMETRIC || kind == COPY) && !c.count(kind == SYMMETRIC, kind == SYMMETRIC))
                return -1;
            if (kind == INTERSECTION && !in_place && c.nargs == 1 && is_set(c.args[0]) && as_set(c.args[0])->count < s->count)
            {
                ObjSet *few = as_set(c.args[0]), *both = new_set(c.gc);
                for (int32_t i = 0; i < few->capacity; i++)
                    if (few->nodes[i].hash != 0xFFFFFFFFu && set_contains(s, few->nodes[i].key))
                        set_add(c.gc, both, few->nodes[i].key);
                return c.vm->key_error_ ? -1 : c.give(val_obj((Obj *)both));
            }
            if (!in_place)
            {
                ObjSet *copy = new_set(c.gc);
                for (int32_t i = 0; i < s->capacity; i++)
                    if (s->nodes[i].hash != 0xFFFFFFFFu)
                        set_add(c.gc, copy, s->nodes[i].key);
                s = copy;
            }
            for (int a = 0; a < c.nargs; a++)
            {
                if (kind == UNION)
                {
                    if (!zen_set_fill(c.vm, s, c.args[a]))
                        return -1;
                    continue;
                }
                ObjSet *other = as_operand(c, c.args[a]);
                if (!other)
                    return -1;
                if (kind == SYMMETRIC && s != other)
                {
                    for (int32_t i = 0; i < other->capacity; i++)
                        if (other->nodes[i].hash != 0xFFFFFFFFu && !set_remove(s, other->nodes[i].key))
                            set_add(c.gc, s, other->nodes[i].key);
                }
                else
                    drop_items(s, other, kind != INTERSECTION);
            }
            if (c.vm->key_error_)
                return -1;
            return c.give(in_place ? val_nil() : val_obj((Obj *)s));
        }

        int number_method(MethodCall &c)
        {
            if (is_float(c.self))
            {
                if (!c.is("is_integer"))
                    return 0;
                const double d = c.self.as.number;
                return c.count(0, 0) ? c.give(val_bool(zen_isfinite(d) && floor(d) == d)) : -1;
            }
            const bool length = c.is("bit_length"), ones = c.is("bit_count");
            if (!length && !ones && !c.is("is_integer") && !c.is("conjugate"))
                return 0;
            if (!c.count(0, 0))
                return -1;
            const int64_t v = to_integer(c.self);
            if (!length && !ones)
                return c.give(c.name[0] == 'i' ? val_bool(true) : val_int(v));
            int n = 0;
            for (uint64_t mag = v < 0 ? 0 - (uint64_t)v : (uint64_t)v; mag; mag >>= 1)
                n += length || (mag & 1);
            return c.give(val_int(n));
        }

        int range_method(MethodCall &c)
        {
            const ObjRange *r = as_range(c.self);
            const bool index = c.is("index");
            if (!index && !c.is("count"))
                return 0;
            if (!c.count(1, 1))
                return -1;
            const Value v = c.args[0];
            if (is_int(v) || is_bool(v))
            {
                const int64_t x = to_integer(v);
                const bool in_order = r->step > 0 ? x >= r->start && x < r->stop : x <= r->start && x > r->stop;
                const uint64_t gap = r->step > 0 ? (uint64_t)x - (uint64_t)r->start : (uint64_t)r->start - (uint64_t)x;
                const uint64_t step = r->step > 0 ? (uint64_t)r->step : 0 - (uint64_t)r->step;
                if (in_order && gap % step == 0)
                    return c.give(val_int(index ? (int64_t)(gap / step) : 1));
            }
            if (!index)
                return c.give(val_int(0));
            ct::String text;
            zen_append_value(c.vm, text, v, true);
            if (!c.vm->had_error())
                c.vm->runtime_error("ValueError: %s is not in range", text.c_str());
            return -1;
        }

        int dispatch(MethodCall &c)
        {
            if (is_string(c.self))
                return str_method(c);
            if (is_array(c.self))
                return list_method(c);
            if (is_map(c.self))
                return dict_method(c);
            if (is_set(c.self))
                return set_method(c);
            if (is_int(c.self) || is_float(c.self) || is_bool(c.self))
                return number_method(c);
            if (is_range(c.self))
                return range_method(c);
            if (!is_native(c.self) || !as_native(c.self)->name)
                return 0;

            /* a method taken from the type: str.lower(s) is s.lower() */
            const char *type = as_native(c.self)->name->chars;
            if (!strcmp(type, "str") && c.is("maketrans"))
                return str_maketrans(c);
            if (!strcmp(type, "dict") && c.is("fromkeys"))
                return dict_fromkeys(c);
            const bool known = !strcmp(type, "str") || !strcmp(type, "list") || !strcmp(type, "tuple") || !strcmp(type, "dict") ||
                               !strcmp(type, "set") || !strcmp(type, "frozenset") || !strcmp(type, "int") || !strcmp(type, "float");
            if (!known)
                return 0;
            if (c.nargs < 1)
            {
                c.vm->runtime_error("TypeError: unbound method %s.%s() needs an argument", type, c.name);
                return -1;
            }
            const Value self = c.args[0];
            const char *has = is_bool(self) ? "int" : is_array(self) ? "list" : zen_type_name(self);
            if (strcmp(has, !strcmp(type, "tuple") ? "list" : !strcmp(type, "frozenset") ? "set" : type) != 0)
            {
                c.vm->runtime_error("TypeError: descriptor '%s' for '%s' objects doesn't apply to a '%s' object", c.name, type,
                                    zen_type_name(self));
                return -1;
            }
            Value bound;
            if (c.vm->builtin_method_value(self, c.vm->make_string(c.name), &bound))
            {
                *c.out = c.vm->call_fn(bound, c.args + 1, c.nargs - 1);
                return c.vm->had_error() ? -1 : 1;
            }
            MethodCall direct = {c.vm, c.gc, self, c.name, c.args + 1, c.nargs - 1, c.out};
            return dispatch(direct);
        }
        ZEN_SMALL_END
    } /* namespace */

    ZEN_SMALL_BEGIN
    bool zen_has_extra_method(Value self, const char *name)
    {
        if (is_map(self) && as_map(self)->is_module)
            return false;
        const char *type = is_native(self) && as_native(self)->name ? as_native(self)->name->chars
                           : is_bool(self) ? "int" : zen_type_name(self);
        const char *names =
            !strcmp(type, "str") ? " startswith endswith find rfind index rindex count removeprefix removesuffix casefold expandtabs"
                                   " translate maketrans encode decode format_map isidentifier istitle isascii isprintable"
                                   " isdecimal isnumeric "
            : !strcmp(type, "list") || !strcmp(type, "tuple") ? " index extend "
            : !strcmp(type, "dict") ? " fromkeys popitem "
            : !strcmp(type, "set") || !strcmp(type, "frozenset") ? " issubset issuperset isdisjoint pop union update intersection intersection_update difference"
                                     " difference_update symmetric_difference symmetric_difference_update copy "
            : !strcmp(type, "int") ? " bit_length bit_count is_integer conjugate "
            : !strcmp(type, "float") ? " is_integer "
            : !strcmp(type, "range") ? " index count " : "";
        const size_t n = strlen(name);
        for (const char *p = strstr(names, name); n > 0 && p; p = strstr(p + 1, name))
            if (p > names && p[-1] == ' ' && p[n] == ' ')
                return true;
        return false;
    }

    int zen_extra_method(VM *vm, Value self, const char *name, Value *args, int nargs, Value *out)
    {
        GC *gc = &vm->get_gc();
        gc_pause(gc);
        MethodCall call = {vm, gc, self, name, args, nargs, out};
        const int done = dispatch(call);
        gc_resume(gc);
        if (done < 0)
            vm->key_error_ = false; /* the error a __hash__ or __eq__ left is raised now */
        return done;
    }
    ZEN_SMALL_END
} /* namespace zen */
