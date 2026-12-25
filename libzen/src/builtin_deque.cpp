/*
** builtin_deque.cpp: the native module `_collections`, which has the deque class of `collections`
** (collections.py imports it, as CPython's collections/__init__.py does). Behaviour: Modules/_collectionsmodule.c
** of CPython 3.12. The ring is the one of containers/include/ct/deque.hpp (power-of-two capacity, a head and a count),
** over a list: the instance holds the list in a field, so the collector sees the items with no mark hook. Every slot
** outside the live range is None. append, appendleft, pop, popleft and d[i] are O(1).
*/
#include "module.h"
#include "vm.h"
#include "memory.h"
#include "native_args.h"
#include <cstdlib>

namespace zen
{
    namespace
    {
        /* Not an identifier: a script reaches it with setattr only, and then the checks in deque_open answer. */
        const char kRingField[] = " ring";
        const char kStateName[] = "__zen_deque_state";
        enum
        {
            ST_DEQUE,
            ST_ITERATOR,
            ST_COUNT
        };
        enum
        {
            IT_DEQUE,
            IT_POS,   /* the next index; -1 when it has ended */
            IT_STATE, /* DequeData::state when it was made */
            IT_COUNT
        };

        const int32_t kMinCap = 8;
        const int32_t kMaxCap = 1 << 30;

        ZEN_SMALL_BEGIN
        struct DequeData
        {
            int64_t maxlen; /* -1: none */
            int32_t head;
            int32_t count;
            int32_t cap;    /* 0 (no ring) or a power of two */
            uint32_t state; /* changes when an iterator over it must stop, as deque->state in CPython */
        };

        void deque_dtor(VM *, void *data) { free(data); }

        ZEN_SMALL_END
        /* The native class under an instance of deque or of a script subclass, or nullptr. The field's name is looked
        ** at too: a linker may give one address to equal destructors of two modules. */
        ObjClass *deque_base(Value v)
        {
            if (!is_instance(v))
                return nullptr;
            for (ObjClass *k = as_instance(v)->klass; k; k = k->parent)
                if (k->native_dtor == deque_dtor)
                    return k->num_fields > 0 && strcmp(k->field_names[0]->chars, kRingField) == 0 ? k : nullptr;
            return nullptr;
        }

        struct Deque
        {
            ObjInstance *inst;
            DequeData *d;
            ObjArray *ring; /* nullptr when d->cap is 0 */

            Value &at(int32_t i) const { return ring->data[(d->head + i) & (d->cap - 1)]; }
        };

        /* False with the error set. An instance whose class never ran deque.__init__ is an empty deque. */
        bool deque_open(VM *vm, Value v, Deque *out)
        {
            if (!deque_base(v))
            {
                vm->runtime_error("TypeError: descriptor requires a 'collections.deque' object but received '%s'",
                                  zen_type_name(v));
                return false;
            }
            ObjInstance *inst = as_instance(v);
            DequeData *d = (DequeData *)inst->native_data;
            if (!d)
            {
                d = (DequeData *)calloc(1, sizeof(DequeData));
                if (!d)
                {
                    vm->runtime_error("MemoryError: out of memory");
                    return false;
                }
                d->maxlen = -1;
                inst->native_data = d;
            }
            ObjArray *ring = nullptr;
            if (d->cap)
            {
                const Value f = inst->num_fields > 0 ? inst->fields[0] : val_nil();
                if (!is_array(f) || arr_count(as_array(f)) != d->cap)
                {
                    vm->runtime_error("RuntimeError: the storage of this deque was changed from outside");
                    return false;
                }
                ring = as_array(f);
            }
            *out = {inst, d, ring};
            return true;
        }

        ZEN_SMALL_BEGIN
        void set_ring(VM *vm, const Deque &q, Value v)
        {
            q.inst->fields[0] = v;
            if (is_obj(v))
                gc_write_barrier(&vm->get_gc(), (Obj *)q.inst, v.as.obj);
        }

        /* Moves the items to a ring of `cap` slots (a power of two, room for all of them). */
        void set_capacity(VM *vm, Deque &q, int32_t cap)
        {
            GC *gc = &vm->get_gc();
            gc_pause(gc);
            ObjArray *ring = new_array(gc);
            array_reserve(gc, ring, cap);
            const int32_t n = q.d->count;
            for (int32_t i = 0; i < n; i++)
                ring->data[i] = q.at(i);
            for (int32_t i = n; i < cap; i++)
                ring->data[i] = val_nil();
            ring->end = ring->data + cap;
            ring->cap_end = ring->end;
            q.ring = ring;
            q.d->head = 0;
            q.d->cap = cap;
            set_ring(vm, q, val_obj((Obj *)ring));
            gc_resume(gc);
        }

        ZEN_SMALL_END
        /* Room for `need` items in all; false with the error set. */
        bool reserve(VM *vm, Deque &q, int64_t need)
        {
            if (need <= q.d->cap)
                return true;
            if (need > kMaxCap)
            {
                vm->runtime_error("MemoryError: deque too long");
                return false;
            }
            int32_t cap = q.d->cap ? q.d->cap : kMinCap;
            while (cap < need)
                cap *= 2;
            set_capacity(vm, q, cap);
            return true;
        }

