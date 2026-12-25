#ifdef ZEN_OPCODE_PROFILE
#include "debug.h"
#include <x86intrin.h>
#include <cstdlib>
#include <cstdio>
#endif
#include <cctype>
#include <ct/vector.hpp>
#include <ct/sort.hpp>
#include "vm.h"
#include "compiler.h"
#include "debug.h"
#include "name_tables.h"
#include "iter_steps.h"
#include "zenconf.h"
#include "text_internal.h"
#include "c_number.h"
#include "platform_file.h"
#include <cassert>
#include <cmath>
#include <ctime>
#include <cstdint>
#include <utility> /* std::swap; MSVC does not get it from the others */

namespace zen
{

    /* Several values into one target are a list, and one list into several
    ** targets is unpacked: `p = get_position()` and `a, b = f()` where f
    ** returns [1, 2] both behave as Python's tuples do. */
    static Value pack_results(GC *gc, const Value *src, int count)
    {
        gc_pause(gc);
        ObjArray *arr = new_tuple(gc, count);
        for (int j = 0; j < count; j++)
            array_push(gc, arr, src[j]);
        gc_resume(gc);
        return val_obj((Obj *)arr);
    }

    /* Numbers only or strings only, without a key: nothing can run script or fail, so the list is
    ** sorted where it is. */
    static bool sort_plain_list(ObjArray *arr, bool reverse)
    {
        bool ints = true, numbers = true, strings = true;
        for (const Value *v = arr->data; v < arr->end; v++)
        {
            ints &= v->type == VAL_INT;
            numbers &= is_numeric_like(*v);
            strings &= is_string(*v);
            if (!numbers && !strings)
                return false;
        }
        if (ints)
            ct::stable_sort(arr->data, arr->end, [reverse](const Value &x, const Value &y) {
                return reverse ? y.as.integer < x.as.integer : x.as.integer < y.as.integer;
            });
        else if (numbers)
            ct::stable_sort(arr->data, arr->end, [reverse](const Value &x, const Value &y) {
                const Value &a = reverse ? y : x, &b = reverse ? x : y;
                return a.type == VAL_INT && b.type == VAL_INT ? a.as.integer < b.as.integer : numbers_less(a, b, false);
            });
        else
            ct::stable_sort(arr->data, arr->end, [reverse](const Value &x, const Value &y) {
                return reverse ? values_compare(y, x) < 0 : values_compare(x, y) < 0;
            });
        return true;
    }

    /* As in CPython the list is empty while the sort runs, equal elements keep
    ** their order also with reverse, and a list the script filled is an error. */
    bool VM::sort_list(ObjArray *arr, Value keyfn, bool reverse)
    {
        if (is_nil(keyfn) && sort_plain_list(arr, reverse))
            return true;
        const int32_t count = arr_count(arr);
        const bool keyed = !is_nil(keyfn);
        enum { PREV, LIST, KEYFN, FIRST };
        gc_pause(&gc_);
        ObjArray *hold = new_array(&gc_);
        array_push(&gc_, hold, sort_hold_ ? val_obj((Obj *)sort_hold_) : val_nil());
        array_push(&gc_, hold, val_obj((Obj *)arr));
        array_push(&gc_, hold, keyfn);
        array_push_n(&gc_, hold, arr->data, count);
        if (keyed)
            array_push_n(&gc_, hold, arr->data, count); /* the keys, until computed */
        ObjArray *outer = sort_hold_;
        sort_hold_ = hold;
        arr->end = arr->data;
        gc_resume(&gc_);

        had_error_ = false;
        for (int32_t k = 0; keyed && k < count && !had_error_; k++)
        {
            Value arg = hold->data[FIRST + k];
            Value key = call_fn(keyfn, &arg, 1);
            hold->data[FIRST + count + k] = key;
        }
        /* The pairs sit together for the sort; `hold` keeps their objects alive. */
        struct Keyed { Value key; Value val; };
        ct::Vector<Keyed> pairs;
        pairs.resize((size_t)count);
        for (int32_t k = 0; k < count; k++)
        {
            pairs[k].val = hold->data[FIRST + k];
            pairs[k].key = hold->data[FIRST + (keyed ? count : 0) + k];
        }
        const bool failed = had_error_;
        if (!failed)
        {
            VM *vm = this;
            ct::stable_sort(pairs.begin(), pairs.end(), [vm, reverse](const Keyed &x, const Keyed &y) {
                if (vm->had_error())
                    return false;
                return zen_order(vm, reverse ? y.key : x.key, reverse ? x.key : y.key, false) > 0;
            });
        }

        const bool raised = had_error_;
        const bool modified = arr_count(arr) != 0;
        arr->end = arr->data;
        for (int32_t k = 0; k < count; k++)
            array_push(&gc_, arr, raised ? hold->data[FIRST + k] : pairs[k].val);
        sort_hold_ = outer;
        if (raised)
            return false;
        if (modified)
        {
            runtime_error("ValueError: list modified during sort");
            return false;
        }
        return true;
    }

    /* A native gave nret values where the call wants nresults > 1. One value is
    ** a sequence to unpack; none is None; several that do not fit are an error,
    ** as in CPython. False with the error set. */
    static ZEN_NOINLINE bool native_results_slow(VM *vm, Value *dst, Value *src, int nret, int nresults)
    {
        if (nret == 1)
            return zen_unpack_values(vm, src[0], dst, nresults, -1);
        if (nret <= 0)
        {
            vm->runtime_error("TypeError: cannot unpack non-iterable NoneType object");
            return false;
        }
        if (nret > nresults)
            vm->runtime_error("ValueError: too many values to unpack (expected %d)", nresults);
        else
            vm->runtime_error("ValueError: not enough values to unpack (expected %d, got %d)", nresults, nret);
        return false;
    }

    static ZEN_NOINLINE void copy_native_results(GC *gc, Value *dst, Value *src, int nret, int nresults)
    {
        if (__builtin_expect(nresults == 1 && nret == 1, 1))
        {
            dst[0] = src[0];
            return;
        }
        if (__builtin_expect(nresults == 1 && nret > 1, 0))
        {
            dst[0] = pack_results(gc, src, nret);
            return;
        }
        int wanted = nresults <= 0 ? 0 : nresults;
        int copy_count = nret > 0 ? (nret < wanted ? nret : wanted) : 0;
        for (int j = 0; j < copy_count; j++)
            dst[j] = src[j];
        for (int j = copy_count; j < wanted; j++)
            dst[j] = val_nil();
    }

    /* Call a native function. The default convention pauses the GC for the
       whole call — natives do multi-step allocations (new_array + push,
       new_map + set, ...) holding intermediates only in C locals, which the
       collector cannot see. A ZEN_NATIVE_GC_SAFE native instead promises to
       vm->root() everything it must keep before the next allocation, so the
       GC stays live while it runs. Roots land above stack_top on the marked
       fiber stack; restoring the top afterwards frees them all at once. */
    static inline int call_native(VM *vm, ObjNative *nat, Value *args, int nargs)
    {
        /* Every caller of this helper (OP_CALL, OP_INVOKE, OP_INVOKE_VT, the
        ** .inl method tables, class __init__, ...) reaches it having already
        ** decided this is a plain positional call — none of them know how
        ** to split off type arguments. A generic native (registered via
        ** ClassBuilder::generic_method) must only ever be reached through
        ** OP_INVOKE_GENERIC, which calls generic_fn directly and never goes
        ** through here. */
        if (nat->generic_arity > 0)
        {
            vm->runtime_error("'%s' is a generic native function/method — call it with <...> type arguments",
                               nat->name ? nat->name->chars : "?");
            return -1;
        }
        const int cap = nat->flags >> 8;
        if (__builtin_expect(cap != 0 && nargs >= cap, 0))
        {
            vm->runtime_error("TypeError: %s() takes at most %d argument%s (%d given)", nat->name ? nat->name->chars : "?",
                              cap - 1, cap == 2 ? "" : "s", nargs);
            return -1;
        }
        ObjFiber *fiber = vm->current_fiber();
        Value *saved_top = fiber->stack_top;
        const bool paused = !(nat->flags & ZEN_NATIVE_GC_SAFE);
        if (paused)
            gc_pause(&vm->get_gc());
        int ret = nat->fn(vm, args, nargs);
        if (paused)
            gc_resume(&vm->get_gc());
        fiber->stack_top = saved_top;
        return ret;
    }

    /* A native called with keyword arguments (the cold path of call_native): the table in
    ** native_keywords.cpp moves them to their positions, or the native reads vm->kwargs() itself;
    ** a native that does neither does not get to ignore them. -1 with the error set. */
    static ZEN_NOINLINE int call_native_kw(VM *vm, ObjNative *nat, Value *args, int nargs, ObjMap *kw,
                                           const Value *stack_end)
    {
        int count = nargs;
        const char *qname = nat->name ? nat->name->chars : "?";
        int status = vm->bind_native_keywords(qname, args, &count, kw, stack_end);
        if (status == 0)
            return -1;
        vm->kwargs_ = status == 2 ? kw : nullptr;
        vm->kwargs_taken_ = false;
        int nret = call_native(vm, nat, args, count);
        vm->kwargs_ = nullptr;
        if (status == 2 && nret >= 0 && !vm->had_error() && !vm->kwargs_taken_)
        {
            const char *shown = strrchr(qname, '.');
            ObjString *first = nullptr;
            for (int32_t mi = 0; mi < kw->capacity && !first; mi++)
                if (kw->nodes[mi].hash != 0xFFFFFFFFu && is_string(kw->nodes[mi].key))
                    first = as_string(kw->nodes[mi].key);
            vm->runtime_error("TypeError: %s() got an unexpected keyword argument '%s'", shown ? shown + 1 : qname,
                              first ? first->chars : "?");
            return -1;
        }
        return nret;
    }

    ZEN_COLD_CALL void VM::gc_poll()
    {
        if (gc_.pause_depth == 0)
            gc_collect(this);
    }

    /* Native property access (ClassBuilder::property), reached from OP_GETFIELD /
    ** OP_SETFIELD only after the instance field lookup failed. Out of line so
    ** the dispatch loop's frame and register allocation stay as they were. The
    ** natives follow the method convention (self at args[-1]), laid out in a
    ** small scratch area instead of the register file: sc[0] = self,
    ** sc[1..] = the argument / result slot. */
    static ZEN_NOINLINE bool property_get(VM *vm, const NativeProperty *prop, Value self, Value *out)
    {
        if (prop->getter->type != OBJ_NATIVE) /* @property of a script class */
        {
            *out = vm->call_method(self, val_obj(prop->getter), nullptr, 0);
            return !vm->had_error();
        }
        Value sc[2] = {self, val_nil()};
        int nret = call_native(vm, (ObjNative *)prop->getter, &sc[1], 0);
        if (nret < 0 || vm->had_error()) /* raised and returned a count: failed all the same (bug 173) */
        {
            if (!vm->had_error())
                vm->runtime_error("native property '%s' getter failed", prop->name->chars);
            return false;
        }
        *out = nret > 0 ? sc[1] : val_nil();
        return true;
    }

    static ZEN_NOINLINE bool property_set(VM *vm, const NativeProperty *prop, Value self, Value val)
    {
        if (prop->setter->type != OBJ_NATIVE)
        {
            vm->call_method(self, val_obj(prop->setter), &val, 1);
            return !vm->had_error();
        }
        Value sc[2] = {self, val};
        int nret = call_native(vm, (ObjNative *)prop->setter, &sc[1], 1);
        if (nret < 0 || vm->had_error()) /* raised and returned a count: failed all the same (bug 173) */
        {
            if (!vm->had_error())
                vm->runtime_error("native property '%s' setter failed", prop->name->chars);
            return false;
        }
        return true;
    }

    /* Method by name in a class or an ancestor (`methods` holds only a
       class's own definitions; `name` is interned, so the map probe is a
       pointer compare). Used to turn `obj.method` read as a value into a
       bound method. */
    static inline bool find_method_in_chain(ObjClass *k, ObjString *name, Value *out)
    {
        for (; k != nullptr; k = k->parent)
        {
            bool found;
            Value m = map_get(k->methods, val_obj((Obj *)name), &found);
            if (found)
            {
                *out = m;
                return true;
            }
        }
        return false;
    }

    bool VM::find_instance_method(Value instance, const char *name, Value *out)
    {
        if (!is_instance(instance))
            return false;
        const int len = (int)strlen(name);
        ObjString *key = intern_string(&gc_, name, len, hash_string(name, len));
        return find_method_in_chain(as_instance(instance)->klass, key, out);
    }

    bool VM::instance_iterable(Value v)
    {
        Value m;
        return find_instance_method(v, "__iter__", &m) || find_instance_method(v, "__getitem__", &m);
    }

