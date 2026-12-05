#ifndef ZEN_ITER_STEPS_H
#define ZEN_ITER_STEPS_H

#include "vm.h"

namespace zen
{
    /* The one step of str, dict, set and range, for OP_FOR_NEXT, VM::iter_step and
    ** py_collect. The position comes in and goes out as an integer (no Value), the
    ** item is written to `out` only when there is one: true with `out` set, false at
    ** the end. */

    /* a string: one-character strings */
    static inline bool iter_step_string(GC *gc, const Value &s, int64_t &pos, Value &out)
    {
        if (pos >= safe_string_len(s))
            return false;
        out = val_obj((Obj *)new_string(gc, safe_string_chars(s) + pos, 1));
        ++pos;
        return true;
    }

    /* the keys of a dict (ObjMap) or the items of a set (ObjSet), in table order. `pos` is 0 before
    ** the first step, then holds the count of that moment above the next node to look at. 1: `out`
    ** set; 0: the end; -1: the table has grown since the first step. A new entry goes after the ones
    ** being walked, so a loop that adds one per step would never end. */
    template <class Table>
    static inline int iter_step_table(const Table *t, int64_t &pos, Value &out)
    {
        const int64_t at_start = pos ? pos >> 32 : t->count;
        if (__builtin_expect(t->count > at_start, 0))
            return -1;
        int32_t i = (int32_t)pos;
        while (i < t->capacity && t->nodes[i].hash == 0xFFFFFFFFu)
            i++;
        if (i >= t->capacity)
            return 0;
        out = t->nodes[i].key;
        pos = (at_start << 32) | (uint32_t)(i + 1);
        return 1;
    }

    static inline bool iter_step_range(const ObjRange *r, int64_t &pos, Value &out)
    {
        const int64_t cur = r->start + pos * r->step;
        if (r->step > 0 ? cur >= r->stop : cur <= r->stop)
            return false;
        out = val_int(cur);
        ++pos;
        return true;
    }
}

#endif /* ZEN_ITER_STEPS_H */