        void put(VM *vm, const Deque &q, int32_t i, Value v)
        {
            q.at(i) = native_shared(v);
            if (is_obj(v))
                gc_write_barrier(&vm->get_gc(), (Obj *)q.ring, v.as.obj);
        }

        Value take(Deque &q, bool left)
        {
            Value &slot = q.at(left ? 0 : q.d->count - 1);
            const Value v = slot;
            slot = val_nil();
            if (left)
                q.d->head = (q.d->head + 1) & (q.d->cap - 1);
            q.d->count--;
            q.d->state++;
            return v;
        }

        /* A ring three quarters empty gives half back: a queue that was long once does not stay big (the collector
        ** walks every slot), and the cost is spread over the pops that emptied it. */
        void maybe_shrink(VM *vm, Deque &q)
        {
            if (q.d->cap > 64 && q.d->count <= q.d->cap / 4)
                set_capacity(vm, q, q.d->cap / 2);
        }

        /* v is kept alive by the caller. */
        bool push(VM *vm, Deque &q, Value v, bool left)
        {
            DequeData *d = q.d;
            if (d->maxlen >= 0 && d->count >= d->maxlen)
            {
                if (d->maxlen == 0)
                {
                    d->state++;
                    return true;
                }
                take(q, !left);
                d->state--; /* one change, not two */
            }
            if (d->count == d->cap && !reserve(vm, q, (int64_t)d->count + 1))
                return false;
            if (left)
                d->head = (d->head - 1) & (d->cap - 1);
            d->count++;
            d->state++;
            put(vm, q, left ? 0 : d->count - 1, v);
            return true;
        }

        ZEN_SMALL_BEGIN
        void drop_items(VM *vm, Deque &q)
        {
            if (q.d->count)
                q.d->state++;
            q.d->head = q.d->count = q.d->cap = 0;
            q.ring = nullptr;
            set_ring(vm, q, val_nil());
        }

        /* The items in a new list, not rooted. Never collects. */
        ObjArray *to_list(VM *vm, const Deque &q)
        {
            GC *gc = &vm->get_gc();
            const int32_t n = q.d->count;
            ObjArray *list = n ? new_array_inline(gc, n) : new_array(gc);
            for (int32_t i = 0; i < n; i++)
                array_push_no_grow(gc, list, q.at(i));
            return list;
        }

        thread_local int state_hint = -1;

        ObjArray *module_state(VM *vm)
        {
            ObjArray *state = native_state(vm, kStateName, ST_COUNT, state_hint);
            if (!state)
                vm->runtime_error("RuntimeError: the state of the _collections module is gone");
            return state;
        }

        /* An empty deque of the native class itself, not rooted. Never collects. */
        bool make_deque(VM *vm, ObjClass *base, int64_t maxlen, Deque *out)
        {
            const Value v = val_obj((Obj *)new_instance(&vm->get_gc(), base));
            if (!deque_open(vm, v, out))
                return false;
            out->d->maxlen = maxlen;
            return true;
        }

        /* Appends what an iterable gives, on the left or on the right. src must be rooted; self is rooted here. */
        bool extend(VM *vm, Value self, Value src, bool left)
        {
            Deque q;
            NativeRoots roots(vm, 4);
            if (!roots.ok() || !deque_open(vm, self, &q))
                return false;
            enum
            {
                SELF,
                SRC,
                POS,
                ITEM
            };
            roots[SELF] = self;
            roots[SRC] = src;
            roots[POS] = val_int(0);
            GC *gc = &vm->get_gc();
            ObjClass *base = deque_base(src);
            if (base && base == as_instance(src)->klass)
            {
                Deque other;
                if (!deque_open(vm, src, &other))
                    return false;
                roots[SRC] = val_obj((Obj *)to_list(vm, other));
            }
            else if (base && src.as.obj == self.as.obj)
            {
                /* d.extend(d) of a subclass: all it gives first, by its own __iter__ */
                NativeRoots all(vm, 1);
                if (!all.ok())
                    return false;
                all[0] = val_obj((Obj *)new_array(gc));
                for (;;)
                {
                    const int step = vm->iter_step(&roots[SRC], &roots[POS], &roots[ITEM]);
                    if (step < 0 || vm->had_error())
                        return false;
                    if (step == 0)
                        break;
                    if (step == 1)
                        array_push(gc, as_array(all[0]), roots[ITEM]);
                }
                roots[SRC] = all[0];
                if (!deque_open(vm, self, &q))
                    return false;
            }
            if (is_array(roots[SRC]))
            {
                /* no script code runs here */
                const ObjArray *list = as_array(roots[SRC]);
                const int32_t n = arr_count(list);
                int64_t need = (int64_t)q.d->count + n;
                if (q.d->maxlen >= 0 && need > q.d->maxlen)
                    need = q.d->maxlen;
                if (!reserve(vm, q, need))
                    return false;
                for (int32_t i = 0; i < n && i < arr_count(list); i++)
                    if (!push(vm, q, list->data[i], left))
                        return false;
                return true;
            }
            for (;;)
            {
                /* a generator makes garbage at each step and may reach no safe point of its own */
                if (gc->bytes_allocated > gc->next_gc && gc->pause_depth == 0)
                    vm->gc_poll();
                if (vm->had_error())
                    return false;
                const int step = vm->iter_step(&roots[SRC], &roots[POS], &roots[ITEM]);
                if (step < 0 || vm->had_error())
                    return false;
                if (step == 0)
                    return true;
                if (step == 2)
                    continue;
                if (!deque_open(vm, self, &q) || !push(vm, q, roots[ITEM], left))
                    return false;
            }
        }

