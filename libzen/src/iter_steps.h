#ifndef ZEN_ITER_STEPS_H
#define ZEN_ITER_STEPS_H

#include "vm.h"
#include <ct/vector.hpp>
#include <cstring>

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

    /* A dict appends new keys after free_head; a set fills any free node, so only its capacity bounds it. */
    static inline uint32_t iter_table_end(const ObjMap *m) { return (uint32_t)m->free_head; }
    static inline uint32_t iter_table_end(const ObjSet *s) { return (uint32_t)s->capacity; }

    /* A dict gives no more keys than it had, for a loop that puts new ones in the place of the old would not end. */
    static inline bool iter_table_gave_all(const ObjMap *m, uint32_t given) { return given >= (uint32_t)m->count; }
    static inline bool iter_table_gave_all(const ObjSet *, uint32_t) { return false; }

    static inline void iter_table_walked(ObjMap *m) { m->walked = true; }
    static inline void iter_table_walked(ObjSet *) {}

    /* The position of a walk that starts now: the size of the table above the next node to look at. */
    template <class Table>
    static inline int64_t iter_table_start(Table *t)
    {
        iter_table_walked(t);
        return (int64_t)((uint64_t)(uint32_t)t->count << 32);
    }

    /* the keys of a dict (ObjMap) or the items of a set (ObjSet), in table order. `pos` is 0 before the first step, or
    ** iter_table_start() with `skipped` 0; skipped counts the deleted nodes passed over. Every step compares the size, as
    ** in CPython. The nodes are never released while the table lives (map_clear and set_clear keep them). 1: `out` set;
    ** 0: the end; -1: the table has changed since the walk began. */
    template <class Table>
    static ZEN_ALWAYS_INLINE int iter_step_table(Table *t, int64_t &pos, Value &out, uint32_t &skipped)
    {
        if (__builtin_expect((uint32_t)((uint64_t)pos >> 32) != (uint32_t)t->count, 0))
        {
            if (pos != 0)
                return -1;
            pos = iter_table_start(t); /* first step */
            skipped = 0;
        }
        const uint32_t from = (uint32_t)pos, end = iter_table_end(t);
        uint32_t i = from;
        while (i < end && t->nodes[i].hash == 0xFFFFFFFFu)
            i++;
        if (i >= end)
            return 0;
        skipped += i - from;
        if (iter_table_gave_all(t, i - skipped))
            return -1;
        out = t->nodes[i].key;
        pos += (int64_t)(i + 1 - from);
        return 1;
    }

    /* the same for a walk during which no script runs */
    template <class Table>
    static ZEN_ALWAYS_INLINE int iter_step_table(Table *t, int64_t &pos, Value &out)
    {
        uint32_t skipped = (uint32_t)pos;
        return iter_step_table(t, pos, out, skipped);
    }

    /* A position in a Value, with the skipped nodes in its spare bytes (vx) */
    static inline Value iter_table_position(int64_t pos, uint32_t skipped)
    {
        Value v = val_int(pos);
        memcpy(&v.vx, &skipped, sizeof skipped);
        return v;
    }
    static inline uint32_t iter_table_skipped(const Value &position)
    {
        uint32_t skipped;
        memcpy(&skipped, &position.vx, sizeof skipped);
        return skipped;
    }

    /* what CPython says for the -1 */
    static inline const char *iter_table_error(const ObjMap *m, int64_t pos)
    {
        return (uint32_t)((uint64_t)pos >> 32) != (uint32_t)m->count ? "RuntimeError: dictionary changed size during iteration"
                                                                     : "RuntimeError: dictionary keys changed during iteration";
    }
    static inline const char *iter_table_error(const ObjSet *, int64_t) { return "RuntimeError: Set changed size during iteration"; }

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