    /* fn(args), or self.fn(args) with `method`, for one step of an iteration: *ended when it raised `stop` or
    ** StopIteration, which is swallowed. */
    Value VM::call_iteration(Value self, Value fn, bool method, Value *args, int nargs, ExcKind stop, bool *ended)
    {
        ObjFiber *fiber = current_fiber_;
        /* The callee's frames and registers are dropped when its exception is the
        ** end of the iteration. */
        Value *const base = fiber->stack_top;
        const int frames = fiber->frame_count;
        ++exception_probe_;
        const Value r = method ? call_method(self, fn, args, nargs) : call_fn(fn, args, nargs);
        --exception_probe_;
        *ended = false;
        if (had_error_)
        {
            const Value exc = pending_exception_;
            if (take_exception(stop, VM::EXC_STOP_ITERATION))
            {
                iteration_end_ = exc;
                close_upvalues(fiber, base);
                fiber->frame_count = frames;
                fiber->stack_top = base;
                fiber->state = FIBER_RUNNING;
                *ended = true;
            }
            return val_nil();
        }
        return r;
    }

    int VM::iter_instance_next(Value *src, Value *idx, Value *out)
    {
        if (is_iterator(*src))
            return iterator_step(as_instance(*src), out);
        return iter_script_next(src, idx, out);
    }

    /* the same, over an instance of a class with __iter__, __next__ or __getitem__ */
    ZEN_NOINLINE int VM::iter_script_next(Value *src, Value *idx, Value *out)
    {
        Value fn;
        auto call = [&](Value m, Value *args, int n, VM::ExcKind stop, bool *ended) -> Value {
            return call_iteration(*src, m, true, args, n, stop, ended);
        };
        bool ended;
        const int64_t at = idx->as.integer;
        if (at == 0 && find_instance_method(*src, "__iter__", &fn))
        {
            Value it = call(fn, nullptr, 0, VM::EXC_STOP_ITERATION, &ended);
            if (had_error_ || ended)
                return had_error_ ? -1 : 0;
            if (is_instance(it))
            {
                Value nx;
                if (!find_instance_method(it, "__next__", &nx))
                {
                    runtime_error("TypeError: iter() returned non-iterator of type '%s'", zen_type_name(it));
                    return -1;
                }
                *idx = val_int(-1); /* from here on: __next__ */
            }
            else
                *idx = val_int(0);
            *src = it;
            return 2;
        }
        if (at < 0)
        {
            if (!find_instance_method(*src, "__next__", &fn))
            {
                runtime_error("TypeError: '%s' object is not an iterator", zen_type_name(*src));
                return -1;
            }
            Value r = call(fn, nullptr, 0, VM::EXC_STOP_ITERATION, &ended);
            if (had_error_)
                return -1;
            if (ended)
                return 0;
            *out = r;
            return 1;
        }
        if (find_instance_method(*src, "__getitem__", &fn))
        {
            Value arg = *idx;
            Value r = call(fn, &arg, 1, VM::EXC_INDEX, &ended);
            if (had_error_)
                return -1;
            if (ended)
                return 0;
            *idx = val_int(idx->as.integer + 1); /* not at + 1: __getitem__ may have stepped this iteration itself */
            *out = r;
            return 1;
        }
        runtime_error("TypeError: '%s' object is not iterable", zen_type_name(*src));
        return -1;
    }

    static constexpr int kZipStrict = 0x40; /* zip_step: strict=True, beside the ZIP_ bits of OP_ZIPNEXT */

    int VM::iter_step(Value *src, Value *idx, Value *out)
    {
        const Value it = *src;
        if (is_array(it))
        {
            ObjArray *a = as_array(it);
            const int64_t i = idx->as.integer;
            if (i >= arr_count(a))
                return 0;
            *out = a->data[i];
            *idx = val_int(i + 1);
            return 1;
        }
        if (is_string(it))
        {
            int64_t pos = idx->as.integer;
            if (!iter_step_string(&gc_, it, pos, *out))
                return 0;
            *idx = val_int(pos);
            return 1;
        }
        if (is_map(it))
        {
            int64_t pos = idx->as.integer;
            uint32_t skipped = iter_table_skipped(*idx);
            const int step = iter_step_table(as_map(it), pos, *out, skipped);
            if (step < 0)
                runtime_error(iter_table_error(as_map(it), pos));
            if (step <= 0)
                return step;
            *idx = iter_table_position(pos, skipped);
            return 1;
        }
        if (is_set(it))
        {
            int64_t pos = idx->as.integer;
            uint32_t skipped = iter_table_skipped(*idx);
            const int step = iter_step_table(as_set(it), pos, *out, skipped);
            if (step < 0)
                runtime_error(iter_table_error(as_set(it), pos));
            if (step <= 0)
                return step;
            *idx = iter_table_position(pos, skipped);
            return 1;
        }
        if (is_range(it))
        {
            int64_t pos = idx->as.integer;
            if (!iter_step_range(as_range(it), pos, *out))
                return 0;
            *idx = val_int(pos);
            return 1;
        }
        if (is_fiber(it))
        {
            if (as_fiber(it)->state == FIBER_RUNNING)
            {
                runtime_error("ValueError: generator already executing");
                return -1;
            }
            if (generator_next(as_fiber(it), out))
                return 1;
            return had_error_ ? -1 : 0;
        }
        if (is_instance(it))
            return iter_instance_next(src, idx, out);
        return iter_other(src, idx);
    }

    /* The state is in the fields, so that a script function called here finds it whole: it may collect, step this same
    ** iterator, or fail and be followed by another next(). The slots stay allocated until the iterator goes. */
    int VM::iterator_step(ObjInstance *it, Value *out)
    {
        const int kind = -1 - it->klass->cpp_type_id;
        Value *const f = it->fields;
        if (kind == ITER_REVERSED && is_array(f[0]))
        {
            const int64_t at = f[1].as.integer;
            if (at >= 0 && at < arr_count(as_array(f[0])))
            {
                *out = as_array(f[0])->data[at];
                f[1] = val_int(at - 1);
                return 1;
            }
            f[0] = val_nil();
            return 0;
        }
        return iterator_walk(it, kind, out, nullptr);
    }

    bool VM::iterator_drain(ObjInstance *it, ItemList &all)
    {
        const int kind = -1 - it->klass->cpp_type_id;
        Value item;
        int r = 1;
        if (kind != ITER_PLAIN && kind != ITER_REVERSED)
            r = all.full() ? 1 : iterator_walk(it, kind, &item, &all);
        else
            while (!all.full() && (r = iterator_step(it, &item)) > 0)
                all.items.push_back(item);
        return r >= 0;
    }

    /* Does the method call whose second word is at ip fill the hidden register of a `for`? LOADI x + 1, 0; JMP to a FOR_NEXT
    ** over x, where x is the call's base, or the one below it after a MOVE. The words done here, 0: it does not. */
    ZEN_NOINLINE int VM::loop_over_dict(const Instruction *ip, Value *reg, Value dict, int base, uint32_t what)
    {
        const int moved = base > 0 && ip[1] == ZEN_ENCODE(OP_MOVE, base - 1, base, 0) ? 1 : 0;
        const int x = base - moved;
        ip += moved;
        if (ZEN_OP(ip[1]) != OP_LOADI || (int)ZEN_A(ip[1]) != x + 1 || ZEN_SBX(ip[1]) != 0 || ZEN_OP(ip[2]) != OP_JMP ||
            ZEN_SBX(ip[2]) < 0)
            return 0;
        const Instruction step = ip[3 + ZEN_SBX(ip[2])];
        ObjMap *const map = as_map(dict);
        if (ZEN_OP(step) != OP_FOR_NEXT || (int)ZEN_B(step) != x || (uint32_t)map->count >= LOOP_VALUES)
            return 0;
        reg[-moved] = dict;
        reg[1 - moved] = iter_table_position((int64_t)((uint64_t)iter_table_start(map) | (uint64_t)what << 32), 0);
        return 1 + moved;
    }

    /* OP_FOR_NEXT over a dict or a set when the next node is not simply the item: the first step, a deleted node, the end,
    ** a changed size, and the loops over d.values() and d.items(). As iter_step. */
    ZEN_NOINLINE int VM::loop_table_step(const Value &table, Value &position, Value &out)
    {
        if (is_set(table))
            return iter_step(const_cast<Value *>(&table), &position, &out);
        ObjMap *const map = as_map(table);
        const uint32_t high = (uint32_t)((uint64_t)position.as.integer >> 32);
        const uint32_t what = (uint32_t)map->count < LOOP_VALUES ? high & LOOP_WHAT : 0; /* a size that needs those bits: only keys */
        int64_t pos = position.as.integer & ~(int64_t)((uint64_t)what << 32);
        uint32_t skipped = iter_table_skipped(position);
        const int step = iter_step_table(map, pos, out, skipped);
        if (step < 0)
        {
            if (what && (uint32_t)((uint64_t)pos >> 32) == (uint32_t)map->count)
                return 0; /* d.keys(), d.values(), d.items(): new keys took the place of old ones, and all it had are out */
            runtime_error(iter_table_error(map, pos));
        }
        if (step <= 0)
            return step;
        position = iter_table_position((int64_t)((uint64_t)pos | (uint64_t)what << 32), skipped);
        const MapNode &n = map->nodes[(uint32_t)pos - 1];
        if (what == LOOP_VALUES)
            out = n.value;
        else if (what == LOOP_ITEMS)
        {
            gc_pause(&gc_);
            ObjArray *const pair = new_tuple(&gc_, 2);
            array_push(&gc_, pair, n.key);
            array_push(&gc_, pair, n.value);
            out = val_obj((Obj *)pair);
            gc_resume(&gc_);
        }
        return 1;
    }

    /* A step while another step of the same iterator waits for one of its sources: that one's items are in the slots. */
    ZEN_NOINLINE int VM::iterator_walk_inside(ObjInstance *it, int kind, Value *out, ItemList *all)
    {
        const int n = (int)it->fields[1].as.integer;
        Value *const item = as_array(it->fields[0])->data + 2 * n;
        ObjArray *const kept = new_tuple(&gc_, n);
        array_push_n(&gc_, kept, item, n);
        const int alive = ref(val_obj((Obj *)kept));
        it->obj.flags &= (uint8_t)~OBJ_FLAG_STEPPING;
        const int r = iterator_walk(it, kind, out, all);
        it->obj.flags |= OBJ_FLAG_STEPPING;
        for (int k = 0; k < n; k++)
            item[k] = kept->data[k];
        unref(alive);
        return r;
    }