        /* =========================================================
        ** comparing items
        ** ========================================================= */

        /* 1 equal, 0 not, -1 with the error set */
        int same_item(VM *vm, Value a, Value b)
        {
            if (!is_obj(a) && !is_obj(b))
                return values_equal(a, b) ? 1 : 0;
            const bool r = values_deep_equal(a, b);
            vm->key_error_ = false;
            return vm->had_error() ? -1 : r ? 1 : 0;
        }

        /* A deque inside a deque comes back here through the VM, on the C stack. */
        struct Nesting
        {
            static constexpr int kMax = 1000;
            static inline thread_local int depth = 0;
            Nesting() { depth++; }
            ~Nesting() { depth--; }
            bool too_deep(VM *vm, const char *what) const
            {
                if (depth <= kMax && !c_stack_low())
                    return false;
                vm->runtime_error("RecursionError: maximum recursion depth exceeded%s", what);
                return true;
            }
        };

        /* The first index in [start, stop) with an item equal to what: -1 for none, -2 with the error set. With
        ** `count`, all of them are looked at and counted. */
        int32_t search(VM *vm, Value self, Value what, int32_t start, int32_t stop, const char *mutated, int32_t *count)
        {
            Deque q;
            Nesting nesting;
            if (nesting.too_deep(vm, " in comparison") || !deque_open(vm, self, &q))
                return -2;
            NativeRoots roots(vm, 3);
            if (!roots.ok())
                return -2;
            roots[0] = self;
            roots[1] = what;
            const uint32_t state = q.d->state;
            for (int32_t i = start; i < stop && i < q.d->count; i++)
            {
                roots[2] = q.at(i);
                const int same = same_item(vm, roots[2], what);
                if (same < 0 || !deque_open(vm, self, &q))
                    return -2;
                if (same && !count)
                {
                    if (mutated[0] == 'I' && q.d->state != state) /* remove() checks before it uses the index */
                        break;
                    return i;
                }
                if (q.d->state != state)
                    break;
                if (same)
                    ++*count;
            }
            if (q.d->state != state)
            {
                vm->runtime_error("%s: deque mutated during iteration", mutated);
                return -2;
            }
            return -1;
        }

        int raise_not_in_deque(VM *vm, Value what)
        {
            ct::String text;
            zen_append_value(vm, text, what, true);
            if (vm->had_error())
                return -1;
            text += " is not in deque";
            GC *gc = &vm->get_gc();
            gc_pause(gc);
            const Value exc = vm->make_exception(VM::EXC_VALUE, text.c_str());
            if (!is_nil(exc))
                vm->raise_value(exc, false);
            else
                vm->runtime_error("ValueError: item is not in deque");
            gc_resume(gc);
            return -1;
        }

        int32_t clamp_index(int64_t i, int32_t n)
        {
            if (i < 0)
                i += n;
            return i < 0 ? 0 : i > n ? n : (int32_t)i;
        }

        /* =========================================================
        ** the methods; self is args[-1]
        ** ========================================================= */

        bool index_like(VM *vm, Value v)
        {
            Value fn;
            return is_int(v) || is_bool(v) || (is_instance(v) && vm->find_instance_method(v, "__index__", &fn));
        }

        int dq_init(VM *vm, Value *args, int nargs)
        {
            static const NativeSignature sig = {"deque", {"iterable", "maxlen"}, 2, 0, ARGS_C, 0};
            Value v[2];
            bool given[2];
            Deque q;
            if (!native_bind(vm, sig, args, nargs, v, given))
                return -1;
            int64_t maxlen = -1;
            if (!is_nil(v[1]))
            {
                if (!is_int(v[1]) && !is_bool(v[1])) /* no __index__ here, as in CPython */
                {
                    vm->runtime_error("TypeError: an integer is required");
                    return -1;
                }
                native_int(vm, v[1], &maxlen);
                if (maxlen < 0)
                {
                    vm->runtime_error("ValueError: maxlen must be non-negative");
                    return -1;
                }
            }
            if (!deque_open(vm, args[-1], &q))
                return -1;
            q.d->maxlen = maxlen;
            if (q.d->cap)
                drop_items(vm, q);
            if (given[0] && !extend(vm, args[-1], v[0], false))
                return -1;
            return 0;
        }

        ZEN_SMALL_END
        int dq_append_side(VM *vm, const char *name, Value *args, int nargs, bool left)
        {
            Deque q;
            if (!native_count(vm, name, nargs, 1, 1) || !deque_open(vm, args[-1], &q) || !push(vm, q, args[0], left))
                return -1;
            return 0;
        }
        ZEN_SMALL_BEGIN
        int dq_append(VM *vm, Value *args, int nargs) { return dq_append_side(vm, "deque.append", args, nargs, false); }
        int dq_appendleft(VM *vm, Value *args, int nargs) { return dq_append_side(vm, "deque.appendleft", args, nargs, true); }

