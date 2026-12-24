#ifndef ZEN_MEMORY_H
#define ZEN_MEMORY_H

#include "object.h"
#include "zen_arena.h"

namespace zen
{

    /*
    ** GC Tri-Color (Mark-Sweep incremental):
    **
    ** Fases:
    **   1. MARK — começa nas raízes (stack, globals, open upvalues)
    **              pinta roots de GRAY, depois processa grays→BLACK
    **   2. SWEEP — varre a linked list de objectos:
    **              WHITE → free; sobreviventes ficam com black_val e a troca
    **              de época (white_val <-> black_val) no fim do ciclo torna-os
    **              brancos para o seguinte, sem repintar (ver GC::born_val)
    **
    ** Tri-color invariant:
    **   "Um objecto BLACK nunca aponta directamente para WHITE"
    **   Se violar → write barrier pinta o target GRAY
    **
    ** Write barrier: quando código muta um campo de um objecto BLACK
    **   (ex: instance.field = new_string), o GC precisa saber.
    **   → marca o objecto como GRAY (re-scan no próximo step).
    **
    ** Strings interned: tabela separada; strings WHITE sem referências
    **   são removidas da tabela E libertadas.
    */

    struct GC
    {
        Obj *gray_stack; /* lista de objectos gray (para processar) */
        int gray_count;
        int gray_capacity;
        Obj **gray_list; /* array dinâmico de gray objects */

        size_t bytes_allocated;
        size_t collections; /* completed GC cycles (diagnostics/tests) */
        size_t next_gc; /* threshold para próximo ciclo */
        size_t limit;   /* the VM's memory limit in bytes, 0 = none (see VM::set_memory_limit) */
        size_t pause_saved_next_gc;
        int pause_depth;
        /* Inside a native destructor the collector runs: script cannot (VM::host_call_refused). */
        int in_destructor;
        size_t min_threshold; /* smallest heap that triggers a collection */
        float grow_factor;    /* next_gc = live bytes * grow_factor (>= 1.0) */
        size_t fixed_bytes;   /* part of bytes_allocated that lives as long as the VM: the threshold is above it */

        /* Tri-color epoch flip: the numeric values meaning "white" and
        ** "black" swap after every collection, so all survivors become
        ** white for the next cycle with zero repainting work. GRAY is
        ** fixed. Never use the GC_BLACK/GC_WHITE constants directly. */
        GCColor white_val;
        GCColor black_val;
        /* Colour of a new object: white_val between collections, so the next one traces it with no
        ** repainting; black_val while one runs, so what is born then survives it. */
        GCColor born_val;

        /* String interning table (open addressing) */
        ObjString **strings;
        int string_count;
        int string_capacity;

        /* The one-character strings split hands out, made on first use and
        ** marked as roots by every collection. */
        ObjString *char_strings[256];

        /* The attributes of functions, by ObjClosure::attrs. An empty place holds the next one plus one. */
        struct FuncAttrs { ObjMap *map; int32_t next_free; };
        FuncAttrs *func_attrs;
        int32_t func_attrs_count, func_attrs_capacity, func_attrs_free;

        /* Pool allocator for small objects */
        Arena arena;

        /* Back-pointer to VM (for GC trigger from zen_alloc) */
        void *vm;
        /* The VM that owns this heap, for native destructors. Unlike `vm` it
        ** is never cleared: `vm` is null while a collection runs, so that
        ** nothing starts another one, and a destructor still needs the VM. */
        void *owner;

        /* Optional external roots owned outside the GC object list. */
        void (*extra_mark)(GC *gc, void *ud);
        void *extra_mark_ud;
    };

    /* API de memória — substitui new/delete/malloc/free */
    void *zen_alloc(GC *gc, size_t size);
    void *zen_alloc_now(GC *gc, size_t size); /* alloc sem trigger GC (para objetos temporários durante construção) */
    void *zen_alloc_owned(GC *gc, Obj *owner, size_t size); /* zen_alloc_now for a buffer the owner frees: see obj_owns */
    void *zen_realloc(GC *gc, void *ptr, size_t old_size, size_t new_size);
    void zen_free(GC *gc, void *ptr, size_t size);

    /* A new GC object in the object pages, header set (colour born_val), the rest not initialised. Never collects. */
    Obj *gc_new_obj(GC *gc, size_t size, ObjType type);
    /* o now owns something outside its block (a buffer, an intern table entry): the sweep must visit it when it dies.
    ** For the types that do not always do: see gc_new_obj. */
    inline void obj_owns(Obj *o)
    {
        if (o->flags & OBJ_FLAG_PAGED)
            obj_page_set(obj_page_of(o)->owns, o);
    }
    /* The attributes of a function; made when create is set, else null without any. */
    ObjMap *func_attrs(GC *gc, ObjClosure *cl, bool create);
    /* Calls fn on every object in the heap. */
    void gc_for_each_obj(GC *gc, void (*fn)(Obj *, void *), void *ud);