    /* One item in *out; or, with `all`, every one that is left, each through *out. */
    ZEN_NOINLINE int VM::iterator_walk(ObjInstance *it, int kind, Value *out, ItemList *all)
    {
        const Value *const f = it->fields; /* not after a call: an attribute given to the iterator moves them */
        if (kind == ITER_PLAIN)
        {
            Value s = f[0], pos = f[1];
            if (is_nil(pos)) /* finished */
                return 0;
            int64_t at = pos.as.integer;
            int r;
            ++iterator_depth_;
            while ((r = iter_step(&s, &pos, out)) == 2)
            {
                it->fields[0] = s;
                it->fields[1] = pos;
                at = pos.as.integer;
            }
            --iterator_depth_;
            /* a step inside this one may have moved the position, or found the end */
            if (r == 0)
            {
                it->fields[1] = val_nil();
                if (iterator_depth_ == 0)
                    it->fields[0] = val_nil();
            }
            else if (r > 0 && !is_nil(it->fields[1]))
            {
                pos.as.integer += it->fields[1].as.integer - at;
                it->fields[1] = pos;
            }
            return r;
        }
        if (kind == ITER_REVERSED)
        {
            const int64_t at = f[1].as.integer;
            const Value s = f[0];
            Value fn;
            if (is_instance(s) && at >= 0 && find_instance_method(s, "__getitem__", &fn))
            {
                bool ended;
                Value arg = val_int(at);
                *out = call_iteration(s, fn, true, &arg, 1, EXC_INDEX, &ended);
                if (!ended && !had_error_)
                {
                    it->fields[1] = val_int(it->fields[1].as.integer - 1); /* not at - 1: a step inside it counts */
                    return 1;
                }
            }
            it->fields[0] = val_nil();
            it->fields[1] = val_int(-1);
            return had_error_ ? -1 : 0;
        }

        const int n = (int)f[1].as.integer; /* 0: finished */
        if (n == 0)
            return 0;
        if (iterator_depth_ >= kStackAskDepth && c_stack_low())
        {
            runtime_error("RecursionError: maximum recursion depth exceeded (iterators inside iterators)");
            return -1;
        }
        const bool shares = n > 1 && kind != ITER_ENUMERATE; /* a step inside this one could take its items away */
        if (shares)
        {
            if (it->obj.flags & OBJ_FLAG_STEPPING)
                return iterator_walk_inside(it, kind, out, all);
            it->obj.flags |= OBJ_FLAG_STEPPING;
        }
        ++iterator_depth_;
        Value *const slots = as_array(f[0])->data, *const item = slots + 2 * n;
        const Value fn = f[2];
        const bool pairs = kind >= ITER_ZIP;
        const int cfg = !pairs ? ZIP_SPREAD : kind == ITER_ENUMERATE ? ZIP_COUNTS : !is_nil(fn) ? kZipStrict : 0;
        int r;
        for (;;)
        {
            if (n == 1 && !pairs && is_array(slots[0]))
            {
                /* map and filter over one list */
                const ObjArray *const list = as_array(slots[0]);
                const int64_t at = slots[1].as.integer;
                r = at < arr_count(list);
                if (r)
                {
                    slots[1] = val_int(at + 1);
                    item[0] = list->data[at];
                }
            }
            else
                r = zip_step(slots, n, cfg, pairs ? out : item);
            if (r <= 0)
                break;
            if (pairs)
            {
                if (!all)
                    break;
                all->items.push_back(*out);
                if (all->full())
                    break;
                continue;
            }
            const Value taken = item[0];
            Value v = taken;
            if (kind == ITER_MAP || !is_nil(fn))
            {
                bool ended;
                /* filter: the item is alive on the stack, for the function may step this iterator and change the slot */
                ObjFiber *const fiber = current_fiber_;
                Value *const top = fiber->stack_top;
                const bool hold = kind == ITER_FILTER && fiber->frame_count > 0 && top < fiber->stack_end;
                if (hold)
                {
                    *top = taken;
                    fiber->stack_top = top + 1;
                }
                v = call_iteration(val_nil(), fn, false, kind == ITER_MAP ? item : &v, n, EXC_STOP_ITERATION, &ended);
                if (hold)
                    fiber->stack_top = top;
                if (had_error_ || ended)
                {
                    --iterator_depth_;
                    if (shares)
                        it->obj.flags &= (uint8_t)~OBJ_FLAG_STEPPING;
                    return ended ? 0 : -1; /* the next step goes on with the next item */
                }
            }
            bool keep = true;
            if (kind == ITER_FILTER)
            {
                keep = is_instance(v) && instance_has_truth_method(v) ? instance_truth(v) : is_truthy_full(v);
                if (had_error_)
                {
                    r = -1;
                    break;
                }
                v = taken;
            }
            if (keep)
            {
                *out = v;
                if (!all)
                    break;
                all->items.push_back(v);
                if (all->full())
                    break;
            }
            if (it->fields[1].as.integer == 0)
            {
                r = 0; /* the function took what was left */
                break;
            }
        }
        --iterator_depth_;
        if (shares)
            it->obj.flags &= (uint8_t)~OBJ_FLAG_STEPPING;
        if (r == 0)
        {
            it->fields[1] = val_int(0);
            for (int k = 0; k < 3 * n && iterator_depth_ == 0; k++) /* else a step around this one may be using them */
                slots[k] = val_nil(); /* what they hold can go */
        }
        return r;
    }

    int VM::zip_next(Value *slots, int cfg, Value *dst)
    {
        return zip_step(slots, cfg & ZIP_COUNT_MASK, cfg, dst);
    }

    int VM::zip_step(Value *slots, int n, int cfg, Value *dst)
    {
        const int first = (cfg & ZIP_COUNTS) ? 1 : 0;
        Value *pos = slots + n, *item = slots + 2 * n;
        if (is_nil(pos[n - 1]))
        {
            /* the first step: iter() of each argument, as zip() and enumerate() call it */
            if (first)
            {
                if (!is_int(slots[0]) && !is_bool(slots[0]))
                {
                    runtime_error("TypeError: '%s' object cannot be interpreted as an integer", zen_type_name(slots[0]));
                    return -1;
                }
                slots[0] = val_int(to_integer(slots[0]));
            }
            for (int k = first; k < n; k++)
            {
                const Value s = slots[k];
                if (!(is_array(s) || is_string(s) || is_map(s) || is_set(s) || is_range(s)) && !iter_of(s, &slots[k]))
                    return -1;
                pos[k] = val_int(0);
            }
        }
        for (int k = first; k < n; k++)
        {
            int r;
            while ((r = iter_step(&slots[k], &pos[k], &item[k])) == 2)
                ;
            if (r <= 0)
                return r == 0 && (cfg & kZipStrict) ? zip_strict_end(slots, n, k) : r;
        }
        if (first)
        {
            item[0] = slots[0];
            slots[0] = val_int((int64_t)((uint64_t)slots[0].as.integer + 1));
        }
        if (cfg & ZIP_SPREAD)
        {
            for (int k = 0; k < n; k++)
                dst[k] = item[k];
        }
        else
        {
            ObjArray *pair = new_tuple(&gc_, n);
            dst[0] = val_obj((Obj *)pair);
            for (int k = 0; k < n; k++)
                array_push(&gc_, pair, item[k]);
        }
        return 1;
    }

    /* strict: argument `ended` ended first; the ones before it gave one more, the ones after it must have ended too */
    int VM::zip_strict_end(Value *slots, int n, int ended)
    {
        bool longer = false;
        if (ended == 0)
            for (ended = 1; ended < n && !longer; ended += !longer)
            {
                int r;
                while ((r = iter_step(&slots[ended], &slots[n + ended], &slots[2 * n + ended])) == 2)
                    ;
                if (r < 0)
                    return -1;
                longer = r > 0;
            }
        if (ended == n)
            return 0;
        runtime_error("ValueError: zip() argument %d is %s than argument%s%d", ended + 1, longer ? "longer" : "shorter",
                      ended == 1 ? " " : "s 1-", ended);
        return -1;
    }

    bool VM::make_iterator(IteratorKind kind, Value fn, const Value *sources, int n, int64_t at, Value *out)
    {
        const bool walks = kind != ITER_PLAIN && kind != ITER_REVERSED;
        const int first = kind == ITER_ENUMERATE ? 1 : 0;
        const int slots = first + n;
        Value state = sources[0];
        if (walks)
        {
            ObjArray *all = new_array_inline(&gc_, 3 * slots);
            all->end = all->cap_end;
            state = val_obj((Obj *)all);
            Value *const s = all->data;
            for (int k = 0; k < 3 * slots; k++)
                s[k] = val_int(k == 0 ? at : 0);
            for (int k = first; k < slots; k++)
            {
                s[k] = sources[k - first];
                if (is_string(s[k]))
                    s[k].as.obj->flags |= OBJ_FLAG_SHARED;
                else if (!(is_array(s[k]) || is_map(s[k]) || is_set(s[k]) || is_range(s[k])) && !iter_of(s[k], &s[k]))
                    return false;
            }
            at = slots;
        }
        ObjInstance *it = new_instance(&gc_, iterator_class(kind));
        it->fields[0] = state;
        it->fields[1] = iter_table_position(at, 0); /* also the plain position of what is no table */
        if (walks)
            it->fields[2] = fn;
        *out = val_obj((Obj *)it);
        return true;
    }

    bool VM::iter_of(Value x, Value *out)
    {
        if (is_fiber(x) || is_iterator(x))
        {
            *out = x;
            return true;
        }
        if (is_instance(x))
        {
            Value fn;
            if (find_instance_method(x, "__iter__", &fn))
            {
                /* what the `for` statement does with __iter__: the same call, the same checks */
                Value src = x, idx = val_int(0), unused;
                const int r = iter_instance_next(&src, &idx, &unused);
                if (r < 0)
                    return false;
                if (r == 0)
                {
                    runtime_error("TypeError: iter() returned non-iterator of type '%s'", zen_type_name(x));
                    return false;
                }
                if (is_fiber(src) || is_instance(src))
                {
                    *out = src;
                    return true;
                }
                x = src;
            }
            else if (!find_instance_method(x, "__getitem__", &fn))
            {
                runtime_error("TypeError: '%s' object is not iterable", zen_type_name(x));
                return false;
            }
        }
        else if (!(is_array(x) || is_string(x) || is_map(x) || is_set(x) || is_range(x)) && !enum_list(x, &x))
        {
            runtime_error("TypeError: '%s' object is not iterable", zen_type_name(x));
            return false;
        }
        if (!iterator_classes_[ITER_PLAIN])
        {
            runtime_error("iter() is not available: the base library was not loaded");
            return false;
        }
        if (is_string(x))
            x.as.obj->flags |= OBJ_FLAG_SHARED;
        gc_pause(&gc_);
        const int64_t at = is_map(x) ? iter_table_start(as_map(x)) : is_set(x) ? iter_table_start(as_set(x)) : 0;
        const bool ok = make_iterator(ITER_PLAIN, val_nil(), &x, 1, at, out);
        gc_resume(&gc_);
        return ok;
    }

    /* False with the error set: a class of the script that derives from type(iter(x)) has no such state. */
    static bool needs_iterator(VM *vm, Value self)
    {
        if (VM::is_iterator(self))
            return true;
        vm->runtime_error("TypeError: '%s' object is not an iterator", zen_type_name(self));
        return false;
    }

    static int iterator_self(VM *, Value *args, int)
    {
        args[0] = args[-1];
        return 1;
    }

    static int iterator_next(VM *vm, Value *args, int)
    {
        Value item;
        if (!needs_iterator(vm, args[-1]))
            return -1;
        const int r = vm->iterator_step(as_instance(args[-1]), &item);
        if (r < 0)
            return -1;
        if (r == 0)
        {
            vm->runtime_error("StopIteration: ");
            return -1;
        }
        args[0] = item;
        return 1;
    }

    void VM::define_iterator()
    {
        /* Neither a global (end(false)) nor a selector (the methods go into `methods`
        ** by hand; VM::intern_selector gives them a vtable entry when the name is
        ** first interned): the slot numbers a .zbc file holds do not move. */
        iterator_class(ITER_PLAIN);
    }

    ObjClass *VM::iterator_class(IteratorKind kind)
    {
        ObjClass *&k = iterator_classes_[kind];
        if (k)
            return k;
        static const char *const names[ITER_KINDS] = {"iterator", "map", "filter", "zip", "enumerate", "reversed"};
        k = kind == ITER_PLAIN || kind == ITER_REVERSED
                ? def_class(names[kind]).field("__iterable").field("__position").constructable(false).end(false)
                : def_class(names[kind]).field("__iterable").field("__position").field("__function").constructable(false).end(false);
        k->cpp_type_id = -1 - (int32_t)kind;
        gc_pause(&gc_);
        const struct
        {
            const char *name;
            NativeFn fn;
        } methods[] = {{"__iter__", iterator_self}, {"__next__", iterator_next}};
        for (const auto &m : methods)
        {
            ObjString *s = intern_string(&gc_, m.name, (int)strlen(m.name), hash_string(m.name, (int)strlen(m.name)));
            ObjNative *nat = new_native(&gc_, m.fn, 0, s);
            map_set(&gc_, k->methods, val_obj((Obj *)s), val_obj((Obj *)nat));
        }
        gc_resume(&gc_);
        return k;
    }

    /* Clear unused registers in a new call frame so GC never sees stale Values.
       Call AFTER setting stack_top = base + num_regs. */
    static inline void clear_new_regs(Value *base, int first_used, int num_regs)
    {
        /* Frames are small (a handful of registers): a few direct stores
        ** beat a memset call. Large frames still take memset. */
        Value *p = base + first_used;
        Value *end = base + num_regs;
        if (end - p > 16)
        {
            memset(p, 0, (size_t)(end - p) * sizeof(Value));
            return;
        }
        for (; p < end; p++)
            *p = val_nil_bare();
    }

    /* The values of a spread may lie above the registers of the frame, where the collector does not look and where a
    ** native that calls a script would put its frame: the top goes over them, over the places its keywords may be moved
    ** to and over their map, whose own register the values may have taken. It comes down by itself, when a script call of
    ** this frame returns or at its next spread; until then the collector marks a few values more. */
    static ZEN_NOINLINE bool cover_spread(ObjFiber *fiber, const CallFrame *frame, Value *end, ObjMap *keywords)
    {
        if (keywords)
        {
            Value *const map = end + 32;
            if (map >= fiber->stack_end)
                return false;
            while (end < map)
                *end++ = val_nil();
            *end++ = val_obj((Obj *)keywords);
        }
        Value *const own = frame->base + frame->func->num_regs;
        fiber->stack_top = end > own ? end : own;
        return true;
    }