        ZEN_SMALL_END
        int dq_pop_side(VM *vm, const char *name, Value *args, int nargs, bool left)
        {
            Deque q;
            if (!native_count(vm, name, nargs, 0, 0) || !deque_open(vm, args[-1], &q))
                return -1;
            if (q.d->count == 0)
            {
                vm->runtime_error("IndexError: pop from an empty deque");
                return -1;
            }
            args[0] = take(q, left);
            maybe_shrink(vm, q);
            return 1;
        }
        ZEN_SMALL_BEGIN
        int dq_pop(VM *vm, Value *args, int nargs) { return dq_pop_side(vm, "deque.pop", args, nargs, false); }
        int dq_popleft(VM *vm, Value *args, int nargs) { return dq_pop_side(vm, "deque.popleft", args, nargs, true); }

        int dq_extend(VM *vm, Value *args, int nargs)
        {
            return native_count(vm, "deque.extend", nargs, 1, 1) && extend(vm, args[-1], args[0], false) ? 0 : -1;
        }
        int dq_extendleft(VM *vm, Value *args, int nargs)
        {
            return native_count(vm, "deque.extendleft", nargs, 1, 1) && extend(vm, args[-1], args[0], true) ? 0 : -1;
        }

        int dq_clear(VM *vm, Value *args, int nargs)
        {
            Deque q;
            if (!native_count(vm, "deque.clear", nargs, 0, 0) || !deque_open(vm, args[-1], &q))
                return -1;
            drop_items(vm, q);
            return 0;
        }

        /* n steps to the right (n < 0: to the left), at most half the length; each one moves one item over the gap. */
        void rotate(const Deque &q, int64_t n)
        {
            DequeData *d = q.d;
            const int32_t len = d->count, mask = d->cap - 1;
            if (len <= 1)
                return;
            d->state++;
            n %= len;
            if (n > len / 2)
                n -= len;
            else if (n < -(len / 2))
                n += len;
            Value *data = q.ring->data;
            for (; n > 0; n--)
            {
                const int32_t last = (d->head + len - 1) & mask, first = (d->head - 1) & mask;
                const Value v = data[last];
                data[last] = val_nil();
                data[first] = v;
                d->head = first;
            }
            for (; n < 0; n++)
            {
                const int32_t end = (d->head + len) & mask;
                const Value v = data[d->head];
                data[d->head] = val_nil();
                data[end] = v;
                d->head = (d->head + 1) & mask;
            }
        }

        int dq_rotate(VM *vm, Value *args, int nargs)
        {
            Deque q;
            int64_t n = 1;
            if (!native_count(vm, "deque.rotate", nargs, 0, 1) || (nargs == 1 && !native_int(vm, args[0], &n)) ||
                !deque_open(vm, args[-1], &q))
                return -1;
            rotate(q, n);
            return 0;
        }

        int dq_reverse(VM *vm, Value *args, int nargs)
        {
            Deque q;
            if (!native_count(vm, "deque.reverse", nargs, 0, 0) || !deque_open(vm, args[-1], &q))
                return -1;
            for (int32_t i = 0, j = q.d->count - 1; i < j; i++, j--)
            {
                const Value v = q.at(i);
                q.at(i) = q.at(j);
                q.at(j) = v;
            }
            return 0;
        }

        int dq_insert(VM *vm, Value *args, int nargs)
        {
            Deque q;
            int64_t at;
            if (!native_count(vm, "insert", nargs, 2, 2) || !native_int(vm, args[0], &at) || !deque_open(vm, args[-1], &q))
                return -1;
            const int32_t n = q.d->count;
            if (q.d->maxlen == n)
            {
                vm->runtime_error("IndexError: deque already at its maximum size");
                return -1;
            }
            const int32_t i = clamp_index(at, n);
            const bool left = i < n / 2;
            if (!push(vm, q, args[1], left))
                return -1;
            /* the new item is at an end: the shorter side moves over it */
            if (left)
                for (int32_t k = 0; k < i; k++)
                    q.at(k) = q.at(k + 1);
            else
                for (int32_t k = n; k > i; k--)
                    q.at(k) = q.at(k - 1);
            q.at(i) = args[1];
            return 0;
        }

        void delete_at(VM *vm, Deque &q, int32_t i)
        {
            const int32_t n = q.d->count;
            const bool left = i < n / 2;
            if (left)
                for (int32_t k = i; k > 0; k--)
                    q.at(k) = q.at(k - 1);
            else
                for (int32_t k = i; k < n - 1; k++)
                    q.at(k) = q.at(k + 1);
            take(q, left);
            maybe_shrink(vm, q);
        }

        int dq_remove(VM *vm, Value *args, int nargs)
        {
            if (!native_count(vm, "deque.remove", nargs, 1, 1))
                return -1;
            const int32_t i = search(vm, args[-1], args[0], 0, INT32_MAX, "IndexError", nullptr);
            if (i == -2)
                return -1;
            if (i < 0)
                return raise_not_in_deque(vm, args[0]);
            Deque q;
            if (!deque_open(vm, args[-1], &q))
                return -1;
            delete_at(vm, q, i);
            return 0;
        }

