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

    /* Where a walk of the table that starts now has to stop. A dict appends new
    ** keys after free_head; a set fills any free node, so only its capacity bounds
    ** it. */
    static inline uint32_t iter_table_begin(const ObjMap *m) { return (uint32_t)m->free_head; }
    static inline uint32_t iter_table_begin(ObjSet *s)
    {
        s->walk_count = s->count;
        return (uint32_t)s->capacity;
    }

    /* At the end of a walk: has a dict grown, or a set changed its size? A walk of the same set started inside the
    ** loop records the size again, so the outer one then misses a change made before it. */
    static inline bool iter_table_unchanged(const ObjMap *m, uint32_t end) { return (uint32_t)m->free_head == end; }
    static inline bool iter_table_unchanged(const ObjSet *s, uint32_t end)
    {
        return (((uint32_t)s->capacity ^ end) | (uint32_t)(s->count ^ s->walk_count)) == 0;
    }

    /* the keys of a dict (ObjMap) or the items of a set (ObjSet), in table order.
    ** A walk never goes past the end the table had when it began, so it finishes
    ** even if the body adds an entry on every step; nodes below that end stay
    ** allocated (map_clear and set_clear keep them). `pos` is 0 before the first
    ** step, then holds that end above the next node to look at. 1: `out` set; 0:
    ** the end; -1: the end, and the table has changed since the walk began. */
    template <class Table>
    static ZEN_ALWAYS_INLINE int iter_step_table(Table *t, int64_t &pos, Value &out)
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
            if (pos != 0)
                return iter_table_unchanged(t, end) ? 0 : -1;
            const uint32_t now = iter_table_begin(t);
            if (now == 0)
                return 0;
            pos = (int64_t)((uint64_t)now << 32); /* first step */
        }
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