    static inline const char *val_type_str(Value v)
    {
        switch (v.type)
        {
        case VAL_NIL:
            return "nil";
        case VAL_BOOL:
            return "bool";
        case VAL_INT:
            return "int";
        case VAL_FLOAT:
            return "float";
        case VAL_OBJ:
            switch (v.as.obj->type)
            {
            case OBJ_STRING:
                return "string";
            case OBJ_FUNC:
                return "function";
            case OBJ_NATIVE:
                return "native function";
            case OBJ_CLOSURE:
                return "function";
            case OBJ_ARRAY:
                return "array";
            case OBJ_MAP:
                return "map";
            case OBJ_CLASS:
                return "class";
            case OBJ_INSTANCE:
                return "instance";
            case OBJ_STRUCT_DEF:
                return "struct_def";
            case OBJ_STRUCT:
                return "struct";
            case OBJ_BUFFER:
                return "buffer";
            case OBJ_NATIVE_STRUCT_DEF:
                return "native_struct_def";
            case OBJ_NATIVE_STRUCT:
                return "native_struct";
            default:
                return "object";
            }
        case VAL_VEC2:
            return "Vec2";
        case VAL_VEC3:
            return "Vec3";
        default:
            return "unknown";
        }
    }

    /* Narrow a script integer used as a slice bound/step to int32 without
    ** wrapping: values beyond +-2^30 are clamped (they are past either end of
    ** any real container anyway, and the clamp keeps `k += step` in range). */
    static inline int32_t clamp_slice_i32(int64_t v)
    {
        const int64_t lim = (int64_t)1 << 30;
        return (int32_t)(v > lim ? lim : (v < -lim ? -lim : v));
    }

    /* Python-style value printing (for print() statement) */
    /* Python-style type name for error messages. */
    /* The same names as type() and the other messages (a generator said 'object'). Error paths only. */
    static const char *zen_type_name_of(Value v)
    {
        return zen_type_name(v);
    }

    /* `obj.name(...)` with no method `name`: is there a FIELD of that name?
    ** 0 = no such field, 1 = it holds something callable (closure, native,
    ** bound method; *out), -1 = it holds a non-callable value (*out). Kept
    ** out of line: it is the rare path of OP_INVOKE and must not change how
    ** the dispatch loop is compiled. */
    static ZEN_NOINLINE int instance_field_callee(VM *vm, ObjInstance *inst, ObjString *name, Value *out)
    {
        ObjClass *klass = inst->klass;
        for (int32_t fi = 0; fi < inst->num_fields && fi < klass->num_fields; fi++)
        {
            if (klass->field_names[fi] != name || is_missing_field(inst->fields[fi]))
                continue;
            *out = inst->fields[fi];
            return vm->is_callable(*out) ? 1 : -1;
        }
        return 0;
    }


    /* Vec2/Vec3 arithmetic, shared by every opcode that can see a vector
    ** operand. Returns 0 and fills *out, 1 for an unsupported operand pair
    ** (the caller raises the error), 2 for division by zero.
    **   vec +- vec (same kind)    vec * vec (component-wise, same kind)
    **   vec * scalar, scalar * vec    vec / scalar
    ** Only reached from the slow branch of the arithmetic opcodes. */
    enum VecOp { VOP_ADD, VOP_SUB, VOP_MUL, VOP_DIV };
    static int vec_arith(VecOp op, Value a, Value b, Value *out)
    {
        const bool av = is_vec(a), bv = is_vec(b);
        if (av && bv)
        {
            if (a.type != b.type || op == VOP_DIV)
                return 1;
            float x, y, z;
            switch (op)
            {
            case VOP_ADD: x = a.vx + b.vx; y = a.as.v.y + b.as.v.y; z = a.as.v.z + b.as.v.z; break;
            case VOP_SUB: x = a.vx - b.vx; y = a.as.v.y - b.as.v.y; z = a.as.v.z - b.as.v.z; break;
            default:      x = a.vx * b.vx; y = a.as.v.y * b.as.v.y; z = a.as.v.z * b.as.v.z; break;
            }
            *out = a.type == VAL_VEC3 ? val_vec3(x, y, z) : val_vec2(x, y);
            return 0;
        }
        if (op == VOP_ADD || op == VOP_SUB)
            return 1;
        if (av && (b.type == VAL_INT || b.type == VAL_FLOAT || b.type == VAL_BOOL))
        {
            double d = to_number(b);
            if (op == VOP_DIV && d == 0.0)
                return 2;
            float s = (float)d;
            float x, y, z;
            if (op == VOP_MUL) { x = a.vx * s; y = a.as.v.y * s; z = a.as.v.z * s; }
            else               { x = a.vx / s; y = a.as.v.y / s; z = a.as.v.z / s; }
            *out = a.type == VAL_VEC3 ? val_vec3(x, y, z) : val_vec2(x, y);
            return 0;
        }
        if (bv && op == VOP_MUL && (a.type == VAL_INT || a.type == VAL_FLOAT || a.type == VAL_BOOL))
        {
            float s = (float)to_number(a);
            float x = s * b.vx, y = s * b.as.v.y, z = s * b.as.v.z;
            *out = b.type == VAL_VEC3 ? val_vec3(x, y, z) : val_vec2(x, y);
            return 0;
        }
        return 1;
    }


    /* Set algebra for the | & ^ - operators: 0 union, 1 intersection,
    ** 2 difference, 3 symmetric difference. */
    static ObjSet *set_binop(GC *gc, ObjSet *a, ObjSet *b, int kind)
    {
        ObjSet *out = new_set(gc);
        if (kind == 1 && b->count < a->count)
            std::swap(a, b);
        for (int32_t i = 0; i < a->capacity; i++)
        {
            if (a->nodes[i].hash == 0xFFFFFFFFu) continue;
            bool in_b = set_contains(b, a->nodes[i].key);
            if (kind == 0 || (kind == 1 && in_b) || (kind == 2 && !in_b) || (kind == 3 && !in_b))
                set_add(gc, out, a->nodes[i].key);
        }
        if (kind == 0 || kind == 3)
            for (int32_t i = 0; i < b->capacity; i++)
            {
                if (b->nodes[i].hash == 0xFFFFFFFFu) continue;
                if (kind == 0 || !set_contains(a, b->nodes[i].key))
                    set_add(gc, out, b->nodes[i].key);
            }
        return out;
    }

    /* `s |= t` and friends: `a` takes the items of `b`, a set just built, in its own node array. A `for` walking
    ** `a` is bounded by the capacity it began with, so the array may grow but never shrink. */
    static ZEN_NOINLINE void set_take(GC *gc, ObjSet *a, const ObjSet *b)
    {
        set_clear(gc, a);
        for (int32_t i = 0; i < b->capacity; i++)
            if (b->nodes[i].hash != 0xFFFFFFFFu)
                set_add(gc, a, b->nodes[i].key);
    }

    /* s |= t, s -= t and s ^= t cost what t has, not what s has: `seen |= {x}` in a loop was quadratic. False: not this pair. */
    static ZEN_NOINLINE bool set_update_in_place(GC *gc, ObjSet *a, const ObjSet *b, int kind)
    {
        if (a == b || kind == 1 || (kind == 2 && b->count > a->count))
            return false;
        for (int32_t i = 0; i < b->capacity; i++)
            if (b->nodes[i].hash != 0xFFFFFFFFu)
            {
                if (kind == 0 || (!set_remove(a, b->nodes[i].key) && kind == 3))
                    set_add(gc, a, b->nodes[i].key);
            }
        return true;
    }

    /* The operands | & ^ take: an int or a bool, as << and >> do. */
    static inline bool is_bit_operand(Value v)
    {
        return v.type == VAL_INT || v.type == VAL_BOOL;
    }

    /* A class or the function of a builtin type: what `int | None` and `list[int]` are made of. */
    static bool is_type_value(Value v)
    {
        if (is_class(v))
            return true;
        return is_native(v) && as_native(v)->name && is_builtin_type_name(as_native(v)->name->chars);
    }

    /* What may stand between the brackets of a type: a type, None, `...`, or a list of these. Anything else (a number, a
    ** string) is a real index, and the error stays. */
    static bool is_type_argument(Value v, int depth = 0)
    {
        if (is_nil(v) || is_type_value(v))
            return true;
        if (is_instance(v))
            return !strcmp(as_instance(v)->klass->name->chars, "ellipsis");
        if (!is_array(v) || depth > 8)
            return false;
        for (int32_t i = 0; i < arr_count(as_array(v)); i++)
            if (!is_type_argument(as_array(v)->data[i], depth + 1))
                return false;
        return true;
    }

    /* The end of the error for a module Python has and zenpy does not. */
    static const char *missing_module_hint(const char *name)
    {
        static const char *const hints[][2] = {
            {"asyncio", "; a generator is the coroutine of zenpy"},
            {"threading", "; a script runs in one thread"},
            {"unittest", "; use assert"}};
        for (const auto &h : hints)
            if (!strcmp(name, h[0]))
                return h[1];
        return "";
    }

    /* d.keys() & e.keys(), seen - d.keys(): a view of a dict (or two) with a set; the result is a set. */
    static ZEN_NOINLINE bool view_operator(GC *gc, Value a, Value b, int kind, Value *out)
    {
        if (!(is_dict_view(a) || is_dict_view(b)) || !(is_dict_view(a) || is_set(a)) || !(is_dict_view(b) || is_set(b)))
            return false;
        gc_pause(gc);
        ObjSet *sets[2];
        for (int k = 0; k < 2; k++)
        {
            const Value v = k ? b : a;
            sets[k] = is_set(v) ? as_set(v) : new_set(gc);
            for (int i = 0; is_array(v) && i < arr_count(as_array(v)); i++)
                set_add(gc, sets[k], as_array(v)->data[i]);
        }
        *out = val_obj((Obj *)set_binop(gc, sets[0], sets[1], kind));
        gc_resume(gc);
        return true;
    }

    /* | & ^ when the operands are not two ints. kind as in set_binop: 0 |, 1 &, 3 ^. in_place: `|=` and friends.
    ** False: the operator does not take these types. */
    static bool bitwise_slow(GC *gc, Value b, Value c, int kind, Value *out, bool in_place)
    {
        if (is_set(b) && is_set(c))
        {
            gc_pause(gc);
            if (in_place && set_update_in_place(gc, as_set(b), as_set(c), kind))
            {
                *out = b;
                gc_resume(gc);
                return true;
            }
            ObjSet *result = set_binop(gc, as_set(b), as_set(c), kind);
            if (in_place)
            {
                set_take(gc, as_set(b), result);
                *out = b;
            }
            else
                *out = val_obj((Obj *)result);
            gc_resume(gc);
            return true;
        }
        if (view_operator(gc, b, c, kind, out))
            return true;
        if (kind == 0 && is_map(b) && is_map(c) && !as_map(b)->is_module && !as_map(c)->is_module)
        {
            gc_pause(gc);
            ObjMap *m = in_place ? as_map(b) : new_map(gc);
            for (ObjMap *from : {as_map(b), as_map(c)})
                for (int32_t i = 0; from != m && i < from->capacity; i++)
                    if (from->nodes[i].hash != 0xFFFFFFFFu)
                        map_set(gc, m, from->nodes[i].key, from->nodes[i].value);
            gc_resume(gc);
            *out = val_obj((Obj *)m);
            return true;
        }
        if (kind == 0 && !is_bit_operand(b) && is_type_argument(b) && is_type_argument(c) &&
            (is_type_value(b) || is_type_value(c) || is_array(b)))
        {
            /* int | None: the list of the types, which isinstance() takes as it takes a tuple of them */
            gc_pause(gc);
            ObjArray *types = new_array(gc);
            for (Value v : {b, c})
            {
                if (is_array(v))
                    array_append(gc, types, as_array(v));
                else
                    array_push(gc, types, v);
            }
            gc_resume(gc);
            *out = val_obj((Obj *)types);
            return arr_count(types) > 0;
        }
        if (!is_bit_operand(b) || !is_bit_operand(c))
            return false;
        if (b.type == VAL_BOOL && c.type == VAL_BOOL) /* True & False is a bool, not 0 */
        {
            const bool p = b.as.boolean, q = c.as.boolean;
            *out = val_bool(kind == 0 ? p || q : kind == 1 ? p && q : p != q);
            return true;
        }
        const int64_t x = to_integer(b), y = to_integer(c);
        *out = val_int(kind == 0 ? x | y : kind == 1 ? x & y : x ^ y);
        return true;
    }

    static ZEN_NOINLINE void print_object(VM *vm, Value v)
    {
        ct::String text;
        zen_append_value(vm, text, v, false);
        if (!vm->had_error())
            zen_write(text.c_str(), text.size());
    }