        int dq_count(VM *vm, Value *args, int nargs)
        {
            int32_t count = 0;
            if (!native_count(vm, "deque.count", nargs, 1, 1) ||
                search(vm, args[-1], args[0], 0, INT32_MAX, "RuntimeError", &count) == -2)
                return -1;
            args[0] = val_int(count);
            return 1;
        }

        int dq_index(VM *vm, Value *args, int nargs)
        {
            if (nargs < 1 || nargs > 3)
            {
                vm->runtime_error(nargs < 1 ? "TypeError: index() takes at least 1 argument (%d given)"
                                            : "TypeError: index() takes at most 3 arguments (%d given)",
                                  nargs);
                return -1;
            }
            int64_t range[2] = {0, INT64_MAX};
            for (int i = 1; i < nargs; i++)
            {
                if (!index_like(vm, args[i]))
                {
                    vm->runtime_error("TypeError: slice indices must be integers or have an __index__ method");
                    return -1;
                }
                if (!native_int(vm, args[i], &range[i - 1]))
                    return -1;
            }
            Deque q;
            if (!deque_open(vm, args[-1], &q))
                return -1;
            const int32_t n = q.d->count;
            const int32_t i = search(vm, args[-1], args[0], clamp_index(range[0], n), clamp_index(range[1], n),
                                     "RuntimeError", nullptr);
            if (i == -2)
                return -1;
            if (i < 0)
                return raise_not_in_deque(vm, args[0]);
            args[0] = val_int(i);
            return 1;
        }

        int dq_contains(VM *vm, Value *args, int nargs)
        {
            if (!native_count(vm, "deque.__contains__", nargs, 1, 1))
                return -1;
            const int32_t i = search(vm, args[-1], args[0], 0, INT32_MAX, "RuntimeError", nullptr);
            if (i == -2)
                return -1;
            args[0] = val_bool(i >= 0);
            return 1;
        }

        ZEN_SMALL_END
        int dq_len(VM *vm, Value *args, int)
        {
            Deque q;
            if (!deque_open(vm, args[-1], &q))
                return -1;
            args[0] = val_int(q.d->count);
            return 1;
        }

        /* args[0] as an index of the deque */
        bool index_arg(VM *vm, Value *args, Deque *q, int32_t *out)
        {
            int64_t i = 0;
            if (is_int(args[0]))
                i = args[0].as.integer;
            else if (!index_like(vm, args[0]))
            {
                vm->runtime_error("TypeError: sequence index must be integer, not '%s'", zen_type_name(args[0]));
                return false;
            }
            else if (!native_int(vm, args[0], &i))
                return false;
            if (!deque_open(vm, args[-1], q))
                return false;
            if (i < 0)
                i += q->d->count;
            if (i < 0 || i >= q->d->count)
            {
                vm->runtime_error("IndexError: deque index out of range");
                return false;
            }
            *out = (int32_t)i;
            return true;
        }

        int dq_getitem(VM *vm, Value *args, int nargs)
        {
            Deque q;
            int32_t i;
            if (!native_count(vm, "deque.__getitem__", nargs, 1, 1) || !index_arg(vm, args, &q, &i))
                return -1;
            args[0] = q.at(i);
            return 1;
        }
        int dq_setitem(VM *vm, Value *args, int nargs)
        {
            Deque q;
            int32_t i;
            if (!native_count(vm, "deque.__setitem__", nargs, 2, 2) || !index_arg(vm, args, &q, &i))
                return -1;
            put(vm, q, i, args[1]);
            return 0;
        }
        ZEN_SMALL_BEGIN
        int dq_delitem(VM *vm, Value *args, int nargs)
        {
            Deque q;
            int32_t i;
            if (!native_count(vm, "deque.__delitem__", nargs, 1, 1) || !index_arg(vm, args, &q, &i))
                return -1;
            delete_at(vm, q, i);
            return 0;
        }

        /* A copy in args[0]: a script subclass is called, `type(self)(self[, maxlen])`, as deque_copy does. */
        bool copy_to_result(VM *vm, Value *args)
        {
            Deque q;
            if (!deque_open(vm, args[-1], &q))
                return false;
            ObjClass *base = deque_base(args[-1]);
            ObjClass *klass = q.inst->klass;
            if (klass != base)
            {
                Value call[2] = {args[-1], val_int(q.d->maxlen)};
                const Value made = vm->call_fn(val_obj((Obj *)klass), call, q.d->maxlen >= 0 ? 2 : 1);
                if (vm->had_error())
                    return false;
                args[0] = made;
                return true;
            }
            GC *gc = &vm->get_gc();
            gc_pause(gc);
            Deque out;
            bool ok = make_deque(vm, base, q.d->maxlen, &out);
            const Value v = ok ? val_obj((Obj *)out.inst) : val_nil();
            if (ok && q.d->count)
            {
                ok = reserve(vm, out, q.d->count);
                for (int32_t i = 0; ok && i < q.d->count; i++)
                    out.ring->data[i] = q.at(i);
                out.d->count = ok ? q.d->count : 0;
            }
            gc_resume(gc);
            args[0] = v;
            return ok;
        }

