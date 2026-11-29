#ifndef ZEN_TEXT_INTERNAL_H
#define ZEN_TEXT_INTERNAL_H

#include <ct/string.hpp>
#include "vm.h"

namespace zen
{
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