    static void print_value_py(VM *vm, Value v)
    {
        if (is_nil(v))
        {
            zen_writes("None");
        }
        else if (is_bool(v))
        {
            zen_writes(v.as.boolean ? "True" : "False");
        }
        else if (is_int(v))
        {
            char buf[21];
            int len = int_to_cstr(v.as.integer, buf);
            zen_write(buf, (size_t)len);
        }
        else if (is_float(v))
        {
            char buf[40];
            int len = format_float_py(v.as.number, buf, sizeof buf);
            zen_write(buf, (size_t)len);
        }
        else if (is_vec(v))
        {
            char buf[160];
            int len = format_vec_py(v, buf, sizeof buf);
            zen_write(buf, (size_t)len);
        }
        else if (is_string(v))
        {
            ObjString *s = as_string(v);
            zen_write(s->chars, (size_t)s->length);
        }
        else
        {
            print_object(vm, v);
        }
    }

    static void dump_value_rec(Value v, int depth)
    {
        static const int MAX_DEPTH = 8;
        auto do_indent = [](int d)
        {
            for (int i = 0; i < d * 2; i++)
                putchar(' ');
        };

        if (is_nil(v))
        {
            printf("nil");
        }
        else if (is_bool(v))
        {
            printf(v.as.boolean ? "true" : "false");
        }
        else if (is_int(v))
        {
            printf("%lld", (long long)v.as.integer);
        }
        else if (is_float(v))
        {
            printf("%g", v.as.number);
        }
        else if (is_vec(v))
        {
            char vbuf[160];
            format_vec_py(v, vbuf, sizeof vbuf);
            printf("%s", vbuf);
        }
        else if (is_string(v))
        {
            printf("\"%s\"", as_cstring(v));
        }
        else if (is_array(v))
        {
            ObjArray *a = as_array(v);
            int32_t n = arr_count(a);
            if (n == 0)
            {
                printf("[]");
                return;
            }
            if (depth >= MAX_DEPTH)
            {
                printf("<array[%d]>", n);
                return;
            }
            printf("[\n");
            for (int32_t i = 0; i < n; i++)
            {
                do_indent(depth + 1);
                dump_value_rec(a->data[i], depth + 1);
                printf(",\n");
            }
            do_indent(depth);
            printf("]");
        }
        else if (is_map(v))
        {
            ObjMap *m = as_map(v);
            if (m->count == 0)
            {
                printf("{}");
                return;
            }
            if (depth >= MAX_DEPTH)
            {
                printf("<map[%d]>", m->count);
                return;
            }
            printf("{\n");
            for (int32_t i = 0; i < m->capacity; i++)
            {
                if (m->nodes[i].hash == 0xFFFFFFFFu)
                    continue;
                do_indent(depth + 1);
                dump_value_rec(m->nodes[i].key, depth + 1);
                printf(": ");
                dump_value_rec(m->nodes[i].value, depth + 1);
                printf(",\n");
            }
            do_indent(depth);
            printf("}");
        }
        else if (is_set(v))
        {
            ObjSet *s = as_set(v);
            if (s->count == 0)
            {
                printf("#{}");
                return;
            }
            if (depth >= MAX_DEPTH)
            {
                printf("<set[%d]>", s->count);
                return;
            }
            printf("#{\n");
            for (int32_t i = 0; i < s->capacity; i++)
            {
                if (s->nodes[i].hash == 0xFFFFFFFFu)
                    continue;
                do_indent(depth + 1);
                dump_value_rec(s->nodes[i].key, depth + 1);
                printf(",\n");
            }
            do_indent(depth);
            printf("}");
        }
        else if (is_obj(v))
        {
            Obj *obj = v.as.obj;
            switch (obj->type)
            {
            case OBJ_FUNC:
            case OBJ_CLOSURE:
                printf("<function>");
                break;
            case OBJ_BOUND_METHOD:
                printf("<bound method>");
                break;
            case OBJ_NATIVE:
                printf("<native %s>", ((ObjNative *)obj)->name->chars);
                break;
            case OBJ_INSTANCE:
                printf("<instance %s>", ((ObjInstance *)obj)->klass->name->chars);
                break;
            case OBJ_STRUCT:
                printf("<struct %s>", ((ObjStruct *)obj)->def->name->chars);
                break;
            case OBJ_NATIVE_STRUCT:
                printf("<native_struct %s>", ((ObjNativeStruct *)obj)->def->name->chars);
                break;
            case OBJ_CLASS:
                printf("<class %s>", ((ObjClass *)obj)->name->chars);
                break;
            case OBJ_RANGE:
            {
                const ObjRange *r = (const ObjRange *)obj;
                if (r->step == 1) printf("range(%lld, %lld)", (long long)r->start, (long long)r->stop);
                else printf("range(%lld, %lld, %lld)", (long long)r->start, (long long)r->stop, (long long)r->step);
                break;
            }
            default:
                printf("<object>");
                break;
            }
        }
        else
        {
            printf("?");
        }
    }

    static const char *value_debug_type(Value v)
    {
        switch (v.type)
        {
        case VAL_NIL:
            return "None";
        case VAL_BOOL:
            return "bool";
        case VAL_INT:
            return "int";
        case VAL_FLOAT:
            return "float";
        case VAL_PTR:
            return "ptr";
        case VAL_VEC2:
            return "Vec2";
        case VAL_VEC3:
            return "Vec3";
        case VAL_OBJ:
            if (!v.as.obj)
                return "obj(null)";
            switch (v.as.obj->type)
            {
            case OBJ_STRING:
                return "string";
            case OBJ_FUNC:
                return "function";
            case OBJ_NATIVE:
                return "native";
            case OBJ_UPVALUE:
                return "upvalue";
            case OBJ_CLOSURE:
                return "closure";
            case OBJ_FIBER:
                return "fiber";

            case OBJ_ARRAY:
                return "array";
            case OBJ_MAP:
                return "map";
            case OBJ_SET:
                return "set";
            case OBJ_BUFFER:
                return "buffer";
            case OBJ_CLASS:
                return "class";
            case OBJ_INSTANCE:
                return "instance";
            case OBJ_STRUCT_DEF:
                return "struct_def";
            case OBJ_STRUCT:
                return "struct";
            case OBJ_NATIVE_STRUCT_DEF:
                return "native_struct_def";
            case OBJ_NATIVE_STRUCT:
                return "native_struct";
            case OBJ_RANGE:
                return "range";
            case OBJ_BOUND_METHOD:
                return "function";
            }
            return "obj(unknown)";
        }
        return "unknown";
    }

    bool VM::instance_truth(Value v)
    {
        const ObjClass *k = as_instance(v)->klass;
        const int slot = !is_nil(k->operator_slots[SLOT_BOOL]) ? SLOT_BOOL : SLOT_LEN;
        Value r = invoke_operator(v, slot, nullptr, 0);
        if (had_error_)
            return false;
        if (slot == SLOT_BOOL)
        {
            if (!is_bool(r))
            {
                runtime_error("TypeError: __bool__ should return bool, returned %s", zen_type_name_of(r));
                return false;
            }
            return r.as.boolean;
        }
        if (!is_int(r))
        {
            runtime_error("TypeError: '%s' object cannot be interpreted as an integer", zen_type_name_of(r));
            return false;
        }
        if (r.as.integer < 0)
        {
            runtime_error("ValueError: __len__() should return >= 0");
            return false;
        }
        return r.as.integer != 0;
    }

    static bool instance_has_method_slot(Value receiver, int slot)
    {
        if (!is_instance(receiver) || slot < 0)
            return false;

        ObjClass *klass = as_instance(receiver)->klass;
        return slot < VM::SLOT_OPERATOR_COUNT && !is_nil(klass->operator_slots[slot]);
    }

    static bool try_binary_operator(VM *vm, Value lhs, Value rhs,
                                    int slot, int reflected_slot,
                                    Value *out)
    {
        if (instance_has_method_slot(lhs, slot))
        {
            Value args[1] = {rhs};
            *out = vm->invoke_operator(lhs, slot, args, 1);
            if (__builtin_expect(!vm->is_not_implemented(*out), 1))
                return true;
            if (vm->had_error())
                return true;
        }

        if (reflected_slot >= 0 && instance_has_method_slot(rhs, reflected_slot))
        {
            Value args[1] = {lhs};
            *out = vm->invoke_operator(rhs, reflected_slot, args, 1);
            return vm->had_error() || !vm->is_not_implemented(*out);
        }

        return false;
    }

    /* The dunders of an arithmetic opcode: the in-place one (null for the plain operator), the plain one and the
    ** reflected one, for the operators and the names that have no slot. */
    struct OperatorNames { const char *in_place, *plain, *reflected; };

    static OperatorNames operator_names(int op)
    {
        switch (op)
        {
        case OP_ADD_AUG: case OP_ADDI_AUG: return {"__iadd__", nullptr, nullptr};
        case OP_SUB_AUG: case OP_SUBI_AUG: return {"__isub__", nullptr, nullptr};
        case OP_MUL_AUG: return {"__imul__", nullptr, nullptr};
        case OP_DIV_AUG: return {"__itruediv__", nullptr, "__rtruediv__"};
        case OP_DIV: return {nullptr, nullptr, "__rtruediv__"};
        case OP_IDIV_AUG: return {"__ifloordiv__", nullptr, "__rfloordiv__"};
        case OP_IDIV: return {nullptr, nullptr, "__rfloordiv__"};
        case OP_MOD_AUG: return {"__imod__", nullptr, nullptr};
        case OP_POW_AUG: return {"__ipow__", nullptr, "__rpow__"};
        case OP_POW: return {nullptr, nullptr, "__rpow__"};
        case OP_BAND_AUG: return {"__iand__", "__and__", "__rand__"};
        case OP_BAND: return {nullptr, "__and__", "__rand__"};
        case OP_BOR_AUG: return {"__ior__", "__or__", "__ror__"};
        case OP_BOR: return {nullptr, "__or__", "__ror__"};
        case OP_BXOR_AUG: return {"__ixor__", "__xor__", "__rxor__"};
        case OP_BXOR: return {nullptr, "__xor__", "__rxor__"};
        case OP_SHL_AUG: return {"__ilshift__", "__lshift__", "__rlshift__"};
        case OP_SHL: return {nullptr, "__lshift__", "__rlshift__"};
        case OP_SHR_AUG: return {"__irshift__", "__rshift__", "__rrshift__"};
        case OP_SHR: return {nullptr, "__rshift__", "__rrshift__"};
        default: return {nullptr, nullptr, nullptr};
        }
    }

    /* An arithmetic opcode with an instance operand: the in-place method for `a += b`, then the operator method, then
    ** the reflected one. slot and reflected_slot are -1 for an operator that has no slot. False: the instance takes no
    ** part in it. Only the branch that already failed for numbers, strings and lists comes here. */
    static ZEN_NOINLINE bool instance_operator(VM *vm, int op, Value lhs, Value rhs, int slot, int reflected_slot,
                                               Value *out)
    {
        const OperatorNames names = operator_names(op);
        Value fn;
        if (names.in_place && vm->find_instance_method(lhs, names.in_place, &fn))
        {
            *out = vm->call_method(lhs, fn, &rhs, 1);
            if (vm->had_error() || !vm->is_not_implemented(*out))
                return true;
        }
        if (try_binary_operator(vm, lhs, rhs, slot, reflected_slot, out))
            return true;
        if (names.plain && vm->find_instance_method(lhs, names.plain, &fn))
        {
            *out = vm->call_method(lhs, fn, &rhs, 1);
            if (vm->had_error() || !vm->is_not_implemented(*out))
                return true;
        }
        if (names.reflected && vm->find_instance_method(rhs, names.reflected, &fn))
        {
            *out = vm->call_method(rhs, fn, &lhs, 1);
            return vm->had_error() || !vm->is_not_implemented(*out);
        }
        return false;
    }

    /* | & ^ << >> and ~ (with b = a) past the two ints. False: the error is set. */
    static ZEN_NOINLINE bool bit_operator(VM *vm, int op, Value a, Value b, Value *out)
    {
        if (op == OP_BNOT)
        {
            Value fn;
            if (!vm->find_instance_method(a, "__invert__", &fn))
            {
                vm->runtime_error("TypeError: bad operand type for unary ~: '%s'", zen_type_name(a));
                return false;
            }
            *out = vm->call_method(a, fn, nullptr, 0);
            return !vm->had_error();
        }
        const char *sign = nullptr;
        int kind = -1;
        bool in_place = false;
        switch (op)
        {
        case OP_BAND_AUG: in_place = true; sign = "&"; kind = 1; break;
        case OP_BAND: sign = "&"; kind = 1; break;
        case OP_BOR_AUG: in_place = true; sign = "|"; kind = 0; break;
        case OP_BOR: sign = "|"; kind = 0; break;
        case OP_BXOR_AUG: in_place = true; sign = "^"; kind = 3; break;
        case OP_BXOR: sign = "^"; kind = 3; break;
        case OP_SHL: case OP_SHL_AUG: in_place = op == OP_SHL_AUG; sign = "<<"; break;
        default: in_place = op == OP_SHR_AUG; sign = ">>"; break;
        }
        if (kind >= 0 && bitwise_slow(&vm->get_gc(), a, b, kind, out, in_place))
            return !vm->had_error();
        if (!instance_operator(vm, op, a, b, -1, -1, out))
        {
            vm->runtime_error("TypeError: unsupported operand type(s) for %s%s: '%s' and '%s'", sign, in_place ? "=" : "",
                              zen_type_name(a), zen_type_name(b));
            return false;
        }
        return !vm->had_error();
    }