        int dq_copy(VM *vm, Value *args, int nargs)
        {
            return native_count(vm, "deque.copy", nargs, 0, 0) && copy_to_result(vm, args) ? 1 : -1;
        }

        int dq_add(VM *vm, Value *args, int nargs)
        {
            if (!native_count(vm, "deque.__add__", nargs, 1, 1))
                return -1;
            if (!deque_base(args[0]))
            {
                vm->runtime_error("TypeError: can only concatenate deque (not \"%s\") to deque", zen_type_name(args[0]));
                return -1;
            }
            NativeRoots roots(vm, 3);
            if (!roots.ok())
                return -1;
            roots[0] = args[-1];
            roots[1] = args[0];
            if (!copy_to_result(vm, args))
                return -1;
            roots[2] = args[0];
            return extend(vm, roots[2], roots[1], false) ? 1 : -1;
        }

        int dq_iadd(VM *vm, Value *args, int nargs)
        {
            if (!native_count(vm, "deque.__iadd__", nargs, 1, 1) || !extend(vm, args[-1], args[0], false))
                return -1;
            args[0] = args[-1];
            return 1;
        }

        int dq_mul(VM *vm, Value *args, int nargs)
        {
            int64_t n;
            if (!native_count(vm, "deque.__mul__", nargs, 1, 1))
                return -1;
            if (!index_like(vm, args[0]))
            {
                vm->runtime_error("TypeError: can't multiply sequence by non-int of type '%s'", zen_type_name(args[0]));
                return -1;
            }
            if (!native_int(vm, args[0], &n))
                return -1;
            NativeRoots roots(vm, 1);
            Deque q;
            if (!roots.ok() || !copy_to_result(vm, args) || !deque_open(vm, args[0], &q))
                return -1;
            roots[0] = args[0];
            const int32_t len = q.d->count;
            if (len == 0 || n == 1)
                return 1;
            if (n <= 0)
            {
                drop_items(vm, q);
                return 1;
            }
            if (q.d->maxlen >= 0 && n > q.d->maxlen / len + 1) /* only the last ones stay */
                n = q.d->maxlen / len + 1 + (q.d->maxlen % len != 0);
            if (n > kMaxCap / len)
            {
                vm->runtime_error("MemoryError: deque too long");
                return -1;
            }
            const int64_t total = n * len;
            const int64_t kept = q.d->maxlen >= 0 && total > q.d->maxlen ? q.d->maxlen : total;
            /* item k of the result is item (total - kept + k) % len; the copy starts at slot 0 and is read before
            ** it is written over, from the end */
            ObjArray *once = to_list(vm, q);
            GC *gc = &vm->get_gc();
            gc_pause(gc);
            const bool ok = reserve(vm, q, kept);
            if (ok)
            {
                q.d->count = (int32_t)kept;
                for (int64_t k = 0; k < kept; k++)
                    put(vm, q, (int32_t)k, once->data[(total - kept + k) % len]);
            }
            gc_resume(gc);
            return ok ? 1 : -1;
        }

        /* ---- comparison ---- */

        const char *shown_type(Value v) { return deque_base(v) && deque_base(v) == as_instance(v)->klass ? "collections.deque" : zen_type_name(v); }

        /* op: '=' '<' 'l' (<=) '>' 'g' (>=) */
        int compare(VM *vm, Value *args, int nargs, char op)
        {
            if (!native_count(vm, "deque comparison", nargs, 1, 1))
                return -1;
            const Value self = args[-1], other = args[0];
            if (!deque_base(other))
            {
                if (op == '=')
                {
                    args[0] = val_bool(false);
                    return 1;
                }
                vm->runtime_error("TypeError: '%s' not supported between instances of '%s' and '%s'",
                                  op == '<' ? "<" : op == 'l' ? "<=" : op == '>' ? ">" : ">=", shown_type(self), shown_type(other));
                return -1;
            }
            Nesting nesting;
            Deque a, b;
            if (nesting.too_deep(vm, " in comparison") || !deque_open(vm, self, &a) || !deque_open(vm, other, &b))
                return -1;
            if (op == '=' && (a.inst == b.inst || a.d->count != b.d->count))
            {
                args[0] = val_bool(a.inst == b.inst);
                return 1;
            }
            NativeRoots roots(vm, 4);
            if (!roots.ok())
                return -1;
            roots[0] = self;
            roots[1] = other;
            const uint32_t sa = a.d->state, sb = b.d->state;
            for (int32_t i = 0; i < a.d->count && i < b.d->count; i++)
            {
                roots[2] = a.at(i);
                roots[3] = b.at(i);
                const int same = same_item(vm, roots[2], roots[3]);
                if (same < 0)
                    return -1;
                if (!same)
                {
                    int r = 0;
                    if (op == '<' || op == 'l')
                        r = zen_order(vm, roots[2], roots[3], op == 'l');
                    else if (op != '=')
                        r = zen_order(vm, roots[3], roots[2], op == 'g');
                    if (r < 0)
                        return -1;
                    args[0] = val_bool(r > 0);
                    return 1;
                }
                if (!deque_open(vm, self, &a) || !deque_open(vm, other, &b))
                    return -1;
                if (a.d->state != sa || b.d->state != sb)
                {
                    vm->runtime_error("RuntimeError: deque mutated during iteration");
                    return -1;
                }
            }
            const int32_t na = a.d->count, nb = b.d->count;
            args[0] = val_bool(op == '=' ? na == nb : op == '<' ? na < nb : op == 'l' ? na <= nb : op == '>' ? na > nb : na >= nb);
            return 1;
        }
        int dq_eq(VM *vm, Value *args, int nargs) { return compare(vm, args, nargs, '='); }
        int dq_lt(VM *vm, Value *args, int nargs) { return compare(vm, args, nargs, '<'); }
        int dq_le(VM *vm, Value *args, int nargs) { return compare(vm, args, nargs, 'l'); }
        int dq_gt(VM *vm, Value *args, int nargs) { return compare(vm, args, nargs, '>'); }
        int dq_ge(VM *vm, Value *args, int nargs) { return compare(vm, args, nargs, 'g'); }