    /* Criação de objectos (aloca + regista no GC) */
    ObjString *new_string(GC *gc, const char *chars, int length);
    ObjString *new_string_uninit(GC *gc, int length);
    ObjString *create_string(GC *gc, const char *chars, int length);
    ObjString *char_string(GC *gc, uint8_t c); /* the cached one-character string */
    ObjString *new_string_concat(GC *gc, ObjString *a, ObjString *b);
    ObjString *string_append_inplace(GC *gc, ObjString *a, ObjString *b);
    
    
    ObjFunc *new_func(GC *gc);
    ObjNative *new_native(GC *gc, NativeFn fn, int arity, ObjString *name, int flags = 0);
    ObjNative *new_native_generic(GC *gc, GenericNativeFn fn, int generic_arity, int arity, ObjString *name, int flags = 0);
    ObjArray *new_array(GC *gc);
    /* An empty list with room for n values inside the object (n > 0; see arr_is_inline). Never collects. */
    ObjArray *new_array_inline(GC *gc, int32_t n);
    /* An empty tuple with room for n values (n <= 0: none yet). */
    ObjArray *new_tuple(GC *gc, int32_t n);
    /* maxsplit < 0: no limit */
    ObjArray *string_split(GC *gc, const ObjString *s, const ObjString *sep, int maxsplit = -1);
    ObjArray *string_rsplit(GC *gc, const ObjString *s, const ObjString *sep, int maxsplit);
    ObjMap *new_map(GC *gc);
    ObjClass *new_class(GC *gc, ObjString *name, ObjClass *parent);
    /* The only ways to write a class's vtable: they keep vtable_used, the slots the collector marks. Neither collects. */
    void class_vtable_grow(GC *gc, ObjClass *k, int32_t size);
    void class_vtable_set(GC *gc, ObjClass *k, int32_t slot, Value v);
    /* Fills k's empty slots from its parent p (methods k does not override). */
    void class_vtable_inherit(GC *gc, ObjClass *k, ObjClass *p);
    ObjInstance *new_instance(GC *gc, ObjClass *klass);
    ObjRange *new_range(GC *gc, int64_t start, int64_t stop, int64_t step);
    ObjBoundMethod *new_bound_method(GC *gc, Value receiver, Value method);
    void destroy_instance(GC *gc, ObjInstance *inst); /* free persistent instance (C++ owned) */

    /* Array operations */
    void array_push_slow(GC *gc, ObjArray *arr, Value val); /* grow + push */
    void array_set(GC *gc, ObjArray *arr, int32_t index, Value val);
    Value array_pop(ObjArray *arr);
    void array_insert(GC *gc, ObjArray *arr, int32_t index, Value val);
    void array_remove(ObjArray *arr, int32_t index);
    void array_clear(ObjArray *arr);
    void array_reserve(GC *gc, ObjArray *arr, int32_t cap);
    int32_t array_find(ObjArray *arr, Value val);          /* -1 if not found */
    int32_t array_find_int(ObjArray *arr, int32_t target); /* fast unrolled int find */
    bool array_contains(ObjArray *arr, Value val);
    void array_reverse(ObjArray *arr);
    void array_sort_int(ObjArray *arr); /* ascending int sort */
    void array_copy(GC *gc, ObjArray *dst, ObjArray *src);
    void array_push_n(GC *gc, ObjArray *arr, const Value *vals, int32_t n);
    void array_append(GC *gc, ObjArray *dst, ObjArray *src);

    /* The hash a dict or set uses for a key (the hash() builtin returns it) */
    uint32_t value_key_hash(Value v);

    /* Map operations */
    bool map_set(GC *gc, ObjMap *map, Value key, Value val);
    /* Room for n keys in an empty map, so filling it does not grow it. Never collects. */
    void map_reserve(GC *gc, ObjMap *map, int32_t n);
    Value map_get(ObjMap *map, Value key, bool *found);
    /* map_get for a string key whose hash is already computed (a selector's own string): no hash_value, no values_equal call */
    Value map_get_string(ObjMap *map, ObjString *key, bool *found);
    /* The node index of a string key (hash already set), or -1 */
    int32_t map_find_string(const ObjMap *map, const ObjString *key);
    /* A field of `k` named like a method of `k` or of a parent, else nullptr: zenpy fields never hide methods. */
    ObjString *class_field_hiding_method(ObjClass *k);
    /* a // b for floats as CPython computes it (1 // 0.1 is 9.0, inf // 2 is nan); *mod gets a % b. b != 0. */
    double float_floordiv(double a, double b, double *mod);
    bool map_delete(ObjMap *map, Value key);
    bool map_contains(ObjMap *map, Value key);
    int32_t map_count(ObjMap *map);
    void map_clear(GC *gc, ObjMap *map);
    void map_keys(GC *gc, ObjMap *map, ObjArray *out);   /* collect all keys */
    void map_values(GC *gc, ObjMap *map, ObjArray *out); /* collect all values */

    /* Set operations */
    ObjSet *new_set(GC *gc);
    bool set_add(GC *gc, ObjSet *set, Value key);
    bool set_contains(ObjSet *set, Value key);
    bool set_remove(ObjSet *set, Value key);
    void set_clear(GC *gc, ObjSet *set);
    int32_t set_count(ObjSet *set);