    /* `x in generator`: its items one by one, up to the one that matches. */
    static ZEN_NOINLINE bool generator_contains(VM *vm, ObjFiber *gen, Value needle)
    {
        Value item;
        while (vm->generator_next(gen, &item))
            if (values_equal(item, needle) || values_deep_equal(item, needle))
                return true;
        return false;
    }

    int zen_order(VM *vm, Value a, Value b, bool or_equal, bool greater)
    {
        /* Lists are ordered by their first different pair: a loop, not recursion. */
        for (int depth = 0; depth < 1000; depth++)
        {
            if (a.type == VAL_INT && b.type == VAL_INT)
                return or_equal ? a.as.integer <= b.as.integer : a.as.integer < b.as.integer;
            if (is_numeric_like(a) && is_numeric_like(b))
                return numbers_less(a, b, or_equal);
            if (is_string(a) && is_string(b))
            {
                const int c = values_compare(a, b);
                return or_equal ? c <= 0 : c < 0;
            }
            if (is_array(a) && is_array(b))
            {
                ObjArray *xa = as_array(a), *xb = as_array(b);
                int32_t k = 0;
                for (; k < arr_count(xa) && k < arr_count(xb); k++)
                {
                    /* ints and strings (most tuple keys) are ordered in one comparison, not equal-then-less */
                    const Value x = xa->data[k], y = xb->data[k];
                    if (x.type == VAL_INT && y.type == VAL_INT)
                    {
                        if (x.as.integer != y.as.integer)
                            return x.as.integer < y.as.integer;
                        continue;
                    }
                    if (is_string(x) && is_string(y))
                    {
                        const int c = values_compare(x, y);
                        if (c != 0)
                            return c < 0;
                        continue;
                    }
                    if (!values_deep_equal(x, y))
                        break;
                }
                if (k < arr_count(xa) && k < arr_count(xb))
                {
                    a = xa->data[k];
                    b = xb->data[k];
                    continue;
                }
                return or_equal ? arr_count(xa) <= arr_count(xb) : arr_count(xa) < arr_count(xb);
            }
            if (is_set(a) && is_set(b))
            {
                ObjSet *sa = as_set(a), *sb = as_set(b);
                for (int32_t i = 0; i < sa->capacity; i++)
                    if (sa->nodes[i].hash != 0xFFFFFFFFu && !set_contains(sb, sa->nodes[i].key))
                        return 0;
                return or_equal || sa->count < sb->count;
            }
            if (is_instance(a) || is_instance(b))
            {
                Value result;
                const int less = or_equal ? VM::SLOT_LE : VM::SLOT_LT, more = or_equal ? VM::SLOT_GE : VM::SLOT_GT;
                if (greater ? try_binary_operator(vm, b, a, more, less, &result)
                            : try_binary_operator(vm, a, b, less, more, &result))
                    return vm->had_error() ? -1 : (int)is_truthy_full(result);
            }
            Value left_over;
            if (view_operator(&vm->get_gc(), a, b, 2, &left_over)) /* d.keys() >= {"id"}: a and b came here in order */
            {
                const auto count = [](Value v) { return is_set(v) ? as_set(v)->count : (int32_t)arr_count(as_array(v)); };
                return as_set(left_over)->count == 0 && (or_equal || count(a) < count(b));
            }
            const char *op = greater ? (or_equal ? ">=" : ">") : or_equal ? "<=" : "<";
            if (greater)
            {
                const Value left = b;
                b = a;
                a = left;
            }
            if (is_vec(a) || is_vec(b))
                vm->runtime_error("unsupported operand type(s) for %s: '%s' and '%s'", op,
                                  zen_type_name_of(a), zen_type_name_of(b));
            else
                vm->runtime_error("TypeError: '%s' not supported between instances of '%s' and '%s'", op,
                                  zen_type_name_of(a), zen_type_name_of(b));
            return -1;
        }
        vm->runtime_error("RecursionError: maximum recursion depth exceeded in comparison");
        return -1;
    }

    /* split([sep[, maxsplit]]) and rsplit(); *sep is null for whitespace. */
    static ZEN_NOINLINE bool split_arguments(VM *vm, const char *method, const Value *args, int nargs,
                                             ObjMap *kw, ObjString **sep, int *maxsplit)
    {
        Value given[2] = {nargs >= 1 ? args[0] : val_nil(), nargs >= 2 ? args[1] : val_int(-1)};
        if (nargs > 2)
        {
            vm->runtime_error("TypeError: %s() expects at most 2 arguments", method);
            return false;
        }
        int used = 0;
        static const char *const names[2] = {"sep", "maxsplit"};
        for (int i = 0; kw && i < 2; i++)
        {
            bool found = false;
            const Value v = map_get(kw, val_obj((Obj *)vm->make_string(names[i])), &found);
            if (!found)
                continue;
            if (i < nargs)
            {
                vm->runtime_error("TypeError: %s() got multiple values for argument '%s'", method, names[i]);
                return false;
            }
            given[i] = v;
            used++;
        }
        if (kw && kw->count != used)
        {
            vm->runtime_error("TypeError: %s() expects only the keywords sep and maxsplit", method);
            return false;
        }
        if (!is_nil(given[0]) && !is_string(given[0]))
        {
            vm->runtime_error("TypeError: %s() expects a string separator or None", method);
            return false;
        }
        if (!is_int(given[1]) && !is_bool(given[1]))
        {
            vm->runtime_error("TypeError: %s() maxsplit must be an integer", method);
            return false;
        }
        const int64_t limit = to_integer(given[1]);
        *sep = is_nil(given[0]) ? nullptr : as_string(given[0]);
        *maxsplit = limit < 0 || limit > 0x7FFFFFFF ? -1 : (int)limit;
        return true;
    }

    /* to_number() for the numeric paths of the arithmetic opcodes, which
    ** is_numeric_type lets None into: it must not count as 0. */
    static inline bool arith_number(Value v, double *out)
    {
        if (v.type == VAL_INT)
            *out = (double)v.as.integer;
        else if (v.type == VAL_FLOAT)
            *out = v.as.number;
        else if (v.type == VAL_BOOL)
            *out = v.as.boolean ? 1.0 : 0.0;
        else
            return false;
        return true;
    }

    /* Out of line: built in OP_NEG, the message costs its int path instructions. */
    static ZEN_NOINLINE void negate_type_error(VM *vm, Value v)
    {
        vm->runtime_error("TypeError: bad operand type for unary -: '%s'", zen_type_name_of(v));
    }

    /* list.extend(src) and `dst += src`; src is a list or a string. */
    static ZEN_NOINLINE void list_extend(GC *gc, ObjArray *dst, Value src)
    {
        gc_pause(gc);
        if (is_string(src))
        {
            ObjString *s = as_string(src);
            for (int k = 0; k < s->length; k++)
                array_push(gc, dst, val_obj((Obj *)create_string(gc, s->chars + k, 1)));
        }
        else
        {
            ObjArray *from = as_array(src);
            const int32_t n = arr_count(from);
            if (n > 0)
            {
                if (from == dst) /* the push can move the data it is reading */
                {
                    from = new_array(gc);
                    array_push_n(gc, from, dst->data, n);
                }
                array_push_n(gc, dst, from->data, n);
            }
        }
        gc_resume(gc);
    }

    static bool try_unary_operator(VM *vm, Value operand, int slot, Value *out)
    {
        if (!instance_has_method_slot(operand, slot))
            return false;

        *out = vm->invoke_operator(operand, slot, nullptr, 0);
        return true;
    }

    static bool try_string_operator(VM *vm, Value receiver, Value *out)
    {
        if (!instance_has_method_slot(receiver, VM::SLOT_STR))
            return false;

        *out = vm->invoke_operator(receiver, VM::SLOT_STR, nullptr, 0);
        return true;
    }

#ifdef ZEN_OPCODE_PROFILE
    static uint64_t g_prof_cycles[256];
    static uint64_t g_prof_count[256];
    static int g_prof_prev = -1;
    static uint64_t g_prof_t0 = 0;
    static bool g_prof_registered = false;

    static void zen_prof_dump()
    {
        int order[256];
        int n = 0;
        uint64_t total = 0;
        for (int i = 0; i < 256; i++)
        {
            if (g_prof_count[i])
            {
                order[n++] = i;
                total += g_prof_cycles[i];
            }
        }
        ct::sort(order, order + n, [](int a, int b) { return g_prof_cycles[a] > g_prof_cycles[b]; });
        fprintf(stderr, "\n%-18s %12s %14s %7s %8s\n", "opcode", "count", "cycles", "%", "avg");
        for (int k = 0; k < n && k < 40; k++)
        {
            int i = order[k];
            fprintf(stderr, "%-18s %12llu %14llu %6.1f%% %8.1f\n", opcode_name((OpCode)i),
                    (unsigned long long)g_prof_count[i], (unsigned long long)g_prof_cycles[i],
                    100.0 * (double)g_prof_cycles[i] / (double)(total ? total : 1),
                    (double)g_prof_cycles[i] / (double)g_prof_count[i]);
        }
        fprintf(stderr, "total dispatches: %llu\n", (unsigned long long)[]{ uint64_t c = 0; for (int i = 0; i < 256; i++) c += g_prof_count[i]; return c; }());
    }

    static inline void zen_prof_tick(int op)
    {
        uint64_t now = __rdtsc();
        if (g_prof_prev >= 0)
            g_prof_cycles[g_prof_prev] += now - g_prof_t0;
        else if (!g_prof_registered)
        {
            g_prof_registered = true;
            atexit(zen_prof_dump);
        }
        g_prof_count[op]++;
        g_prof_prev = op;
        g_prof_t0 = now;
    }
#endif


    /* Struct construction, out of line — see the call sites in OP_CALL.
    ** Returns false when it raised a runtime error. */
    ZEN_NOINLINE bool VM::call_make_struct(Value *R, int a, int nargs, Value callee)
    {
        ObjStructDef *def = as_struct_def(callee);
        if (nargs != def->num_fields)
        {
            runtime_error("struct '%s' expects %d args but got %d",
                          def->name->chars, def->num_fields, nargs);
            return false;
        }
        ObjStruct *s = (ObjStruct *)gc_new_obj(&gc_, sizeof(ObjStruct), OBJ_STRUCT);
        s->def = def;
        s->fields = (Value *)zen_alloc_now(&gc_, sizeof(Value) * def->num_fields);
        for (int fi = 0; fi < def->num_fields; fi++)
            s->fields[fi] = R[a + 1 + fi];
        R[a] = val_obj((Obj *)s);
        return true;
    }

    ZEN_NOINLINE void VM::call_make_native_struct(Value *R, int a, int nargs, Value callee)
    {
        NativeStructDef *def = as_native_struct_def(callee);
        ObjNativeStruct *ns = (ObjNativeStruct *)gc_new_obj(&gc_, sizeof(ObjNativeStruct), OBJ_NATIVE_STRUCT);
        ns->def = def;
        ns->data = zen_alloc_now(&gc_, def->struct_size);
        memset(ns->data, 0, def->struct_size);
        if (def->ctor)
            def->ctor(this, ns->data, nargs, &R[a + 1]);
        R[a] = val_obj((Obj *)ns);
    }

    /* The interned ObjString for `name`, or nullptr when no such string exists:
    ** field, property and method names are all interned, so a name that is not
    ** cannot belong to any class. */
    static ObjString *interned_name(GC *gc, ObjString *name)
    {
        if (name->obj.interned)
            return name;
        return find_interned(gc, name->chars, name->length, hash_string(name->chars, name->length));
    }

