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

    /* builtin_base.cpp: the text print() shows for a value (repr: strings quoted) */
    void zen_append_value(VM *vm, ct::String &out, Value v, bool repr);
    /* The type name Python's messages use: 'NoneType', 'int', 'list', or a class's own name. */
    const char *zen_type_name(Value v);

    /* The containers being printed, to show `[...]` / `{...}` for one that holds itself, as CPython does.
    ** Nesting deeper than the table also shows `...`. */
    struct PrintGuard
    {
        static constexpr int kMax = 256;
        static inline thread_local Obj *stack[kMax];
        static inline thread_local int depth = 0;
        bool pushed = false;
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
        ~PrintGuard() { if (pushed) depth--; }
    };
}

#endif