        int dq_repr(VM *vm, Value *args, int)
        {
            Deque q;
            Nesting nesting;
            PrintGuard guard;
            if (!deque_open(vm, args[-1], &q))
                return -1;
            ct::String out;
            if (!guard.enter(args[-1].as.obj) && !PrintGuard::too_deep())
                out += "[...]";
            else
            {
                if (PrintGuard::too_deep() || nesting.too_deep(vm, " while getting the repr of an object"))
                {
                    if (!vm->had_error())
                        vm->runtime_error("RecursionError: maximum recursion depth exceeded while getting the repr of an object");
                    return -1;
                }
                NativeRoots roots(vm, 2);
                if (!roots.ok())
                    return -1;
                roots[0] = args[-1];
                roots[1] = val_obj((Obj *)to_list(vm, q)); /* a __repr__ may change the deque */
                const int64_t maxlen = q.d->maxlen;
                out += q.inst->klass->name->chars;
                out += '(';
                zen_append_value(vm, out, roots[1], true);
                if (vm->had_error())
                    return -1;
                if (maxlen >= 0)
                {
                    char buf[24];
                    out += ", maxlen=";
                    out.append(buf, (size_t)int_to_cstr(maxlen, buf));
                }
                out += ')';
            }
            args[0] = val_obj((Obj *)create_string(&vm->get_gc(), out.data(), (int)out.size()));
            return 1;
        }

        int dq_maxlen(VM *vm, Value *args, int)
        {
            Deque q;
            if (!deque_open(vm, args[-1], &q))
                return -1;
            args[0] = q.d->maxlen < 0 ? val_nil() : val_int(q.d->maxlen);
            return 1;
        }

        /* =========================================================
        ** the iterator
        ** ========================================================= */

        /* The class's mark; its instances have no native data, so it never runs. */
        void iterator_dtor(VM *, void *) {}

        ObjInstance *new_iterator(VM *vm, const Deque &q)
        {
            ObjArray *state = module_state(vm);
            if (!state || !is_class(state->data[ST_ITERATOR]))
                return nullptr;
            ObjInstance *it = new_instance(&vm->get_gc(), as_class(state->data[ST_ITERATOR]));
            it->fields[IT_DEQUE] = val_obj((Obj *)q.inst);
            it->fields[IT_POS] = val_int(0);
            it->fields[IT_STATE] = val_int(q.d->state);
            return it;
        }

        ZEN_SMALL_END
        int dq_iter(VM *vm, Value *args, int)
        {
            Deque q;
            if (!deque_open(vm, args[-1], &q))
                return -1;
            ObjInstance *it = new_iterator(vm, q);
            if (!it)
                return -1;
            args[0] = val_obj((Obj *)it);
            return 1;
        }

        int it_iter(VM *, Value *args, int)
        {
            args[0] = args[-1];
            return 1;
        }

        int it_next(VM *vm, Value *args, int)
        {
            ObjInstance *it = is_instance(args[-1]) ? as_instance(args[-1]) : nullptr;
            Deque q;
            if (!it || it->klass->native_dtor != iterator_dtor || it->num_fields < IT_COUNT || !is_int(it->fields[IT_POS]) ||
                !is_int(it->fields[IT_STATE]))
            {
                vm->runtime_error("TypeError: not a deque iterator");
                return -1;
            }
            if (!deque_open(vm, it->fields[IT_DEQUE], &q))
                return -1;
            const int64_t at = it->fields[IT_POS].as.integer;
            if ((uint32_t)it->fields[IT_STATE].as.integer != q.d->state)
            {
                it->fields[IT_POS] = val_int(-1);
                vm->runtime_error("RuntimeError: deque mutated during iteration");
                return -1;
            }
            if (at < 0 || at >= q.d->count)
            {
                it->fields[IT_POS] = val_int(-1);
                vm->runtime_error("StopIteration: ");
                return -1;
            }
            it->fields[IT_POS] = val_int(at + 1);
            args[0] = q.at((int32_t)at);
            return 1;
        }