    int VM::instance_attr(Value receiver, ObjString *name, Value *out)
    {
        if (is_map(receiver) && as_map(receiver)->is_module)
        {
            ObjMap *mod = as_map(receiver);
            const Value key = val_obj((Obj *)name);
            if (mod->slots && module_global(mod, key, out))
                return 1;
            bool found;
            const Value v = map_get(mod, key, &found);
            if (!found)
            {
                if (name->length != 8 || memcmp(name->chars, "__name__", 8) != 0 || !module_name_of(mod)[0])
                    return module_extra(mod, name->chars, out);
                *out = val_obj((Obj *)make_string(module_name_of(mod)));
                return 1;
            }
            *out = v;
            return 1;
        }
        if (is_class(receiver))
            return class_attr(as_class(receiver), name, out);
        if (!is_instance(receiver))
            return function_attr(receiver, name, out);
        const ObjString *const wanted = name;
        name = interned_name(&gc_, name);
        if (!name) /* a text no class can have as a name */
            return instance_own_attr(receiver, wanted, out);
        ObjInstance *inst = as_instance(receiver);
        ObjClass *klass = inst->klass;
        for (int32_t fi = 0; fi < klass->num_fields; fi++)
        {
            if (klass->field_names[fi] == name)
            {
                const Value v = instance_field(inst, fi);
                if (is_missing_field(v))
                    break;
                *out = v;
                return 1;
            }
        }
        if (const NativeProperty *prop = class_find_property(klass, name))
        {
            if (!prop->getter)
            {
                runtime_error("'%s.%s' is write-only", klass->name->chars, name->chars);
                return -1;
            }
            return property_get(this, prop, receiver, out) ? 1 : -1;
        }
        Value method;
        if (find_method_in_chain(klass, name, &method))
        {
            if (is_free_method(method))
                *out = free_method_value(receiver, method);
            else if (is_closure(method) || is_native(method))
                *out = val_obj((Obj *)new_bound_method(&gc_, receiver, method));
            else
                return 0;
            return 1;
        }
        return class_shared_get(klass, name, out) ? 1 : instance_own_attr(receiver, name, out);
    }

    ZEN_FAILURE int VM::find_attr(Value receiver, ObjString *name, Value *out)
    {
        ObjFiber *const fiber = current_fiber_;
        Value *const base = fiber->stack_top;
        const int frames = fiber->frame_count;
        ++exception_probe_;
        const int found = instance_attr(receiver, name, out);
        --exception_probe_;
        if (found >= 0 || !take_exception(EXC_ATTRIBUTE, EXC_ATTRIBUTE))
            return found;
        close_upvalues(fiber, base);
        fiber->frame_count = frames;
        fiber->stack_top = base;
        fiber->state = FIBER_RUNNING;
        return 0;
    }

    ZEN_FAILURE const Value *VM::missing_field_value(ObjInstance *inst, int32_t field)
    {
        const ObjClass *const klass = inst->klass;
        cold_value_ = instance_field(inst, field);
        if (!is_missing_field(cold_value_))
            return &cold_value_;
        const ObjString *const name = field < klass->num_fields ? klass->field_names[field] : nullptr;
        const int found = name ? instance_own_attr(val_obj((Obj *)inst), name, &cold_value_) : 0;
        if (found == 0)
            runtime_error("AttributeError: '%s' object has no attribute '%s'", klass->name->chars, name ? name->chars : "?");
        return found > 0 ? &cold_value_ : nullptr;
    }

    ZEN_FAILURE int VM::instance_own_attr(Value receiver, const ObjString *name, Value *out)
    {
        ObjClass *klass = as_instance(receiver)->klass;
        const auto by_script = [&]() { /* __getattr__(name): asked last */
            Value method;
            if (!find_method_in_chain(klass, intern_string(&gc_, "__getattr__", 11), &method))
                return 0;
            Value arg = val_obj((Obj *)name);
            *out = call_fn_bound(is_free_method(method) ? as_bound_method(method)->method : method, true, receiver, &arg, 1);
            return had_error_ ? -1 : 1;
        };
        if (name->chars[0] != '_' || name->length < 5)
            return by_script();
        for (ObjClass *k = klass; k && name->chars[1] != '_'; k = k->parent) /* _Cls__x: here self.__x is called __x */
        {
            const int n = k->name->length + 1;
            if (name->length > n + 2 && !memcmp(name->chars + 1, k->name->chars, (size_t)n - 1) && !memcmp(name->chars + n, "__", 2))
                return instance_attr(receiver, make_string(name->chars + n), out);
        }
        if (!strcmp(name->chars, "__dict__"))
            return zen_vars(this, receiver, out);
        if (!strcmp(name->chars, "__class__"))
            *out = val_obj((Obj *)klass);
        else if (!strcmp(name->chars, "__doc__"))
            *out = klass->doc ? val_obj((Obj *)klass->doc) : val_nil();
        else if ((!strcmp(name->chars, "__cause__") || !strcmp(name->chars, "__context__")) && is_exception_instance(receiver))
            *out = val_nil();
        else
            return by_script();
        return 1;
    }

    /* What every class has beside __name__: __doc__, __bases__, __mro__, __qualname__. 0: not one of them. */
    ZEN_FAILURE int VM::class_own_attr(ObjClass *klass, const ObjString *name, Value *out)
    {
        const auto is = [name](const char *s) { return strcmp(name->chars, s) == 0; };
        if (is("__doc__"))
            *out = klass->doc ? val_obj((Obj *)klass->doc) : val_nil();
        else if (is("__qualname__"))
            *out = val_obj((Obj *)klass->name);
        else if (is("__bases__") || is("__mro__"))
        {
            const bool chain = is("__mro__");
            gc_pause(&gc_);
            ObjArray *list = new_tuple(&gc_, 0);
            ObjClass *const object = as_class(late_builtin("object"));
            ObjClass *k = chain ? klass : klass->parent;
            for (; k && k != object; k = chain ? k->parent : nullptr)
                array_push(&gc_, list, val_obj((Obj *)k));
            if (klass != object && (chain || arr_count(list) == 0))
                array_push(&gc_, list, val_obj((Obj *)object));
            else if (chain && klass == object)
                array_push(&gc_, list, val_obj((Obj *)object));
            gc_resume(&gc_);
            *out = val_obj((Obj *)list);
        }
        else
            return class_shared_get(klass, name, out);
        return 1;
    }

    ZEN_FAILURE bool VM::function_attr(Value f, const ObjString *name, Value *out)
    {
        if (is_bound_method(f))
        {
            const ObjBoundMethod *bm = as_bound_method(f);
            Value method = bm->method;
            if (is_class(bm->receiver) && is_closure(method)) /* Cls.m: a function that calls the method of that name */
                find_method_in_chain(as_class(bm->receiver), as_closure(method)->func->name, &method);
            f = method;
        }
        if (!is_closure(f))
            return false;
        ObjClosure *cl = as_closure(f);
        if (const ObjMap *attrs = func_attrs(&gc_, cl, false))
        {
            bool found;
            *out = map_get((ObjMap *)attrs, val_obj((Obj *)name), &found);
            if (found)
                return true;
        }
        const auto is = [name](const char *s) { return strcmp(name->chars, s) == 0; };
        const ObjFunc *fn = cl->func;
        if (is("__doc__"))
            *out = fn->doc > 0 && fn->doc <= fn->const_count ? fn->constants[fn->doc - 1] : val_nil();
        else if (is("__name__") && fn->name)
        {
            const char *dot = strrchr(fn->name->chars, '.'); /* a method is called Cls.m */
            *out = dot ? val_obj((Obj *)make_string(dot + 1)) : val_obj((Obj *)fn->name);
        }
        else if (is("__qualname__") && fn->name)
            *out = val_obj((Obj *)fn->name);
        else if (is("__dict__"))
            *out = val_obj((Obj *)func_attrs(&gc_, cl, true));
        else if (is("__defaults__"))
        {
            for (int i = 0; i < fn->default_count; i++) /* one worked out at the def is in a variable of its own */
                if (is_string(fn->defaults[i]) && as_string(fn->defaults[i])->chars[0] == '\x01')
                    return false;
            gc_pause(&gc_);
            ObjArray *values = fn->default_count > 0 ? new_tuple(&gc_, fn->default_count) : nullptr;
            for (int i = 0; i < fn->default_count; i++)
                array_push(&gc_, values, fn->defaults[i]);
            gc_resume(&gc_);
            *out = values ? val_obj((Obj *)values) : val_nil();
        }
        else
            return false;
        return true;
    }

    ZEN_FAILURE bool VM::function_set_attr(Value f, ObjString *name, Value val)
    {
        if (!is_closure(f))
            return false;
        if (is_string(val))
            val.as.obj->flags |= OBJ_FLAG_SHARED;
        gc_pause(&gc_);
        map_set(&gc_, func_attrs(&gc_, as_closure(f), true), val_obj((Obj *)name), val);
        gc_resume(&gc_);
        return true;
    }

    bool VM::class_set_shared(ObjClass *klass, ObjString *name, Value val)
    {
        Value now;
        name = intern_string(&gc_, name->chars, name->length);
        if (!class_shared_get(klass, name, &now))
        {
            /* a new one: not over a method, a property or a class value the instances copied, and a function would be
            ** a method, which a finished class takes no more */
            if (!klass->sealed || is_closure(val) || is_native(val) || find_method_in_chain(klass, name, &now) ||
                class_find_property(klass, name) || (name->length > 4 && !memcmp(name->chars, "__", 2)))
                return false;
            for (int32_t fi = 0; fi < klass->num_fields && fi < klass->num_field_defaults; fi++)
                if (klass->field_names[fi] == name && !is_unset_default(klass->field_defaults[fi]) &&
                    !is_missing_field(klass->field_defaults[fi]))
                    return false;
        }
        if (is_string(val))
            val.as.obj->flags |= OBJ_FLAG_SHARED;
        gc_pause(&gc_);
        if (!klass->shared)
        {
            klass->shared = new_map(&gc_);
            gc_write_barrier(&gc_, (Obj *)klass, (Obj *)klass->shared);
        }
        map_set(&gc_, klass->shared, val_obj((Obj *)name), val);
        gc_resume(&gc_);
        return true;
    }

    /* getattr/hasattr on a class, as `Cls.name` resolves: __name__, what the class body gave a variable, a method. */
    int VM::class_attr(ObjClass *klass, ObjString *name, Value *out)
    {
        if (name->length == 8 && memcmp(name->chars, "__name__", 8) == 0)
        {
            *out = val_obj((Obj *)klass->name);
            return 1;
        }
        name = interned_name(&gc_, name);
        if (!name)
            return 0;
        for (int32_t fi = 0; fi < klass->num_fields; fi++)
            if (klass->field_names[fi] == name)
            {
                const Value v = fi < klass->num_field_defaults ? klass->field_defaults[fi] : val_unset_default();
                if (is_missing_field(v) || is_unset_default(v))
                    break;
                *out = v;
                return 1;
            }
        if (!find_method_in_chain(klass, name, out))
            return class_own_attr(klass, name, out);
        if (is_free_method(*out))
            *out = free_method_value(val_obj((Obj *)klass), *out);
        else if (is_closure(*out) || is_native(*out))
            *out = unbound_method_value(klass, name);
        return 1;
    }

    bool VM::instance_has_attr(Value receiver, ObjString *name)
    {
        if ((is_map(receiver) && as_map(receiver)->is_module) || is_class(receiver))
        {
            Value unused;
            return instance_attr(receiver, name, &unused) == 1;
        }
        if (!is_instance(receiver))
        {
            Value unused;
            return function_attr(receiver, name, &unused);
        }
        Value held;
        ObjString *const wanted = name;
        name = interned_name(&gc_, name);
        if (!name)
            return find_attr(receiver, wanted, &held) == 1;
        ObjClass *klass = as_instance(receiver)->klass;
        for (int32_t fi = 0; fi < klass->num_fields; fi++)
            if (klass->field_names[fi] == name)
            {
                if (is_missing_field(instance_field(as_instance(receiver), fi)))
                    break;
                return true;
            }
        if (const NativeProperty *prop = class_find_property(klass, name))
            if (!prop->getter)
                return false;
        return find_attr(receiver, name, &held) == 1; /* runs the getter of a property: it may say there is none */
    }

    static void grow_field_defaults(GC *gc, ObjClass *klass, int32_t count)
    {
        const int32_t old_n = klass->num_field_defaults;
        if (count <= old_n)
            return;
        gc_pause(gc);
        klass->field_defaults = (Value *)zen_realloc(gc, klass->field_defaults,
                                                     sizeof(Value) * old_n, sizeof(Value) * count);
        gc_resume(gc);
        for (int32_t fi = old_n; fi < count; fi++)
            klass->field_defaults[fi] = val_unset_default(); /* no class value, not a None the class gave */
        klass->num_field_defaults = count;
    }

