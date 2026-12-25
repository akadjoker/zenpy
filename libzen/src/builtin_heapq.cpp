/*
** builtin_heapq.cpp — heapq module for Zen
**
** heappush, heappop, heapify, heapreplace, heappushpop, nlargest and nsmallest on a plain list, with CPython's own sift order
** (_siftdown / _siftup of Lib/heapq.py), so the list holds its items in the same places as in CPython.
** Items compare with `<` as the operators give it (zen_order): numbers, strings, lists (tuples) item by item,
** instances through __lt__. A __lt__ that changes the size of the heap is a RuntimeError.
*/
#include "module.h"
#include "vm.h"
#include "memory.h"
#include "text_internal.h"

namespace zen
{
    namespace
    {
        void heap_store_barrier(VM *vm, ObjArray *heap, Value v)
        {
            if (v.type == VAL_OBJ)
                gc_write_barrier(&vm->get_gc(), (Obj *)heap, v.as.obj);
        }

        bool heap_arg(VM *vm, const char *fn, Value v, ObjArray **out)
        {
            if (!is_array(v))
            {
                vm->runtime_error("TypeError: heapq.%s() argument 1 must be list", fn);
                return false;
            }
            *out = as_array(v);
            return true;
        }

        /* a < b; -1 with the error set (also when a __lt__ changed the heap's size) */
        int heap_less(VM *vm, ObjArray *heap, int32_t size, Value a, Value b)
        {
            const int r = zen_order(vm, a, b, false);
            if (r < 0)
                return -1;
            if (arr_count(heap) != size)
            {
                vm->runtime_error("RuntimeError: list changed size during iteration");
                return -1;
            }
            return r > 0 ? 1 : 0;
        }

        /* Lib/heapq.py _siftdown: the item at pos moves up towards startpos */
        bool sift_down(VM *vm, ObjArray *heap, int32_t startpos, int32_t pos)
        {
            const int32_t size = arr_count(heap);
            const Value newitem = heap->data[pos];
            while (pos > startpos)
            {
                const int32_t parentpos = (pos - 1) >> 1;
                const Value parent = heap->data[parentpos];
                const int lt = heap_less(vm, heap, size, newitem, parent);
                if (lt < 0)
                    return false;
                if (!lt)
                    break;
                heap->data[pos] = parent;
                pos = parentpos;
            }
            heap->data[pos] = newitem;
            return true;
        }

        /* Lib/heapq.py _siftup: the smaller child moves up until a leaf, then the item sifts down from there */
        bool sift_up(VM *vm, ObjArray *heap, int32_t pos)
        {
            const int32_t endpos = arr_count(heap);
            const int32_t startpos = pos;
            const Value newitem = heap->data[pos];
            int32_t childpos = 2 * pos + 1;
            while (childpos < endpos)
            {
                const int32_t rightpos = childpos + 1;
                if (rightpos < endpos)
                {
                    const int lt = heap_less(vm, heap, endpos, heap->data[childpos], heap->data[rightpos]);
                    if (lt < 0)
                        return false;
                    if (!lt)
                        childpos = rightpos;
                }
                heap->data[pos] = heap->data[childpos];
                pos = childpos;
                childpos = 2 * pos + 1;
            }
            heap->data[pos] = newitem;
            return sift_down(vm, heap, startpos, pos);
        }

        int nat_heappush(VM *vm, Value *args, int nargs)
        {
            (void)nargs;
            ObjArray *heap;
            if (!heap_arg(vm, "heappush", args[0], &heap))
                return -1;
            array_push(&vm->get_gc(), heap, args[1]);
            if (!sift_down(vm, heap, 0, arr_count(heap) - 1))
                return -1;
            return 0;
        }

        int nat_heappop(VM *vm, Value *args, int nargs)
        {
            (void)nargs;
            ObjArray *heap;
            if (!heap_arg(vm, "heappop", args[0], &heap))
                return -1;
            if (arr_count(heap) == 0)
            {
                vm->runtime_error("IndexError: index out of range");
                return -1;
            }
            const Value last = array_pop(heap);
            if (arr_count(heap) == 0)
            {
                args[0] = last;
                return 1;
            }
            const Value top = heap->data[0];
            heap->data[0] = last;
            if (!sift_up(vm, heap, 0))
                return -1;
            args[0] = top;
            return 1;
        }

        ZEN_SMALL_BEGIN
        int nat_heapreplace(VM *vm, Value *args, int nargs)
        {
            (void)nargs;
            ObjArray *heap;
            if (!heap_arg(vm, "heapreplace", args[0], &heap))
                return -1;
            if (arr_count(heap) == 0)
            {
                vm->runtime_error("IndexError: index out of range");
                return -1;
            }
            const Value top = heap->data[0];
            heap->data[0] = args[1];
            heap_store_barrier(vm, heap, args[1]);
            if (!sift_up(vm, heap, 0))
                return -1;
            args[0] = top;
            return 1;
        }

