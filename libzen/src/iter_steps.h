#ifndef ZEN_ITER_STEPS_H
#define ZEN_ITER_STEPS_H

#include "vm.h"
#include <ct/vector.hpp>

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
        int64_t cur;
        if (!range_item(r, (uint64_t)pos, &cur))
            return false;
        out = val_int(cur);
        ++pos;
        return true;
    }

    /* Where VM::iterator_drain puts the items: at the end of `items`, until it has `limit`. */
    struct ItemList
    {
        ct::Vector<Value> &items;
        size_t limit;
        bool full() const { return items.size() >= limit; }
    };

    /* A walk over any iterable from a native. Natives run with the collector paused, and a script's collect() waits
    ** for them (VM::collect_from_script), so what is held here needs no root. */
    struct IterWalk
    {
        Value src;
        Value pos = val_int(0);

        explicit IterWalk(Value iterable) : src(iterable) {}
        /* 1: an item is in *out; 0: the end; -1: the error is set */
        int next(VM *vm, Value *out)
        {
            int r;
            while ((r = vm->iter_step(&src, &pos, out)) == 2)
                ;
            return r;
        }
    };

    /* each(item) for the items of any iterable until it returns false. A list's length is read at every turn: the
    ** callback may change it. False with the error set. */
    template <class Each>
    static bool for_each_item(VM *vm, Value src, Each &&each)
    {
        if (is_array(src))
        {
            ObjArray *list = as_array(src);
            for (int32_t i = 0; i < arr_count(list); i++)
                if (!each(list->data[i]))
                    break;
            return !vm->had_error();
        }
        IterWalk walk(src);
        const bool direct = VM::is_iterator(src);
        Value item;
        int r;
        while ((r = direct ? vm->iterator_step(as_instance(src), &item) : walk.next(vm, &item)) > 0)
            if (!each(item))
                break;
        return r >= 0 && !vm->had_error();
    }
}

#endif /* ZEN_ITER_STEPS_H */