        ZEN_SMALL_BEGIN
        /* (type, ([],) or ([], maxlen), the subclass's own fields or None, iter(self)): what copy.deepcopy uses. */
        int dq_reduce(VM *vm, Value *args, int nargs)
        {
            Deque q;
            if (!native_count(vm, "deque.__reduce__", nargs, 0, 0) || !deque_open(vm, args[-1], &q))
                return -1;
            GC *gc = &vm->get_gc();
            gc_pause(gc);
            const ObjClass *k = q.inst->klass;
            Value fields = val_nil();
            for (int32_t i = 1; i < q.inst->num_fields; i++) /* the class may have got more fields since */
            {
                const Value v = instance_field(q.inst, i);
                if (is_missing_field(v) || (i < k->num_field_defaults && is_obj(v) && is_obj(k->field_defaults[i]) &&
                                            v.as.obj == k->field_defaults[i].as.obj))
                    continue; /* not there, or the class's own */
                if (is_nil(fields))
                    fields = val_obj((Obj *)new_map(gc));
                map_set(gc, as_map(fields), val_obj((Obj *)k->field_names[i]), v);
            }
            ObjArray *made_with = new_array(gc);
            if (q.d->maxlen >= 0)
            {
                array_push(gc, made_with, val_obj((Obj *)new_array(gc)));
                array_push(gc, made_with, val_int(q.d->maxlen));
            }
            ObjInstance *it = new_iterator(vm, q);
            if (it)
            {
                ObjArray *out = new_array_inline(gc, 4);
                array_push(gc, out, val_obj((Obj *)k));
                array_push(gc, out, val_obj((Obj *)made_with));
                array_push(gc, out, fields);
                array_push(gc, out, val_obj((Obj *)it));
                args[0] = val_obj((Obj *)out);
            }
            gc_resume(gc);
            return it ? 1 : -1;
        }

        /* =========================================================
        ** registration
        ** ========================================================= */

        void define_state(VM *vm)
        {
            GC *gc = &vm->get_gc();
            gc_pause(gc);
            ObjArray *state = new_array_inline(gc, ST_COUNT);
            for (int i = 0; i < ST_COUNT; i++)
                array_push(gc, state, val_nil());
            vm->def_global(kStateName, val_obj((Obj *)state));
            {
                VM::ClassBuilder b = vm->def_class("deque");
                b.field(kRingField)
                    .dtor(deque_dtor)
                    .method("__init__", dq_init, -1, ZEN_NATIVE_GC_SAFE)
                    .method("append", dq_append, 2)
                    .method("appendleft", dq_appendleft, 2)
                    .method("pop", dq_pop, 1)
                    .method("popleft", dq_popleft, 1)
                    .method("extend", dq_extend, 2, ZEN_NATIVE_GC_SAFE)
                    .method("extendleft", dq_extendleft, 2, ZEN_NATIVE_GC_SAFE)
                    .method("clear", dq_clear, 1)
                    .method("rotate", dq_rotate, -1)
                    .method("reverse", dq_reverse, 1)
                    .method("insert", dq_insert, 3)
                    .method("remove", dq_remove, 2)
                    .method("count", dq_count, 2)
                    .method("index", dq_index, -1)
                    .method("copy", dq_copy, 1)
                    .method("__copy__", dq_copy, 1)
                    .method("__reduce__", dq_reduce, 1)
                    .method("__contains__", dq_contains, 2)
                    .method("__len__", dq_len, 1)
                    .method("__getitem__", dq_getitem, 2)
                    .method("__setitem__", dq_setitem, 3)
                    .method("__delitem__", dq_delitem, 2)
                    .method("__add__", dq_add, 2)
                    .method("__iadd__", dq_iadd, 2)
                    .method("__mul__", dq_mul, 2)
                    .method("__rmul__", dq_mul, 2)
                    .method("__eq__", dq_eq, 2)
                    .method("__lt__", dq_lt, 2)
                    .method("__le__", dq_le, 2)
                    .method("__gt__", dq_gt, 2)
                    .method("__ge__", dq_ge, 2)
                    .method("__iter__", dq_iter, 1)
                    .method("__repr__", dq_repr, 1)
                    .property("maxlen", dq_maxlen);
                array_set(gc, state, ST_DEQUE, val_obj((Obj *)b.end(false)));
            }
            {
                VM::ClassBuilder b = vm->def_class("_deque_iterator");
                b.field(" deque")
                    .field(" pos")
                    .field(" state")
                    .dtor(iterator_dtor)
                    .constructable(false)
                    .method("__iter__", it_iter, 1)
                    .method("__next__", it_next, 1);
                array_set(gc, state, ST_ITERATOR, val_obj((Obj *)b.end(false)));
            }
            gc_resume(gc);
        }

        void deque_init(VM *vm)
        {
            if (vm->find_global(kStateName) < 0)
                define_state(vm);
            if (ObjArray *state = module_state(vm))
                vm->module_define("deque", state->data[ST_DEQUE]);
        }
        ZEN_SMALL_END
    } /* namespace */

    extern const NativeLib zen_lib_deque = {
        "_collections",
        nullptr,
        0,
        nullptr,
        0,
        deque_init,
    };

} /* namespace zen */