        ZEN_SMALL_END
        int nat_heappushpop(VM *vm, Value *args, int nargs)
        {
            (void)nargs;
            ObjArray *heap;
            if (!heap_arg(vm, "heappushpop", args[0], &heap))
                return -1;
            Value item = args[1];
            const int32_t size = arr_count(heap);
            if (size > 0)
            {
                const int lt = heap_less(vm, heap, size, heap->data[0], item);
                if (lt < 0)
                    return -1;
                if (lt)
                {
                    const Value top = heap->data[0];
                    heap->data[0] = item;
                    heap_store_barrier(vm, heap, item);
                    item = top;
                    if (!sift_up(vm, heap, 0))
                        return -1;
                }
            }
            args[0] = item;
            return 1;
        }

        int nat_heapify(VM *vm, Value *args, int nargs)
        {
            (void)nargs;
            ObjArray *heap;
            if (!heap_arg(vm, "heapify", args[0], &heap))
                return -1;
            for (int32_t i = arr_count(heap) / 2 - 1; i >= 0; i--)
                if (!sift_up(vm, heap, i))
                    return -1;
            return 0;
        }

        ZEN_SMALL_BEGIN
        /* nsmallest(n, iterable, key=None) is sorted(iterable, key=key)[:n], as CPython defines it; nlargest the same with
        ** reverse=True. A keyword key arrives in its place (native_keywords.cpp). */
        int first_sorted(VM *vm, Value *args, int nargs, const char *fn, bool largest)
        {
            if (nargs < 2 || !(is_int(args[0]) || is_bool(args[0])))
            {
                if (nargs < 2)
                    vm->runtime_error("TypeError: %s() missing %d required positional argument%s", fn, 2 - nargs, nargs ? "" : "s");
                else
                    vm->runtime_error("TypeError: '%s' object cannot be interpreted as an integer", zen_type_name(args[0]));
                return -1;
            }
            Value items;
            if (!zen_spread_to_array(vm, args[1], &items) ||
                !vm->sort_list(as_array(items), nargs >= 3 ? args[2] : val_nil(), largest))
                return -1;
            ObjArray *list = as_array(items);
            const int64_t n = to_integer(args[0]);
            while (arr_count(list) > (n < 0 ? 0 : n))
                array_pop(list);
            args[0] = items;
            return 1;
        }

        ZEN_SMALL_END
        int nat_nlargest(VM *vm, Value *args, int nargs) { return first_sorted(vm, args, nargs, "nlargest", true); }
        int nat_nsmallest(VM *vm, Value *args, int nargs) { return first_sorted(vm, args, nargs, "nsmallest", false); }

        ZEN_SMALL_BEGIN
        /* merge(*iterables, key=None, reverse=False). All the items are read at once: on sorted inputs a stable sort of
        ** them one after another gives what the merge gives. */
        int nat_merge(VM *vm, Value *args, int nargs)
        {
            GC *gc = &vm->get_gc();
            Value key = val_nil(), reverse = val_bool(false);
            if (ObjMap *kw = vm->kwargs())
            {
                bool found;
                key = map_get(kw, val_obj((Obj *)vm->make_string("key")), &found);
                if (!found)
                    key = val_nil();
                reverse = map_get(kw, val_obj((Obj *)vm->make_string("reverse")), &found);
                if (!found)
                    reverse = val_bool(false);
            }
            ObjArray *all = new_array(gc);
            for (int i = 0; i < nargs; i++)
            {
                Value items;
                if (!zen_spread_to_array(vm, args[i], &items))
                    return -1;
                array_append(gc, all, as_array(items));
            }
            if (!vm->sort_list(all, key, is_truthy(reverse)))
                return -1;
            return vm->iter_of(val_obj((Obj *)all), &args[0]) ? 1 : -1;
        }
        ZEN_SMALL_END

        const NativeReg heapq_functions[] = {
            {"merge", nat_merge, -1},
            {"heappush", nat_heappush, 2},
            {"heappop", nat_heappop, 1},
            {"heapify", nat_heapify, 1},
            {"heapreplace", nat_heapreplace, 2},
            {"heappushpop", nat_heappushpop, 2},
            {"nlargest", nat_nlargest, -1, ZEN_NATIVE_MAX(3)},
            {"nsmallest", nat_nsmallest, -1, ZEN_NATIVE_MAX(3)},
        };
    } /* namespace */

    const NativeLib zen_lib_heapq = {
        "heapq",
        heapq_functions,
        (int)(sizeof(heapq_functions) / sizeof(heapq_functions[0])),
        nullptr,
        0,
        nullptr,
    };

} /* namespace zen */
