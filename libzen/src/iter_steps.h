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
        out = val_obj((Obj *)char_string(gc, (uint8_t)safe_string_chars(s)[pos]));
        ++pos;
        return true;
    }

    /* The keys of a dict, in table order. A walk never goes past the end the dict had
    ** when it began (new keys are appended after free_head), so it finishes even if
    ** the body adds an entry on every step; nodes below that end stay allocated
    ** (map_clear keeps them). `pos` is 0 before the first step, then holds that end
    ** above the next node to look at. 1: `out` set; 0: the end; -1: the end, and the
    ** dict has grown since the walk began. */
    static ZEN_ALWAYS_INLINE int iter_step_table(const ObjMap *t, int64_t &pos, Value &out)
    {
        for (;;)
        {
            uint32_t i = (uint32_t)pos;
            const uint32_t end = (uint32_t)((uint64_t)pos >> 32);
            while (i < end && t->nodes[i].hash == 0xFFFFFFFFu)
                i++;
            if (__builtin_expect(i < end, 1))
            {
                out = t->nodes[i].key;
                pos = (int64_t)(((uint64_t)end << 32) | (i + 1));
                return 1;
            }
            const uint32_t now = (uint32_t)t->free_head;
            if (pos != 0)
                return now == end ? 0 : -1;
            if (now == 0)
                return 0;
            pos = (int64_t)((uint64_t)now << 32); /* first step */
        }
    }

    /* The items of a set. `pos` holds the size the walk began with above the next node.
    ** The bound is the live capacity, never one remembered: `s &= t` and friends
    ** replace the node array. -1: the size is not the one the walk began with. */
    static ZEN_ALWAYS_INLINE int iter_step_table(const ObjSet *t, int64_t &pos, Value &out)
    {
        uint32_t i = (uint32_t)pos;
        const uint32_t size = pos ? (uint32_t)((uint64_t)pos >> 32) : (uint32_t)t->count;
        if (__builtin_expect(size != (uint32_t)t->count, 0))
            return -1;
        const uint32_t end = (uint32_t)t->capacity;
        while (i < end && t->nodes[i].hash == 0xFFFFFFFFu)
            i++;
        if (i >= end)
            return 0;
        out = t->nodes[i].key;
        pos = (int64_t)(((uint64_t)size << 32) | (i + 1));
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
