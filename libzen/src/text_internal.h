#ifndef ZEN_TEXT_INTERNAL_H
#define ZEN_TEXT_INTERNAL_H

#include <ct/string.hpp>
#include <cstring>
#include "vm.h"

namespace zen
{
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