    int VM::instance_delete_attr(Value receiver, ObjString *name)
    {
        if (!is_instance(receiver))
            return 0;
        name = interned_name(&gc_, name);
        ObjInstance *inst = as_instance(receiver);
        ObjClass *klass = inst->klass;
        for (int32_t fi = 0; name && fi < klass->num_fields; fi++)
        {
            if (klass->field_names[fi] != name)
                continue;
            if (fi >= inst->num_fields || is_missing_field(inst->fields[fi]))
                break;
            /* Undefined on the instance: a read shows the class's own value (None included), as a class
            ** attribute does in Python (instance_field), and a second del is an AttributeError. */
            inst->fields[fi] = val_missing_field();
            return 1;
        }
        const NativeProperty *prop = name ? class_find_property(klass, name) : nullptr;
        if (prop && prop->getter && prop->getter->type != OBJ_NATIVE)
        {
            /* `@name.deleter` is kept as a method under a name no script can write */
            char hidden[300];
            const int len = snprintf(hidden, sizeof(hidden), "%s.deleter", name->chars);
            Value method;
            if (len >= (int)sizeof(hidden) || !find_method_in_chain(klass, intern_string(&gc_, hidden, len), &method))
            {
                runtime_error("AttributeError: property '%s' of '%s' object has no deleter", name->chars, klass->name->chars);
                return -1;
            }
            call_method(receiver, method, nullptr, 0);
            return had_error_ ? -1 : 1;
        }
        return 0;
    }

    bool VM::delete_field(Value receiver, ObjString *name)
    {
        const int deleted = instance_delete_attr(receiver, name);
        if (deleted > 0)
            return true;
        if (deleted == 0)
            runtime_error("AttributeError: '%s' object has no attribute '%s'", zen_type_name_of(receiver), name->chars);
        return false;
    }

    /* OP_SETFIELD_BACK: is `val`, read from this attribute and changed since, to be stored? What is a copy is; so is what a
    ** native getter gave, which may be one. An object a property of the script, or __getattr__, gave is not. */
    bool VM::stores_back(ObjClass *klass, ObjString *name, Value val)
    {
        if (is_vec(val))
            return true;
        const NativeProperty *prop = class_find_property(klass, name);
        return prop && prop->getter && prop->getter->type == OBJ_NATIVE;
    }

    int VM::instance_set_attr(Value receiver, ObjString *name, Value val)
    {
        if (is_map(receiver) && as_map(receiver)->is_module && as_map(receiver)->slots)
        {
            ObjMap *mod = as_map(receiver);
            const Value key = val_obj((Obj *)intern_string(&gc_, name->chars, name->length));
            if (!module_set_global(mod, key, val))
                map_set(&gc_, mod, key, val);
            return 1;
        }
        if (set_library_attr(receiver, name, val))
            return 1;
        if (is_class(receiver)) /* `setattr(Cls, name, v)` */
        {
            ObjClass *klass = as_class(receiver);
            if (class_set_shared(klass, name, val))
                return 1;
            ObjString *key = interned_name(&gc_, name);
            for (int32_t fi = 0; key && fi < klass->num_fields && fi < klass->num_field_defaults; fi++)
                if (klass->field_names[fi] == key)
                {
                    runtime_error(ZEN_CLASS_VAR_WRITE_MSG, (int)klass->name->length, klass->name->chars,
                                  (int)name->length, name->chars);
                    return -1;
                }
            return 0;
        }
        if (!is_instance(receiver))
            return function_set_attr(receiver, name, val);
        if (!name->obj.interned) /* field names are compared by pointer */
            name = intern_string(&gc_, name->chars, name->length);
        ObjInstance *inst = as_instance(receiver);
        ObjClass *klass = inst->klass;
        int32_t class_idx = -1;
        for (int32_t fi = 0; fi < klass->num_fields; fi++)
        {
            if (klass->field_names[fi] == name)
            {
                class_idx = fi;
                break;
            }
        }
        if (class_idx >= 0 && class_idx < inst->num_fields)
        {
            inst->fields[class_idx] = val;
            return 1;
        }
        if (class_idx < 0 && (klass->num_props > 0 || klass->parent))
        {
            /* Not a field anywhere: a native property (own or inherited)
            ** takes the store instead of a new script field that would
            ** shadow it. */
            if (const NativeProperty *prop = class_find_property(klass, name))
            {
                if (!prop->setter)
                {
                    if (prop->getter && prop->getter->type != OBJ_NATIVE)
                    {
                        runtime_error("AttributeError: property '%s' of '%s' object has no setter", name->chars,
                                      klass->name->chars);
                        return -1;
                    }
                    runtime_error("'%s.%s' is read-only", klass->name->chars, name->chars);
                    return -1;
                }
                return property_set(this, prop, receiver, val) ? 1 : -1;
            }
        }
        if (class_idx < 0)
        {
            Value method;
            if (find_method_in_chain(klass, name, &method) && !class_find_property(klass, name))
            {
                runtime_error("AttributeError: '%s.%s' is a method; zenpy instance attributes cannot hide methods",
                              klass->name->chars, name->chars);
                return -1;
            }
            for (int32_t fi = 0; fi < klass->num_fields; fi++) /* a hidden field of a native class (ClassBuilder::field) */
                if (const ObjString *own = klass->field_names[fi]; own && !own->obj.interned && !strcmp(own->chars, name->chars))
                {
                    runtime_error("AttributeError: '%s' object has no attribute '%s'", klass->name->chars, name->chars);
                    return -1;
                }
            class_idx = klass->num_fields;
            klass->num_fields = class_idx + 1;
            gc_pause(&gc_);
            klass->field_names = (ObjString **)zen_realloc(
                &gc_, klass->field_names,
                sizeof(ObjString *) * class_idx,
                sizeof(ObjString *) * (class_idx + 1));
            gc_resume(&gc_);
            klass->field_names[class_idx] = name;
            grow_field_defaults(&gc_, klass, class_idx + 1);
            klass->field_defaults[class_idx] = val_missing_field();
            if (class_idx < klass->first_dynamic_field)
                klass->first_dynamic_field = class_idx;
        }
        /* Grow the instance's fields; all of them live in the arena. */
        int32_t old_n = inst->num_fields;
        int32_t new_n = class_idx + 1;
        gc_pause(&gc_);
        if (inst->fields_inline)
        {
            Value *detached = (Value *)zen_alloc_owned(&gc_, &inst->obj, sizeof(Value) * new_n);
            if (old_n > 0 && inst->fields) /* memcpy(dst, nullptr, 0) is UB */
                memcpy(detached, inst->fields, sizeof(Value) * old_n);
            inst->fields = detached;
            inst->fields_inline = false;
        }
        else
        {
            inst->fields = (Value *)zen_realloc(
                &gc_, inst->fields,
                sizeof(Value) * old_n,
                sizeof(Value) * new_n);
        }
        gc_resume(&gc_);
        for (int32_t fi = old_n; fi < new_n; fi++)
        {
            const Value d = fi < klass->num_field_defaults ? klass->field_defaults[fi] : val_nil();
            inst->fields[fi] = is_unset_default(d) ? val_missing_field() : d;
        }
        inst->fields[class_idx] = val;
        inst->num_fields = new_n;
        return 1;
    }

#include "vm_cold.inl"

    /* OP_EVAL compilation, out of line. A Compiler is ~82 KB and eval needs two
    ** of them; as locals of execute() they inflated its frame to ~170 KB, and
    ** with stack-clash protection every host->script entry probed all of it.
    ** Returns nullptr when neither compile attempt succeeded. */
    ZEN_NOINLINE ObjFunc *VM::compile_eval_source(const char *source)
    {
        const ObjString *file = caller_file();
        Compiler comp;
        comp.set_eval_file(file ? file->chars : nullptr);
        ObjFunc *fn = comp.compile_eval(&gc_, this, source, "<eval>", /*silent=*/true);
        if (!fn)
        {
            Compiler comp2;
            comp2.set_eval_file(file ? file->chars : nullptr);
            fn = comp2.compile_unkept(&gc_, this, source, "<eval>");
        }
        return fn;
    }

/* One loop for both when the dispatch reads the table inside the VM: see vm_execute.inl. */
#if defined(ZEN_COMPUTED_GOTO) && !ZEN_DEBUG_HOOK && !defined(ZEN_OPCODE_PROFILE)
#define ZEN_METER_BY_TABLE 1
#else
#define ZEN_METER_BY_TABLE 0
#endif

#define ZEN_METERED 0
#define ZEN_EXECUTE_NAME execute_plain
#include "vm_execute.inl"
#undef ZEN_METERED
#undef ZEN_EXECUTE_NAME

#if !ZEN_METER_BY_TABLE
#define ZEN_METERED 1
#define ZEN_EXECUTE_NAME execute_metered
#include "vm_execute.inl"
#undef ZEN_METERED
#undef ZEN_EXECUTE_NAME
#endif

    static_assert(VM::SLOT_EQ == kSlotEq && VM::SLOT_HASH == kSlotHash, "operator slot indices used by memory.cpp");

    /* The VM that is running on this thread: the dict and set code has no VM to call __hash__ and __eq__ with.
    ** Outside any execute() it is the last VM that ran: a host's map_get/map_set with an instance key between runs
    ** of two VMs uses that one, not the dict's owner (bug 181, a known limit; the fix is a variant taking the VM). */
    static thread_local VM *active_vm = nullptr;

    bool instance_hash_value(ObjInstance *inst, int64_t *out)
    {
        VM *vm = active_vm;
        if (!vm)
            return false;
        Value r = vm->invoke_operator(val_obj((Obj *)inst), VM::SLOT_HASH, nullptr, 0);
        if (vm->had_error())
        {
            vm->key_error_ = true;
            return false;
        }
        if (!is_int(r))
        {
            vm->runtime_error("TypeError: __hash__ method should return an integer");
            vm->key_error_ = true;
            return false;
        }
        *out = r.as.integer;
        return true;
    }

    /* The key hash of the int __hash__ returns: an instance equal to 2 whose __hash__ is hash(2)
    ** finds the key 2, and the other way round, as in Python. */
    uint32_t instance_key_hash(ObjInstance *inst)
    {
        int64_t h;
        if (!instance_hash_value(inst, &h))
            return 0;
        return value_key_hash(val_int(h));
    }

    bool instance_key_equal(ObjInstance *a, Value other)
    {
        VM *vm = active_vm;
        if (!vm)
            return false;
        Value r = vm->invoke_operator(val_obj((Obj *)a), VM::SLOT_EQ, &other, 1);
        if (vm->had_error())
        {
            vm->key_error_ = true;
            return false;
        }
        if (vm->is_not_implemented(r)) /* neither side knows: the same object or not */
            return is_obj(other) && other.as.obj == (Obj *)a;
        return is_truthy_full(r);
    }

    void table_changed_in_compare()
    {
        VM *vm = active_vm;
        if (!vm || vm->had_error())
            return;
        vm->runtime_error("RuntimeError: dictionary changed size during a key comparison");
        vm->key_error_ = true;
    }

    void deep_compare_too_deep()
    {
        VM *vm = active_vm;
        if (!vm || vm->had_error())
            return;
        vm->runtime_error("RecursionError: maximum recursion depth exceeded in comparison");
        vm->key_error_ = true;
    }

    /* how many execute() calls are on this thread's C stack: the VM of the outer one gets the thread back */
    static thread_local int active_depth = 0;

    void forget_active_vm(VM *vm)
    {
        if (active_vm == vm)
            active_vm = nullptr;
    }

    void VM::execute(ObjFiber *fiber)
    {
        /* A VM run from inside a native of another (an editor that has the game VM run code): when it returns, the
        ** caller's VM is the running one again, or its dict code would call __hash__ / __eq__ on this VM (bug 179).
        ** Outside any execute() the last VM that ran stays, for host code that compares keys between runs. */
        VM *const outer = active_depth > 0 ? active_vm : nullptr;
        active_vm = this;
        active_depth++;
        /* The keywords of the native this runs under (`sorted(xs, key=f)`) are not for the natives f calls. */
        ObjMap *const outer_kwargs = kwargs_;
        const bool outer_taken = kwargs_taken_;
        if (__builtin_expect(outer_kwargs != nullptr, 0))
            kwargs_ = nullptr;
#if !ZEN_METER_BY_TABLE
        if (__builtin_expect(metered_, 0))
            execute_metered(fiber);
        else
#endif
            execute_plain(fiber);
        if (__builtin_expect(outer_kwargs != nullptr, 0))
        {
            kwargs_ = outer_kwargs;
            kwargs_taken_ = outer_taken;
        }
        active_depth--;
        if (outer)
            active_vm = outer;
        if (__builtin_expect(fiber->state == FIBER_DONE, 0) && (fiber->obj.flags & OBJ_FLAG_RELEASE_DONE))
            release_fiber_stack(fiber);
    }

} /* namespace zen */
