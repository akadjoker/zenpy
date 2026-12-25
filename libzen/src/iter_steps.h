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

    /* Where the nodes of a walk end, set when it starts. A dict appends new keys after free_head; a set fills any free
    ** node, so only its capacity bounds it. */
    static inline void iter_table_mark(ObjMap *m) { m->walk_end = m->free_head; }
    static inline void iter_table_mark(ObjSet *) {}
    static inline uint32_t iter_table_end(const ObjMap *m) { return (uint32_t)m->walk_end; }
    static inline uint32_t iter_table_end(const ObjSet *s) { return (uint32_t)s->capacity; }

    /* At the end: did keys take the place of others, so that the size is the same? A walk of the same dict started inside
    ** the loop moves the mark, so the outer one then goes on into the keys that were new before it. */
    static inline bool iter_table_replaced(const ObjMap *m, uint32_t i)
    {
        while (i < (uint32_t)m->free_head && m->nodes[i].hash == 0xFFFFFFFFu)
            i++;
        return i < (uint32_t)m->free_head;
    }
    static inline bool iter_table_replaced(const ObjSet *, uint32_t) { return false; }

    /* The position of a walk that starts now: the size of the table above the next node to look at. */
    template <class Table>
    static inline int64_t iter_table_start(Table *t)
    {
        iter_table_mark(t);
        return (int64_t)((uint64_t)(uint32_t)t->count << 32);
    }

    /* the keys of a dict (ObjMap) or the items of a set (ObjSet), in table order. `pos` is 0 before the first step, or
    ** iter_table_start(). Every step compares the size, as in CPython. The nodes are never released while the table lives
    ** (map_clear and set_clear keep them). 1: `out` set; 0: the end; -1: the table has changed since the walk began. */
    template <class Table>
    static ZEN_ALWAYS_INLINE int iter_step_table(Table *t, int64_t &pos, Value &out)
    {
        if (__builtin_expect((uint32_t)((uint64_t)pos >> 32) != (uint32_t)t->count, 0))
        {
            if (pos != 0)
                return -1;
            pos = iter_table_start(t); /* first step */
        }
        uint32_t i = (uint32_t)pos;
        const uint32_t end = iter_table_end(t);
        while (i < end && t->nodes[i].hash == 0xFFFFFFFFu)
            i++;
        if (__builtin_expect(i >= end, 0))
            return iter_table_replaced(t, i) ? -1 : 0;
        out = t->nodes[i].key;
        pos += (int64_t)(i + 1 - (uint32_t)pos);
        return 1;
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