    /* Buffer operations */
    ObjBuffer *new_buffer(GC *gc, BufferType btype, int32_t count);
    void buffer_set(ObjBuffer *buf, int32_t index, double val);
    double buffer_get(ObjBuffer *buf, int32_t index);
    void buffer_fill(ObjBuffer *buf, double val);

    /* GC control */
    void gc_init(GC *gc);
    void gc_collect(VM *vm);
#ifdef ZEN_DEBUG_STRESS_GC
    bool gc_stress_due();
#endif
    /* Inline: called around every native call (hot path). */
    inline void gc_pause(GC *gc)
    {
        if (!gc)
            return;
        if (gc->pause_depth++ == 0)
        {
            gc->pause_saved_next_gc = gc->next_gc;
            gc->next_gc = (size_t)-1;
        }
    }

    inline void gc_resume(GC *gc)
    {
        if (!gc || gc->pause_depth <= 0)
            return;
        if (--gc->pause_depth == 0)
            gc->next_gc = gc->pause_saved_next_gc;
    }
    void gc_sweep_all(GC *gc);
    void gc_mark_value(GC *gc, Value v);
    void gc_mark_obj(GC *gc, Obj *obj);

    inline const uint8_t *get_ws_table(void)
    {
        static uint8_t ws[256] = {0};
        static int init = 0;
        if (!init)
        {
            ws[(uint8_t)' '] = 1;
            ws[(uint8_t)'\t'] = 1;
            ws[(uint8_t)'\n'] = 1;
            ws[(uint8_t)'\r'] = 1;
            init = 1;
        }
        return ws;
    }

    inline const char *find_sep(const char *hay, int hlen,
                                const char *sep, int slen)
    {
        if (slen > hlen)
            return nullptr;
        if (slen == 0)
            return hay;
        const char *const last = hay + (hlen - slen); /* the last possible start */
        for (const char *p = hay; p <= last; ++p)
        {
            if (*p != sep[0]) /* no call where the first byte is everywhere */
            {
                p = (const char *)memchr(p, sep[0], (size_t)(last - p) + 1);
                if (!p)
                    return nullptr;
            }
            if (slen == 1 || (p[1] == sep[1] && memcmp(p + 2, sep + 2, (size_t)slen - 2) == 0))
                return p;
        }
        return nullptr;
    }

    /* Write barrier — chamar quando um obj BLACK recebe nova referência.
    ** Compares against the CURRENT epoch's colours: white/black swap every
    ** collection, so the GC_BLACK/GC_WHITE constants would be backwards on
    ** odd epochs. */
    inline void gc_write_barrier(GC *gc, Obj *parent, Obj *child)
    {
        if (parent->color == gc->black_val && child && child->color == gc->white_val)
        {
            parent->color = GC_GRAY;
            /* adiciona ao gray list para re-scan */
            if (gc->gray_count >= gc->gray_capacity)
            {
                gc->gray_capacity = gc->gray_capacity < 8 ? 8 : gc->gray_capacity * 2;
                gc->gray_list = (Obj **)realloc(gc->gray_list,
                                                sizeof(Obj *) * gc->gray_capacity);
            }
            gc->gray_list[gc->gray_count++] = parent;
        }
    }

    /* Inline fast paths — hot for game loops */
    inline void array_push(GC *gc, ObjArray *arr, Value val)
    {
        if (__builtin_expect(arr->end != arr->cap_end, 1))
        {
            *arr->end++ = val;
            if (__builtin_expect(val.type == VAL_OBJ, 0))
                gc_write_barrier(gc, (Obj *)arr, val.as.obj);
        }
        else
        {
            array_push_slow(gc, arr, val);
        }
    }

    /* Push int without GC barrier — caller knows it's not OBJ */
    inline void array_push_int(GC *gc, ObjArray *arr, int32_t n)
    {
        Value v;
        v.type = VAL_INT;
        v.as.integer = n;
        if (__builtin_expect(arr->end != arr->cap_end, 1))
        {
            *arr->end++ = v;
        }
        else
        {
            array_push_slow(gc, arr, v);
        }
    }

    inline void array_push_no_grow(GC *gc, ObjArray *arr, Value val)
    {

        *arr->end++ = val;
        if (__builtin_expect(val.type == VAL_OBJ, 0))
            gc_write_barrier(gc, (Obj *)arr, val.as.obj);
    }

    inline Value array_get(ObjArray *arr, int32_t index)
    {
        if (__builtin_expect((uint32_t)index < (uint32_t)arr_count(arr), 1))
            return arr->data[index];
        return val_nil_bare();
    }

    /* Pop without branch — caller guarantees count > 0 */
    inline Value array_pop_unsafe(ObjArray *arr)
    {
        return *--arr->end;
    }

    /* String interning */
    ObjString *intern_string(GC *gc, const char *chars, int length, uint32_t hash);
    ObjString *find_interned(GC *gc, const char *chars, int length, uint32_t hash);

    /* Convenience: auto-hash */
    inline ObjString *intern_string(GC *gc, const char *chars, int length)
    {
        return intern_string(gc, chars, length, hash_string(chars, length));
    }

} /* namespace zen */

#endif /* ZEN_MEMORY_H */
