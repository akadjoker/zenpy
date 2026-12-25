#include "memory.h"
#include "name_tables.h"
#include "c_number.h"
#include "vm.h"
#include <cmath>
#ifdef ZEN_DEBUG_STRESS_GC
#include <stdlib.h>
#endif

namespace zen
{
    
    /* Forward declare for GC trigger */
    void gc_collect(VM *vm);

    /* =========================================================
    ** Allocator base — wrapper fino sobre malloc/realloc/free.
    ** Contabiliza bytes para trigger do GC.
    ** ========================================================= */

#ifdef ZEN_DEBUG_STRESS_GC
    /* ZEN_GC_STRESS_EVERY=N collects at one allocation in N (and when the heap has grown, as always), for
    ** scripts too big to collect at every one */
    bool gc_stress_due()
    {
        static long every = 0;
        static long count = 0;
        if (every == 0)
        {
            const char *text = getenv("ZEN_GC_STRESS_EVERY");
            every = text ? atol(text) : 1;
            if (every < 1)
                every = 1;
        }
        return ++count % every == 0;
    }
#endif

    void *zen_alloc(GC *gc, size_t size)
    {
#ifdef ZEN_DEBUG_STRESS_GC
        if (gc->pause_depth == 0 && gc->vm && (gc_stress_due() || gc->bytes_allocated > gc->next_gc))
            gc_collect((VM *)gc->vm);
#else
        if (gc->pause_depth == 0 && gc->vm && gc->bytes_allocated > gc->next_gc)
            gc_collect((VM *)gc->vm);
#endif
        gc->bytes_allocated += size;
        return arena_alloc(&gc->arena, size);
    }
    void *zen_alloc_now(GC *gc, size_t size)
    {
        gc->bytes_allocated += size;
        return arena_alloc(&gc->arena, size);
    }

    void *zen_alloc_owned(GC *gc, Obj *owner, size_t size)
    {
        obj_owns(owner);
        return zen_alloc_now(gc, size);
    }

    void *zen_realloc(GC *gc, void *ptr, size_t old_size, size_t new_size)
    {
#ifdef ZEN_DEBUG_STRESS_GC
        if (gc->pause_depth == 0 && gc->vm && (gc_stress_due() || gc->bytes_allocated > gc->next_gc))
            gc_collect((VM *)gc->vm);
#else
        if (gc->pause_depth == 0 && gc->vm && gc->bytes_allocated > gc->next_gc)
            gc_collect((VM *)gc->vm);
#endif
        gc->bytes_allocated += new_size - old_size;
        return arena_realloc(&gc->arena, ptr, old_size, new_size);
    }

    void zen_free(GC *gc, void *ptr, size_t size)
    {
        gc->bytes_allocated -= size;
        arena_free(&gc->arena, ptr, size);
    }

    bool objects_equal(Obj *a, Obj *b)
    {
        if (a == b)
            return true;
        if (!a || !b || a->type != b->type)
            return false;

        if (a->type == OBJ_STRING)
        {
            ObjString *sa = (ObjString *)a;
            ObjString *sb = (ObjString *)b;
            return sa->length == sb->length &&
                   memcmp(sa->chars, sb->chars, (size_t)sa->length) == 0;
        }

        return false;
    }

    // find_sep — procura de substring portável


    /* =========================================================
    ** GC Init
    ** ========================================================= */

    void gc_init(GC *gc)
    {
        gc->white_val = GC_WHITE;
        gc->black_val = GC_BLACK;
        gc->born_val = GC_WHITE;
        gc->gray_list = nullptr;
        gc->gray_count = 0;
        gc->gray_capacity = 0;
        gc->bytes_allocated = 0;
        gc->limit = 0;
        gc->collections = 0;
        gc->min_threshold = kGCDefaultMinThreshold;
        gc->grow_factor = kGCDefaultGrowFactor;
        gc->fixed_bytes = 0;
        gc->next_gc = gc->min_threshold;
        gc->pause_saved_next_gc = gc->min_threshold;
        gc->pause_depth = 0;
        gc->in_destructor = 0;
        gc->vm = nullptr;
        gc->owner = nullptr;
        gc->extra_mark = nullptr;
        gc->extra_mark_ud = nullptr;
        memset(gc->char_strings, 0, sizeof(gc->char_strings));
        gc->func_attrs = nullptr;
        gc->func_attrs_count = gc->func_attrs_capacity = gc->func_attrs_free = 0;

        /* Pool allocator */
        arena_init(&gc->arena);

        /* String interning table — começa com 64 slots */
        gc->string_capacity = 64;
        gc->string_count = 0;
        gc->strings = (ObjString **)checked(calloc(gc->string_capacity, sizeof(ObjString *)), sizeof(ObjString *) * gc->string_capacity);
        gc->bytes_allocated += sizeof(ObjString *) * gc->string_capacity;
    }

    /* =========================================================
    ** Alocação de objectos — regista na linked list do GC.
    ** ========================================================= */

    /* The types that always own memory; a string, an instance, a closure or a list says so itself (obj_owns). */
    static const uint32_t kOwningTypes = 1u << OBJ_FUNC | 1u << OBJ_FIBER | 1u << OBJ_MAP | 1u << OBJ_SET |
                                         1u << OBJ_BUFFER | 1u << OBJ_STRUCT_DEF | 1u << OBJ_STRUCT | 1u << OBJ_CLASS |
                                         1u << OBJ_NATIVE_STRUCT_DEF | 1u << OBJ_NATIVE_STRUCT;

    /* Never collects: the object is in the heap before it is reachable from any root, and a collection here would
    ** sweep it. The next zen_alloc/zen_realloc after it is rooted collects. */
    static inline Obj *alloc_obj(GC *gc, size_t size, ObjType type)
    {
        size_t taken;
        Obj *obj = (Obj *)arena_alloc_obj(&gc->arena, size, &taken);
        gc->bytes_allocated += taken;
        obj->type = type;
        obj->color = gc->born_val;
        obj->interned = 0;
        /* The arena recycles blocks without zeroing — a stale OBJ_FLAG_SHARED
        ** here would silently pessimize string appends forever. */
        obj->flags = size <= (size_t)kArenaMaxBlockSize ? OBJ_FLAG_PAGED : 0;
        obj->hash = 0;
        if (kOwningTypes >> type & 1)
            obj_owns(obj);
        return obj;
    }

    Obj *gc_new_obj(GC *gc, size_t size, ObjType type)
    {
        return alloc_obj(gc, size, type);
    }

    /* The object of the lowest bit of `bits`, a word w of a bitmap of pg. */
    static inline Obj *obj_at(ObjPage *pg, int w, uint64_t bits)
    {
        return (Obj *)((char *)pg + ((size_t)w << kObjWordSpanShift) + ((size_t)ctz64(bits) << kObjGranuleShift));
    }

    void gc_for_each_obj(GC *gc, void (*fn)(Obj *, void *), void *ud)
    {
        Arena *a = &gc->arena;
        for (int i = 0; i < a->page_count; i++)
        {
            ObjPage *pg = a->pages[i];
            for (int w = 0; w < kObjPageWords; w++)
                for (uint64_t bits = arena_obj_word(a, pg, w); bits; bits &= bits - 1)
                    fn(obj_at(pg, w, bits), ud);
        }
        for (BigObj *h = a->big; h; h = h->next)
            fn((Obj *)(h + 1), ud);
    }

    /* =========================================================
    ** Strings — interned, hash pré-calculado, buffer inline.
    ** ========================================================= */

    ObjString *find_interned(GC *gc, const char *chars, int length, uint32_t hash)
    {
        if (gc->string_count == 0)
            return nullptr;

        uint32_t idx = hash & (gc->string_capacity - 1);
        for (;;)
        {
            ObjString *s = gc->strings[idx];
            if (s == nullptr)
                return nullptr;
            if (s->obj.hash == hash && s->length == length &&
                memcmp(s->chars, chars, length) == 0)
            {
                /* inside a native destructor the sweep is half done: a dead string still in the table is not found */
                if (__builtin_expect(gc->in_destructor == 0, 1) || s->obj.color != gc->white_val)
                    return s;
            }
            idx = (idx + 1) & (gc->string_capacity - 1);
        }
    }

    static void intern_table_grow(GC *gc)
    {
        int new_cap = gc->string_capacity * 2;
        size_t old_bytes = sizeof(ObjString *) * gc->string_capacity;
        size_t new_bytes = sizeof(ObjString *) * new_cap;
        ObjString **new_table = (ObjString **)checked(calloc(new_cap, sizeof(ObjString *)), sizeof(ObjString *) * new_cap);
        gc->bytes_allocated += new_bytes;

        /* re-hash tudo */
        for (int i = 0; i < gc->string_capacity; i++)
        {
            ObjString *s = gc->strings[i];
            if (s == nullptr)
                continue;
            uint32_t idx = s->obj.hash & (new_cap - 1);
            while (new_table[idx] != nullptr)
                idx = (idx + 1) & (new_cap - 1);
            new_table[idx] = s;
        }

        gc->bytes_allocated -= old_bytes;
        free(gc->strings);
        gc->strings = new_table;
        gc->string_capacity = new_cap;
    }

    static ObjString *alloc_string_raw(GC *gc, const char *chars, int length, uint32_t hash)
    {
        size_t total = sizeof(ObjString) + length + 1;
        ObjString *str = (ObjString *)alloc_obj(gc, total, OBJ_STRING);
        str->length = length;
        str->capacity = 0; /* tight allocation: length + 1 */
        memcpy(str->chars, chars, length);
        str->chars[length] = '\0';
        str->obj.hash = hash;
        return str;
    }

    ObjString *intern_string(GC *gc, const char *chars, int length, uint32_t hash)
    {
        /* Já existe? */
        ObjString *existing = find_interned(gc, chars, length, hash);
        if (existing)
            return existing;

        /* Grow se >75% — multiplication avoids division */
        if ((gc->string_count + 1) * 4 > gc->string_capacity * 3)
        {
            intern_table_grow(gc);
        }

        ObjString *str = alloc_string_raw(gc, chars, length, hash);
        str->obj.interned = 1;
        obj_owns(&str->obj); /* its place in the table */

        /* Insere na tabela */
        uint32_t idx = hash & (gc->string_capacity - 1);
        while (gc->strings[idx] != nullptr)
            idx = (idx + 1) & (gc->string_capacity - 1);
        gc->strings[idx] = str;
        gc->string_count++;

        return str;
    }

    ObjString *new_string_uninit(GC *gc, int length)
    {
        size_t total = sizeof(ObjString) + length + 1;
        ObjString *str = (ObjString *)alloc_obj(gc, total, OBJ_STRING);
        str->length = length;
        str->capacity = 0;
        str->chars[length] = '\0';
        str->obj.hash = 0; // caller define depois
        return str;
    }

    ObjString *new_string(GC *gc, const char *chars, int length)
    {
        uint32_t hash = hash_string(chars, length);
        return intern_string(gc, chars, length, hash);   
    }

    ObjString *create_string(GC *gc, const char *chars, int length)
    {
        /* hash on first use (hash_value): most pieces of a split or a format never become keys */
        return alloc_string_raw(gc, chars, length, 0);
    }

    ObjString *new_string_concat(GC *gc, ObjString *a, ObjString *b)
    {
        if (a->length == 0) return b;
        if (b->length == 0) return a;

        int64_t length64 = (int64_t)a->length + b->length;
        if (length64 > 0x7FFFFFFF)
        {
            fprintf(stderr, "[zen] string concatenation too large\n");
            return b; /* fallback — avoid crash */
        }
        ObjString *str = new_string_uninit(gc, (int)length64); /* exact size, hash on first use */
        memcpy(str->chars, a->chars, a->length);
        memcpy(str->chars + a->length, b->chars, b->length);
        return str;
    }

    ObjString *string_append_inplace(GC *gc, ObjString *a, ObjString *b)
{
    if (a->obj.interned || a->length == 0 || (a->obj.flags & OBJ_FLAG_SHARED))
        return new_string_concat(gc, a, b);
    if (b->length == 0)
        return a;

    int new_len = a->length + b->length;
    if (new_len < a->length) /* overflow check */
        return new_string_concat(gc, a, b);
    int needed = new_len + 1;

    if (a->capacity >= needed)
    {
        /* Fast path — espaço suficiente, zero alloc */
        memcpy(a->chars + a->length, b->chars, b->length);
        a->length = new_len;
        a->chars[new_len] = '\0';
        a->obj.hash = 0;
        return a;
    }

    /* Sem realloc — aloca nova string com capacidade generosa (2x needed) */
    /* Evita o patch O(n) da GC list completamente */
    int new_cap = needed * 2;
    new_cap = (new_cap + 7) & ~7;

    size_t total = sizeof(ObjString) + new_cap;
    ObjString *result = (ObjString *)alloc_obj(gc, total, OBJ_STRING);
    result->length = new_len;
    result->capacity = new_cap;
    memcpy(result->chars, a->chars, a->length);
    memcpy(result->chars + a->length, b->chars, b->length);
    result->chars[new_len] = '\0';
    result->obj.hash = 0;
    return result;
    /* 'a' fica orphan — GC trata dela no próximo sweep */
}

    /* =========================================================
    ** Criação de objectos compostos
    ** ========================================================= */

    ObjMap *func_attrs(GC *gc, ObjClosure *cl, bool create)
    {
        if (cl->obj.flags & OBJ_FLAG_ATTRS)
            return gc->func_attrs[cl->attrs].map;
        if (!create)
            return nullptr;
        gc_pause(gc);
        ObjMap *map = new_map(gc);
        int32_t at = gc->func_attrs_free - 1;
        if (at >= 0)
            gc->func_attrs_free = gc->func_attrs[at].next_free;
        else
        {
            if (gc->func_attrs_count == gc->func_attrs_capacity)
            {
                const int32_t now = gc->func_attrs_capacity ? gc->func_attrs_capacity * 2 : 8;
                const size_t bytes = sizeof(GC::FuncAttrs) * (size_t)now;
                gc->func_attrs = (GC::FuncAttrs *)checked(realloc(gc->func_attrs, bytes), bytes);
                gc->func_attrs_capacity = now;
            }
            at = gc->func_attrs_count++;
        }
        gc->func_attrs[at] = {map, 0};
        cl->attrs = at;
        cl->obj.flags |= OBJ_FLAG_ATTRS;
        obj_owns(&cl->obj);
        gc_resume(gc);
        return map;
    }

    ObjFunc *new_func(GC *gc)
    {
        ObjFunc *fn = (ObjFunc *)alloc_obj(gc, sizeof(ObjFunc), OBJ_FUNC);
        fn->arity = 0;
        fn->generic_arity = 0;
        fn->num_regs = 0;
        fn->code_count = 0;
        fn->code_capacity = 0;
        fn->const_count = 0;
        fn->const_capacity = 0;
        fn->upvalue_count = 0;
        fn->default_count = 0;
        fn->method_kind = 0;
        fn->doc = 0;
        fn->code = nullptr;
        fn->lines = nullptr;
        fn->constants = nullptr;
        fn->defaults = nullptr;
        fn->upval_descs = nullptr;
        fn->locvars = nullptr;
        fn->locvar_count = 0;
        fn->name = nullptr;
        fn->source = nullptr;
        fn->return_class = nullptr;
        fn->is_generator = false;
        fn->has_kwargs = false;
        fn->calls_super_init = false;
        fn->param_names = nullptr;
        fn->param_name_count = 0;
        fn->handlers = nullptr;
        fn->handler_count = 0;
        return fn;
    }

    ObjNative *new_native(GC *gc, NativeFn fn, int arity, ObjString *name, int flags)
    {
        ObjNative *nat = (ObjNative *)alloc_obj(gc, sizeof(ObjNative), OBJ_NATIVE);
        nat->fn = fn;
        nat->arity = arity;
        nat->generic_arity = 0;
        nat->flags = flags;
        nat->name = name;
        return nat;
    }

    ObjNative *new_native_generic(GC *gc, GenericNativeFn fn, int generic_arity, int arity, ObjString *name, int flags)
    {
        ObjNative *nat = (ObjNative *)alloc_obj(gc, sizeof(ObjNative), OBJ_NATIVE);
        nat->generic_fn = fn;
        nat->arity = arity;
        nat->generic_arity = generic_arity;
        nat->flags = flags;
        nat->name = name;
        return nat;
    }

    ObjArray *new_array(GC *gc)
    {
        ObjArray *arr = (ObjArray *)alloc_obj(gc, sizeof(ObjArray), OBJ_ARRAY);
        arr->data = nullptr;
        arr->end = nullptr;
        arr->cap_end = nullptr;
        return arr;
    }

    ObjArray *new_array_inline(GC *gc, int32_t n)
    {
        ObjArray *arr = (ObjArray *)alloc_obj(gc, sizeof(ObjArray) + sizeof(Value) * (size_t)n, OBJ_ARRAY);
        arr->data = (Value *)(arr + 1);
        arr->end = arr->data;
        arr->cap_end = arr->data + n;
        return arr;
    }

    bool class_shared_get(const ObjClass *k, const ObjString *name, Value *out)
    {
        bool found = false;
        for (; k && name && !found; k = k->parent)
            if (k->shared)
            {
                const Value v = map_get(k->shared, val_obj((Obj *)name), &found);
                if (found)
                    *out = v;
            }
        return found;
    }

    Value instance_field_of_class(const ObjInstance *inst, int32_t fi)
    {
        const ObjClass *k = inst->klass;
        /* None is a value the class may have given: only "no value" (unset or missing) is undefined */
        const Value d = fi < k->num_field_defaults ? k->field_defaults[fi] : val_missing_field();
        if (!is_unset_default(d) && !is_missing_field(d))
            return d;
        Value v;
        if (fi < k->num_fields && class_shared_get(k, k->field_names[fi], &v))
            return v;
        return fi < inst->num_fields ? val_missing_field() : fi < k->num_field_defaults ? d : val_nil_bare();
    }

    ObjArray *new_tuple(GC *gc, int32_t n)
    {
        ObjArray *arr = new_array_inline(gc, n > 0 ? n : 0);
        arr->obj.flags |= OBJ_FLAG_TUPLE;
        return arr;
    }

    static ObjArray *new_array_sized(GC *gc, int32_t n)
    {
        ObjArray *arr = new_array(gc);
        if (n > 0)
        {
            arr->data = (Value *)zen_alloc_owned(gc, &arr->obj, sizeof(Value) * n);
            arr->end = arr->data;
            arr->cap_end = arr->data + n;
        }
        return arr;
    }

    ObjString *char_string(GC *gc, uint8_t c)
    {
        ObjString *s = gc->char_strings[c];
        if (!s)
        {
            const char ch = (char)c;
            s = intern_string(gc, &ch, 1, hash_string(&ch, 1));
            s->obj.flags |= OBJ_FLAG_SHARED;
            gc->char_strings[c] = s;
        }
        return s;
    }

    static ObjString *split_piece(GC *gc, const char *p, int len)
    {
        return len == 1 ? char_string(gc, (uint8_t)*p) : create_string(gc, p, len);
    }

    struct Span
    {
        const char *p;
        int len;
    };

    static int split_spans(const ObjString *s, const ObjString *sep, int maxsplit, Span *out, int cap)
    {
        const char *p = s->chars;
        const char *end = p + s->length;
        int n = 0;
        if (!sep)
        {
            const uint8_t *ws = get_ws_table();
            for (;;)
            {
                while (p < end && ws[(uint8_t)*p])
                    p++;
                if (p >= end)
                    break;
                const char *start = p;
                if (n == maxsplit)
                    p = end;
                while (p < end && !ws[(uint8_t)*p])
                    p++;
                if (n < cap)
                    out[n] = {start, (int)(p - start)};
                n++;
            }
        }
        else if (sep->length == 0)
        {
            for (; p < end; p++, n++)
            {
                const bool rest = n == maxsplit;
                if (n < cap)
                    out[n] = {p, rest ? (int)(end - p) : 1};
                if (rest)
                    p = end - 1;
            }
        }
        else
        {
            for (;;)
            {
                const char *found = n == maxsplit ? nullptr : find_sep(p, (int)(end - p), sep->chars, sep->length);
                const char *stop = found ? found : end;
                if (n < cap)
                    out[n] = {p, (int)(stop - p)};
                n++;
                if (!found)
                    break;
                p = found + sep->length;
            }
        }
        return n;
    }

    ObjArray *string_split(GC *gc, const ObjString *s, const ObjString *sep, int maxsplit)
    {
        constexpr int kSpans = 32;
        Span local[kSpans];
        Span *spans = local;
        const int n = split_spans(s, sep, maxsplit, local, kSpans);
        if (n > kSpans)
        {
            spans = (Span *)checked(malloc(sizeof(Span) * n), sizeof(Span) * n);
            split_spans(s, sep, maxsplit, spans, n);
        }
        ObjArray *result = new_array_sized(gc, n);
        for (int i = 0; i < n; i++)
            array_push(gc, result, val_obj((Obj *)split_piece(gc, spans[i].p, spans[i].len)));
        if (spans != local)
            free(spans);
        return result;
    }

    ObjArray *string_rsplit(GC *gc, const ObjString *s, const ObjString *sep, int maxsplit)
    {
        gc_pause(gc);
        ObjArray *result = new_array(gc);
        const uint8_t *ws = get_ws_table();
        int end = s->length;
        for (int splits = 0;; splits++)
        {
            int start = 0;
            if (!sep)
            {
                while (end > 0 && ws[(uint8_t)s->chars[end - 1]])
                    end--;
                if (end == 0)
                    break;
                start = splits == maxsplit ? 0 : end;
                while (start > 0 && !ws[(uint8_t)s->chars[start - 1]])
                    start--;
            }
            else if (splits != maxsplit)
            {
                int k = end - sep->length;
                while (k >= 0 && memcmp(s->chars + k, sep->chars, (size_t)sep->length) != 0)
                    k--;
                start = k < 0 ? 0 : k + sep->length;
            }
            array_push(gc, result, val_obj((Obj *)split_piece(gc, s->chars + start, end - start)));
            if (sep && start == 0)
                break;
            end = sep ? start - sep->length : start;
        }
        for (int32_t a = 0, b = arr_count(result) - 1; a < b; a++, b--)
        {
            const Value t = result->data[a];
            result->data[a] = result->data[b];
            result->data[b] = t;
        }
        gc_resume(gc);
        return result;
    }

    ObjMap *new_map(GC *gc)
    {
        ObjMap *map = (ObjMap *)alloc_obj(gc, sizeof(ObjMap), OBJ_MAP);
        map->count = 0;
        map->capacity = 0;
        map->bucket_count = 0;
        map->free_head = 0;
        map->buckets = nullptr;
        map->nodes = nullptr;
        map->is_module = false;
        map->walked = false;
        map->slots = nullptr;
        return map;
    }

    /* =========================================================
    ** Array Operations — end-pointer layout for minimal push cost.
    ** Growth: power-of-2, initial cap 8, doubles each time (a start of 4 made
    ** lists of 5 to 8 appends 14% slower for 64 bytes saved: J48).
    ** ========================================================= */

    static inline int32_t grow_capacity(int32_t capacity, int32_t min_cap)
    {
        int32_t cap = capacity < min_cap ? min_cap : capacity;
        if (cap < 8)
            return 8;
        cap--;
        cap |= cap >> 1;
        cap |= cap >> 2;
        cap |= cap >> 4;
        cap |= cap >> 8;
        cap |= cap >> 16;
        cap++;
        return cap;
    }

    /* The buffer of arr with room for new_cap values (more than now), its values kept; the caller sets end and cap_end.
    ** Values inside the object are copied out, never freed. */
    static Value *array_regrow(GC *gc, ObjArray *arr, int32_t old_cap, int32_t new_cap)
    {
        gc_pause(gc);
        Value *d;
        if (!arr->data || arr_is_inline(arr))
        {
            d = (Value *)zen_alloc_owned(gc, &arr->obj, sizeof(Value) * (size_t)new_cap);
            if (arr->data) /* memcpy(dst, nullptr, 0) is UB */
                memcpy(d, arr->data, sizeof(Value) * (size_t)arr_count(arr));
        }
        else
            d = (Value *)zen_realloc(gc, arr->data, sizeof(Value) * old_cap, sizeof(Value) * new_cap);
        gc_resume(gc);
        return d;
    }

    static inline void array_ensure_cap(GC *gc, ObjArray *arr, int32_t needed)
    {
        int32_t cur_cap = arr_capacity(arr);
        if (needed <= cur_cap)
            return;
        int32_t count = arr_count(arr);
        int32_t new_cap = grow_capacity(cur_cap, needed);
        arr->data = array_regrow(gc, arr, cur_cap, new_cap);
        arr->end = arr->data + count;
        arr->cap_end = arr->data + new_cap;
    }

    void array_push_slow(GC *gc, ObjArray *arr, Value val)
    {
        int32_t count = arr_count(arr);
        int32_t old_cap = arr_capacity(arr);
        int32_t new_cap = grow_capacity(old_cap, count + 1);
        arr->data = array_regrow(gc, arr, old_cap, new_cap);
        arr->end = arr->data + count;
        arr->cap_end = arr->data + new_cap;
        *arr->end++ = val;
        if (__builtin_expect(val.type == VAL_OBJ, 0))
            gc_write_barrier(gc, (Obj *)arr, val.as.obj);
    }

    void array_set(GC *gc, ObjArray *arr, int32_t index, Value val)
    {
        if ((uint32_t)index >= (uint32_t)arr_count(arr))
            return;
        arr->data[index] = val;
        if (is_obj(val))
            gc_write_barrier(gc, (Obj *)arr, val.as.obj);
    }

    Value array_pop(ObjArray *arr)
    {
        if (arr->end == arr->data)
            return val_nil();
        return *--arr->end;
    }

    void array_insert(GC *gc, ObjArray *arr, int32_t index, Value val)
    {
        int32_t count = arr_count(arr);
        if (index < 0)
            index = 0;
        if (index > count)
            index = count;
        array_ensure_cap(gc, arr, count + 1);
        /* memmove is overlap-safe */
        if (index < count)
        {
            memmove(arr->data + index + 1, arr->data + index,
                    (size_t)(count - index) * sizeof(Value));
        }
        arr->data[index] = val;
        arr->end++;
        if (is_obj(val))
            gc_write_barrier(gc, (Obj *)arr, val.as.obj);
    }

    void array_remove(ObjArray *arr, int32_t index)
    {
        int32_t count = arr_count(arr);
        if ((uint32_t)index >= (uint32_t)count)
            return;
        int32_t remaining = count - index - 1;
        if (remaining > 0)
        {
            memmove(arr->data + index, arr->data + index + 1,
                    (size_t)remaining * sizeof(Value));
        }
        arr->end--;
    }

    void array_clear(ObjArray *arr)
    {
        arr->end = arr->data;
    }

    void array_reserve(GC *gc, ObjArray *arr, int32_t cap)
    {
        int32_t cur_cap = arr_capacity(arr);
        if (cap <= cur_cap)
            return;
        int32_t count = arr_count(arr);
        arr->data = array_regrow(gc, arr, cur_cap, cap);
        arr->end = arr->data + count;
        arr->cap_end = arr->data + cap;
    }

    /* The length is read again on each step: a user __eq__ can shrink the list. */
    int32_t array_find(ObjArray *arr, Value val)
    {
        for (int32_t i = 0; i < arr_count(arr); i++)
        {
            const Value item = arr->data[i];
            if (values_equal(item, val) || ((item.type == VAL_OBJ || val.type == VAL_OBJ) && values_deep_equal(item, val)))
                return i;
        }
        return -1;
    }

    int32_t array_find_int(ObjArray *arr, int32_t target)
    {
        const Value *data = arr->data;
        const int32_t n = arr_count(arr);
        int32_t i = 0;
        for (; i + 8 <= n; i += 8)
        {
            __builtin_prefetch(data + i + 16, 0, 1);
            if (data[i + 0].as.integer == target)
                return i + 0;
            if (data[i + 1].as.integer == target)
                return i + 1;
            if (data[i + 2].as.integer == target)
                return i + 2;
            if (data[i + 3].as.integer == target)
                return i + 3;
            if (data[i + 4].as.integer == target)
                return i + 4;
            if (data[i + 5].as.integer == target)
                return i + 5;
            if (data[i + 6].as.integer == target)
                return i + 6;
            if (data[i + 7].as.integer == target)
                return i + 7;
        }
        for (; i < n; i++)
            if (data[i].as.integer == target)
                return i;
        return -1;
    }

    bool array_contains(ObjArray *arr, Value val)
    {
        return array_find(arr, val) >= 0;
    }

    void array_reverse(ObjArray *arr)
    {
        int32_t count = arr_count(arr);
        if (count < 2)
            return;
        Value *lo = arr->data;
        Value *hi = arr->end - 1;
        while (lo + 4 <= hi)
        {
            Value t0 = lo[0];
            lo[0] = hi[0];
            hi[0] = t0;
            Value t1 = lo[1];
            lo[1] = hi[-1];
            hi[-1] = t1;
            lo += 2;
            hi -= 2;
        }
        while (lo < hi)
        {
            Value t = *lo;
            *lo = *hi;
            *hi = t;
            lo++;
            hi--;
        }
    }

    /* Introsort: insertion sort for small partitions, quicksort for large */
    static void isort_int(Value *data, int32_t n)
    {
        for (int32_t i = 1; i < n; i++)
        {
            Value key = data[i];
            int32_t j = i - 1;
            while (j >= 0 && data[j].as.integer > key.as.integer)
            {
                data[j + 1] = data[j];
                j--;
            }
            data[j + 1] = key;
        }
    }

    static void qsort_int(Value *data, int32_t lo, int32_t hi)
    {
        while (lo < hi)
        {
            if (hi - lo < 16)
            {
                isort_int(data + lo, hi - lo + 1);
                return;
            }
            /* median-of-three pivot */
            int32_t mid = lo + (hi - lo) / 2;
            if (data[mid].as.integer < data[lo].as.integer)
            {
                Value t = data[lo];
                data[lo] = data[mid];
                data[mid] = t;
            }
            if (data[hi].as.integer < data[lo].as.integer)
            {
                Value t = data[lo];
                data[lo] = data[hi];
                data[hi] = t;
            }
            if (data[mid].as.integer < data[hi].as.integer)
            {
                Value t = data[mid];
                data[mid] = data[hi];
                data[hi] = t;
            }
            int32_t pivot = data[hi].as.integer;
            int32_t i = lo - 1, j = hi;
            for (;;)
            {
                do
                {
                    i++;
                } while (data[i].as.integer < pivot);
                do
                {
                    j--;
                } while (j > lo && data[j].as.integer > pivot);
                if (i >= j)
                    break;
                Value t = data[i];
                data[i] = data[j];
                data[j] = t;
            }
            Value t = data[i];
            data[i] = data[hi];
            data[hi] = t;
            /* Recurse smaller partition, iterate larger */
            if (i - lo < hi - i)
            {
                qsort_int(data, lo, i - 1);
                lo = i + 1;
            }
            else
            {
                qsort_int(data, i + 1, hi);
                hi = i - 1;
            }
        }
    }

    void array_sort_int(ObjArray *arr)
    {
        int32_t count = arr_count(arr);
        if (count < 2)
            return;
        qsort_int(arr->data, 0, count - 1);
    }

    void array_copy(GC *gc, ObjArray *dst, ObjArray *src)
    {
        int32_t n = arr_count(src);
        array_reserve(gc, dst, n);
        if (n > 0 && src->data) /* memcpy(dst, nullptr, 0) is UB */
            memcpy(dst->data, src->data, (size_t)n * sizeof(Value));
        dst->end = dst->data + n;
    }

    void array_push_n(GC *gc, ObjArray *arr, const Value *vals, int32_t n)
    {
        if (n <= 0)
            return; /* vals may be null then (the data of an empty list) */
        int32_t count = arr_count(arr);
        int32_t new_count = count + n;
        int32_t cur_cap = arr_capacity(arr);
        if (__builtin_expect(new_count > cur_cap, 0))
        {
            int32_t new_cap = grow_capacity(cur_cap, new_count);
            arr->data = array_regrow(gc, arr, cur_cap, new_cap);
            arr->end = arr->data + count;
            arr->cap_end = arr->data + new_cap;
        }
        memcpy(arr->end, vals, (size_t)n * sizeof(Value));
        arr->end += n;
        for (int32_t i = 0; i < n; i++)
            if (__builtin_expect(vals[i].type == VAL_OBJ, 0))
                gc_write_barrier(gc, (Obj *)arr, vals[i].as.obj);
    }

    void array_append(GC *gc, ObjArray *dst, ObjArray *src)
    {
        array_push_n(gc, dst, src->data, arr_count(src));
    }

    /* =========================================================
    ** Map/Set — Chained hash table with node pool.
    ** Bucket array (int32_t[]) + flat node array.
    ** Free nodes marked with hash == 0xFFFFFFFF sentinel.
    ** Load factor ≤ 1.0 → grow when count >= bucket_count.
    ** ========================================================= */

    static ZEN_NOINLINE uint32_t string_hash_slow(ObjString *str)
    {
        return str->obj.hash = hash_string(str->chars, str->length);
    }

    static uint32_t array_key_hash(ObjArray *arr, int depth);
    static bool array_key_equal(ObjArray *a, ObjArray *b, int depth);
    static bool keys_equal_objects(Value a, Value b);

    /* The key hash of an object that is not a string. */
    static ZEN_NOINLINE uint32_t object_key_hash(Obj *o)
    {
        if (o->type == OBJ_ARRAY)
            return array_key_hash((ObjArray *)o, 0); /* a list key is a tuple: by value */
        if (o->type == OBJ_SET)
        {
            /* a set key is a frozenset: by value too, whatever the order of its members */
            const ObjSet *s = (const ObjSet *)o;
            uint32_t h = 0x9e3779b9u ^ (uint32_t)s->count;
            for (int32_t i = 0; i < s->capacity; i++)
                if (s->nodes[i].hash != 0xFFFFFFFFu)
                    h += (s->nodes[i].hash ^ (s->nodes[i].hash >> 15)) * 0x85ebca6bu;
            return h;
        }
        if (o->type == OBJ_INSTANCE)
        {
            const Value *slots = ((ObjInstance *)o)->klass->operator_slots;
            if (!is_nil(slots[kSlotHash]))
                return instance_key_hash((ObjInstance *)o); /* the class has __hash__ */
            if (!is_nil(slots[kSlotEq]))
                return 0; /* two of them can be equal, and nothing says what they share: one bucket, __eq__ decides */
        }
        uintptr_t address = (uintptr_t)o;
        if (o->type == OBJ_BOUND_METHOD) /* obj.m == obj.m, two objects: the receiver says which bucket */
        {
            const Value receiver = ((const ObjBoundMethod *)o)->receiver;
            address = receiver.type == VAL_OBJ ? (uintptr_t)receiver.as.obj : 0;
        }
        /* Equal only to itself, and the collector never moves it: its address. The low bits of the hash pick the
        ** bucket, so they come from the high half of the product, folded: the addresses are evenly spaced, and one
        ** multiplication alone leaves long chains past 100 000 objects. */
        const uint64_t p = (uint64_t)(address >> 4) * 0x9E3779B97F4A7C15ull;
        return (uint32_t)((p >> 32) ^ (p >> 44));
    }

    static inline uint32_t hash_value(Value v)
    {
        uint32_t h;
        /* Fast path for the common case (int keys) — no branch */
        if (__builtin_expect(v.type == VAL_INT, 1))
        {
            h = (uint32_t)v.as.integer * 2654435761u;
        }
        else
        {
            switch (v.type)
            {
            case VAL_NIL:
                h = 0x9e3779b9u;
                break;
            case VAL_BOOL:
                /* hash(True) == hash(1): a bool key finds the int entry */
                h = (uint32_t)(v.as.boolean ? 1 : 0) * 2654435761u;
                break;
            case VAL_INT:
                __builtin_unreachable();
            case VAL_FLOAT:
            {
                double d = v.as.number;
                /* range first: converting a double outside int64 (inf, nan, 1e300) is undefined behaviour */
                if (d >= -9223372036854775808.0 && d < 9223372036854775808.0 && d == (double)(int64_t)d)
                {
                    h = (uint32_t)(int64_t)d * 2654435761u; /* hash(1.0) == hash(1) */
                    break;
                }
                uint64_t bits;
                memcpy(&bits, &v.as.number, sizeof(bits));
                h = (uint32_t)((bits ^ (bits >> 32)) * 2654435761ULL);
                break;
            }
            case VAL_OBJ:
                if (__builtin_expect(v.as.obj->type == OBJ_STRING, 1))
                {
                    h = v.as.obj->hash;
                    if (__builtin_expect(h == 0, 0))
                        h = string_hash_slow((ObjString *)v.as.obj);
                }
                else
                    h = object_key_hash(v.as.obj);
                break;
            case VAL_VEC2:
            case VAL_VEC3:
            {
                /* Bitwise over the components. + 0.0f folds -0.0 into +0.0
                ** so vectors that compare equal hash equal. */
                uint32_t bx, by, bz;
                float fx = v.vx + 0.0f, fy = v.as.v.y + 0.0f, fz = v.as.v.z + 0.0f;
                memcpy(&bx, &fx, sizeof bx);
                memcpy(&by, &fy, sizeof by);
                memcpy(&bz, &fz, sizeof bz);
                h = (bx * 2654435761u) ^ (by * 2246822519u) ^ (bz * 3266489917u)
                    ^ (v.type == VAL_VEC3 ? 0x85ebca6bu : 0xc2b2ae35u);
                h ^= h >> 15;
                break;
            }
            default:
                h = 0;
                break;
            }
        }
        /* 0xFFFFFFFF is the free-node sentinel — never return it */
        return h + (h == 0xFFFFFFFFu);
    }

    uint32_t value_key_hash(Value v)
    {
        return hash_value(v);
    }

    /* Zen has no tuple: (x, y) is a list. As a dict key or set member a list hashes and compares by
    ** value, element by element (nested lists too), as a Python tuple does; any other object keeps
    ** identity. Mutating a list after using it as a key is the script's problem (Python forbids it).
    ** Past 32 levels (or a list that holds itself) the hash stops descending and equality says no. */
    static constexpr int kKeyMaxDepth = 32;

    static ZEN_NOINLINE uint32_t array_key_hash(ObjArray *arr, int depth)
    {
        int len = arr_count(arr);
        uint32_t h = 0x345678u ^ (uint32_t)len;
        if (depth >= kKeyMaxDepth)
            return h;
        for (int i = 0; i < len; i++)
        {
            Value e = arr->data[i];
            uint32_t eh = (e.type == VAL_OBJ && e.as.obj->type == OBJ_ARRAY)
                              ? array_key_hash((ObjArray *)e.as.obj, depth + 1)
                              : hash_value(e);
            h = (h ^ eh) * 1000003u;
            h ^= h >> 16;
        }
        return h;
    }

    /* The hash stops at kKeyMaxDepth (equal keys still hash the same); equality goes all the way down, as far as
    ** the C stack lets it: two equal tuples nested 40 deep were different keys. */
    static ZEN_NOINLINE bool array_key_equal(ObjArray *a, ObjArray *b, int depth)
    {
        int len = arr_count(a);
        if (len != arr_count(b))
            return false;
        if (depth >= 1000)
        {
            deep_compare_too_deep();
            return false;
        }
        for (int i = 0; i < len; i++)
        {
            Value x = a->data[i], y = b->data[i];
            if (values_equal(x, y))
                continue;
            if (x.type == VAL_OBJ && y.type == VAL_OBJ && x.as.obj->type == OBJ_ARRAY &&
                y.as.obj->type == OBJ_ARRAY)
            {
                if (array_key_equal((ObjArray *)x.as.obj, (ObjArray *)y.as.obj, depth + 1))
                    continue;
            }
            else if ((x.type == VAL_OBJ || y.type == VAL_OBJ) && keys_equal_objects(x, y))
                continue;
            return false;
        }
        return true;
    }

    /* Key equality for map and set: values_equal, plus lists by value. Only reached once the hashes match. */
    static bool keys_equal_objects(Value a, Value b);

    /* Two object keys: can run a user __eq__, which can change t. Then a RuntimeError is raised, the answer is -1 and
    ** the caller leaves t alone (its node and bucket pointers may be gone). */
    template <class Table>
    static ZEN_NOINLINE int node_key_objects(Table *t, Value nk, Value key)
    {
        const void *nodes = t->nodes;
        const int32_t *buckets = t->buckets;
        const int32_t count = t->count;
        const bool eq = keys_equal_objects(nk, key);
        if ((const void *)t->nodes != nodes || t->buckets != buckets || t->count != count)
        {
            table_changed_in_compare();
            return -1;
        }
        return eq ? 1 : 0;
    }

    /* Whether node idx of t holds key (hash h): 1 yes, 0 no, -1 a user __eq__ changed t (RuntimeError raised). */
    template <class Table>
    static ZEN_ALWAYS_INLINE int node_has_key(Table *t, int32_t idx, uint32_t h, Value key)
    {
        if (t->nodes[idx].hash != h)
            return 0;
        const Value nk = t->nodes[idx].key;
        if (nk.type == VAL_INT && key.type == VAL_INT)
            return nk.as.integer == key.as.integer;
        if (values_equal(nk, key))
            return 1;
        if (nk.type != VAL_OBJ || key.type != VAL_OBJ)
        {
            /* an int (or float, bool) key against an instance whose __eq__ may say they are equal */
            const Value o = nk.type == VAL_OBJ ? nk : key;
            if (o.type != VAL_OBJ || o.as.obj->type != OBJ_INSTANCE)
                return 0;
        }
        return node_key_objects(t, nk, key);
    }

    /* At least one of a, b is an object. An instance with __eq__ decides against any key (another
    ** instance, an int, a string), the stored key a first, as Python asks the stored key first. */
    static bool keys_equal_objects(Value a, Value b)
    {
        if (a.type == VAL_OBJ && b.type == VAL_OBJ && a.as.obj->type == OBJ_ARRAY && b.as.obj->type == OBJ_ARRAY)
            return array_key_equal((ObjArray *)a.as.obj, (ObjArray *)b.as.obj, 0);
        if (a.type == VAL_OBJ && b.type == VAL_OBJ && a.as.obj->type == b.as.obj->type &&
            (a.as.obj->type == OBJ_SET || a.as.obj->type == OBJ_BOUND_METHOD))
            return values_deep_equal(a, b);
        for (int k = 0; k < 2; k++)
        {
            const Value x = k ? b : a;
            if (x.type == VAL_OBJ && x.as.obj->type == OBJ_INSTANCE &&
                !is_nil(((ObjInstance *)x.as.obj)->klass->operator_slots[kSlotEq]))
                return instance_key_equal((ObjInstance *)x.as.obj, k ? a : b);
        }
        return false;
    }

    /* ===== MAP (chained hash table with node pool) ===== */

    static void map_rebuild_buckets(ObjMap *map)
    {
        int32_t mask = map->bucket_count - 1;
        memset(map->buckets, 0xFF, sizeof(int32_t) * map->bucket_count); /* -1 fill */
        for (int32_t i = 0; i < map->capacity; i++)
        {
            MapNode *n = &map->nodes[i];
            if (n->hash == 0xFFFFFFFFu)
                continue; /* free node sentinel */
            int32_t b = (int32_t)(n->hash & (uint32_t)mask);
            n->next = map->buckets[b];
            map->buckets[b] = i;
        }
    }

    /* The node and bucket arrays of dicts and sets come from the arena: a small
    ** table grows by a pop from a free list and a copy, never through malloc.
    ** Never collects (map_set holds a key and a value no root reaches yet). */
    static inline void *table_realloc(GC *gc, void *p, size_t old_bytes, size_t new_bytes)
    {
        gc->bytes_allocated += new_bytes - old_bytes;
        return arena_realloc(&gc->arena, p, old_bytes, new_bytes);
    }

    static inline void table_free(GC *gc, void *p, size_t bytes)
    {
        gc->bytes_allocated -= bytes;
        arena_free(&gc->arena, p, bytes);
    }

    static void map_grow_buckets(GC *gc, ObjMap *map)
    {
        int32_t old_bc = map->bucket_count;
        int32_t new_bc = old_bc == 0 ? 8 : old_bc * 2;
        size_t old_bytes = sizeof(int32_t) * old_bc;
        size_t new_bytes = sizeof(int32_t) * new_bc;
        map->buckets = (int32_t *)table_realloc(gc, map->buckets, old_bytes, new_bytes);
        map->bucket_count = new_bc;
        map_rebuild_buckets(map);
    }

    static void map_grow_nodes(GC *gc, ObjMap *map)
    {
        int32_t old_cap = map->capacity;
        int32_t new_cap = old_cap == 0 ? 4 : old_cap * 2;
        size_t old_bytes = sizeof(MapNode) * old_cap;
        size_t new_bytes = sizeof(MapNode) * new_cap;
        map->nodes = (MapNode *)table_realloc(gc, map->nodes, old_bytes, new_bytes);
        for (int32_t i = old_cap; i < new_cap; i++)
        {
            map->nodes[i].hash = 0xFFFFFFFFu;
            map->nodes[i].next = -1;
        }
        map->capacity = new_cap;
    }

    /* Slides the live nodes down over the deleted ones, keeping their order,
    ** and rebuilds the chains over the new indices. */
    static void map_compact_nodes(ObjMap *map)
    {
        int32_t write = 0;
        for (int32_t read = 0; read < map->free_head; read++)
        {
            if (map->nodes[read].hash == 0xFFFFFFFFu)
                continue;
            if (write != read)
                map->nodes[write] = map->nodes[read];
            write++;
        }
        for (int32_t i = write; i < map->capacity; i++)
        {
            map->nodes[i].key = val_nil();
            map->nodes[i].value = val_nil();
            map->nodes[i].hash = 0xFFFFFFFFu;
            map->nodes[i].next = -1;
        }
        map->free_head = write;
        map_rebuild_buckets(map);
    }

    /* A new key always takes the slot after the last one used, so walking
    ** the nodes in index order is insertion order, as a Python dict is. */
    static inline int32_t map_alloc_node(GC *gc, ObjMap *map)
    {
        if (__builtin_expect(map->free_head >= map->capacity, 0))
        {
            /* a loop may put a new key in the place of each old one: room for all of them first */
            if (map->capacity - map->count >= map->capacity / 4 && map->capacity > 0 && !(map->walked && map->capacity / 4 <= map->count))
                map_compact_nodes(map);
            else
                map_grow_nodes(gc, map);
        }
        return map->free_head++;
    }

    /* Room for n keys in an empty map (json.loads knows them all before it
    ** builds the dict): one allocation for the nodes and one for the buckets. */
    void map_reserve(GC *gc, ObjMap *map, int32_t n)
    {
        if (n <= map->capacity || map->count != 0)
            return;
        int32_t cap = 4;
        while (cap < n)
            cap *= 2;
        int32_t bc = cap < 8 ? 8 : cap;
        if ((n - 1) * 8 >= bc * 7) /* the load map_set keeps */
            bc *= 2;
        size_t node_bytes = sizeof(MapNode) * cap;
        map->nodes = (MapNode *)table_realloc(gc, map->nodes, sizeof(MapNode) * map->capacity, node_bytes);
        for (int32_t i = 0; i < cap; i++)
        {
            map->nodes[i].key = val_nil();
            map->nodes[i].value = val_nil();
            map->nodes[i].hash = 0xFFFFFFFFu;
            map->nodes[i].next = -1;
        }
        map->capacity = cap;
        map->free_head = 0;
        if (bc > map->bucket_count)
        {
            size_t bucket_bytes = sizeof(int32_t) * bc;
            map->buckets = (int32_t *)table_realloc(gc, map->buckets, sizeof(int32_t) * map->bucket_count, bucket_bytes);
            map->bucket_count = bc;
        }
        memset(map->buckets, 0xFF, sizeof(int32_t) * map->bucket_count);
    }

    static inline void map_free_node(ObjMap *map, int32_t idx)
    {
        map->nodes[idx].key = val_nil();
        map->nodes[idx].value = val_nil();
        map->nodes[idx].hash = 0xFFFFFFFFu; /* deleted: skipped until compaction */
        map->nodes[idx].next = -1;
    }

    bool map_set(GC *gc, ObjMap *map, Value key, Value val)
    {
        /* Ensure we have buckets */
        if (__builtin_expect(map->bucket_count == 0, 0))
        {
            map_grow_nodes(gc, map);
            map_grow_buckets(gc, map);
        }
        /* Grow buckets if load factor > 0.875 (count*8 >= bucket_count*7) */
        if (__builtin_expect(map->count * 8 >= map->bucket_count * 7, 0))
            map_grow_buckets(gc, map);

        uint32_t h = hash_value(key);
        int32_t mask = map->bucket_count - 1;
        int32_t bucket = (int32_t)(h & (uint32_t)mask);
        int32_t idx = map->buckets[bucket];

        /* Walk chain looking for existing key */
        while (idx != -1)
        {
            const int has = node_has_key(map, idx, h, key);
            if (has > 0)
            {
                MapNode *n = &map->nodes[idx];
                n->value = val;
                if (__builtin_expect(val.type == VAL_OBJ, 0))
                    gc_write_barrier(gc, (Obj *)map, val.as.obj);
                return false; /* updated existing */
            }
            if (has < 0)
                return false;
            idx = map->nodes[idx].next;
        }

        /* Not found — insert new node at head of chain */
        int32_t ni = map_alloc_node(gc, map);
        MapNode *node = &map->nodes[ni];
        node->key = key;
        node->value = val;
        node->hash = h;
        node->next = map->buckets[bucket];
        map->buckets[bucket] = ni;
        map->count++;

        if (__builtin_expect(key.type == VAL_OBJ, 0))
        {
            if (key.as.obj->type == OBJ_STRING)
                key.as.obj->flags |= OBJ_FLAG_SHARED;
            gc_write_barrier(gc, (Obj *)map, key.as.obj);
        }
        if (__builtin_expect(val.type == VAL_OBJ, 0))
            gc_write_barrier(gc, (Obj *)map, val.as.obj);
        return true; /* new entry */
    }

    Value map_get_string(ObjMap *map, ObjString *key, bool *found)
    {
        const uint32_t h = key->obj.hash;
        if (__builtin_expect(map->count == 0 || h == 0, 0))
            return map_get(map, val_obj((Obj *)key), found);
        const int32_t mask = map->bucket_count - 1;
        int32_t idx = map->buckets[(int32_t)(h & (uint32_t)mask)];
        while (idx != -1)
        {
            MapNode *n = &map->nodes[idx];
            if (n->hash == h && is_string(n->key))
            {
                const ObjString *ks = as_string(n->key);
                if (ks == key || (ks->length == key->length && memcmp(ks->chars, key->chars, (size_t)key->length) == 0))
                {
                    *found = true;
                    return n->value;
                }
            }
            idx = n->next;
        }
        *found = false;
        return val_nil();
    }

    int32_t map_find_string(const ObjMap *map, const ObjString *key)
    {
        const uint32_t h = key->obj.hash;
        if (map->count == 0 || h == 0)
            return -1;
        int32_t idx = map->buckets[(int32_t)(h & (uint32_t)(map->bucket_count - 1))];
        while (idx != -1)
        {
            const MapNode *n = &map->nodes[idx];
            if (n->hash == h && is_string(n->key))
            {
                const ObjString *ks = as_string(n->key);
                if (ks == key || (ks->length == key->length && memcmp(ks->chars, key->chars, (size_t)key->length) == 0))
                    return idx;
            }
            idx = n->next;
        }
        return -1;
    }

    double float_floordiv(double a, double b, double *mod)
    {
        double m = fmod(a, b);
        double div = (a - m) / b;
        if (m != 0.0)
        {
            if ((b < 0.0) != (m < 0.0))
            {
                m += b;
                div -= 1.0;
            }
        }
        else
            m = copysign(0.0, b);
        double floordiv;
        if (div != 0.0)
        {
            floordiv = floor(div);
            if (div - floordiv > 0.5)
                floordiv += 1.0;
        }
        else
            floordiv = copysign(0.0, a / b);
        *mod = m;
        return floordiv;
    }

    ObjString *class_field_hiding_method(ObjClass *k)
    {
        for (int32_t fi = 0; fi < k->num_fields; fi++)
        {
            ObjString *name = k->field_names[fi];
            if (!name || class_find_property(k, name)) /* a script field may stand over a native property */
                continue;
            for (ObjClass *c = k; c; c = c->parent)
            {
                bool found = false;
                if (c->methods)
                    map_get(c->methods, val_obj((Obj *)name), &found);
                if (found)
                    return name;
            }
        }
        return nullptr;
    }

    Value map_get(ObjMap *map, Value key, bool *found)
    {
        if (__builtin_expect(map->count == 0, 0))
        {
            *found = false;
            return val_nil();
        }
        uint32_t h = hash_value(key);
        int32_t mask = map->bucket_count - 1;
        int32_t idx = map->buckets[(int32_t)(h & (uint32_t)mask)];

        while (idx != -1)
        {
            const int has = node_has_key(map, idx, h, key);
            if (has > 0)
            {
                *found = true;
                return map->nodes[idx].value;
            }
            if (has < 0)
                break;
            idx = map->nodes[idx].next;
        }
        *found = false;
        return val_nil();
    }

    bool map_delete(ObjMap *map, Value key)
    {
        if (map->count == 0)
            return false;
        uint32_t h = hash_value(key);
        int32_t mask = map->bucket_count - 1;
        int32_t bucket = (int32_t)(h & (uint32_t)mask);
        int32_t idx = map->buckets[bucket];
        int32_t prev = -1;

        while (idx != -1)
        {
            const int has = node_has_key(map, idx, h, key);
            if (has > 0)
            {
                MapNode *n = &map->nodes[idx];
                /* Unlink from chain */
                if (prev == -1)
                    map->buckets[bucket] = n->next;
                else
                    map->nodes[prev].next = n->next;
                map_free_node(map, idx);
                map->count--;
                return true;
            }
            if (has < 0)
                return false;
            prev = idx;
            idx = map->nodes[idx].next;
        }
        return false;
    }

    bool map_contains(ObjMap *map, Value key)
    {
        if (map->count == 0)
            return false;
        uint32_t h = hash_value(key);
        int32_t mask = map->bucket_count - 1;
        int32_t idx = map->buckets[(int32_t)(h & (uint32_t)mask)];

        while (idx != -1)
        {
            const int has = node_has_key(map, idx, h, key);
            if (has > 0)
                return true;
            if (has < 0)
                return false;
            idx = map->nodes[idx].next;
        }
        return false;
    }

    int32_t map_count(ObjMap *map) { return map->count; }

    /* Empties the table and keeps its arrays: a `for` walking it relies on the
    ** nodes below the end it started with staying allocated (iter_steps.h). */
    void map_clear(GC *gc, ObjMap *map)
    {
        for (int32_t i = 0; i < map->capacity; i++)
        {
            map->nodes[i].key = val_nil();
            map->nodes[i].value = val_nil();
            map->nodes[i].hash = 0xFFFFFFFFu;
            map->nodes[i].next = -1;
        }
        if (map->buckets)
            memset(map->buckets, 0xFF, sizeof(int32_t) * map->bucket_count);
        map->count = 0;
        map->free_head = 0;
    }

    void map_keys(GC *gc, ObjMap *map, ObjArray *out)
    {
        for (int32_t i = 0; i < map->capacity; i++)
            if (map->nodes[i].hash != 0xFFFFFFFFu)
                array_push(gc, out, map->nodes[i].key);
    }

    void map_values(GC *gc, ObjMap *map, ObjArray *out)
    {
        for (int32_t i = 0; i < map->capacity; i++)
            if (map->nodes[i].hash != 0xFFFFFFFFu)
                array_push(gc, out, map->nodes[i].value);
    }

    /* ===== SET (chained hash table with node pool) ===== */

    ObjSet *new_set(GC *gc)
    {
        ObjSet *s = (ObjSet *)alloc_obj(gc, sizeof(ObjSet), OBJ_SET);
        s->count = 0;
        s->capacity = 0;
        s->bucket_count = 0;
        s->free_head = -1;
        s->buckets = nullptr;
        s->nodes = nullptr;
        return s;
    }

    static void set_rebuild_buckets(ObjSet *set)
    {
        int32_t mask = set->bucket_count - 1;
        memset(set->buckets, 0xFF, sizeof(int32_t) * set->bucket_count);
        for (int32_t i = 0; i < set->capacity; i++)
        {
            SetNode *n = &set->nodes[i];
            if (n->hash == 0xFFFFFFFFu)
                continue;
            int32_t b = (int32_t)(n->hash & (uint32_t)mask);
            n->next = set->buckets[b];
            set->buckets[b] = i;
        }
    }

    static void set_grow_buckets(GC *gc, ObjSet *set)
    {
        int32_t old_bc = set->bucket_count;
        int32_t new_bc = old_bc == 0 ? 8 : old_bc * 2;
        size_t old_bytes = sizeof(int32_t) * old_bc;
        size_t new_bytes = sizeof(int32_t) * new_bc;
        set->buckets = (int32_t *)table_realloc(gc, set->buckets, old_bytes, new_bytes);
        set->bucket_count = new_bc;
        set_rebuild_buckets(set);
    }

    static void set_grow_nodes(GC *gc, ObjSet *set)
    {
        int32_t old_cap = set->capacity;
        int32_t new_cap = old_cap == 0 ? 4 : old_cap * 2;
        size_t old_bytes = sizeof(SetNode) * old_cap;
        size_t new_bytes = sizeof(SetNode) * new_cap;
        set->nodes = (SetNode *)table_realloc(gc, set->nodes, old_bytes, new_bytes);

        for (int32_t i = old_cap; i < new_cap; i++)
        {
            set->nodes[i].hash = 0xFFFFFFFFu;
            set->nodes[i].next = (i + 1 < new_cap) ? i + 1 : set->free_head;
        }
        set->free_head = old_cap;
        set->capacity = new_cap;
    }

    static inline int32_t set_alloc_node(GC *gc, ObjSet *set)
    {
        if (__builtin_expect(set->free_head == -1, 0))
            set_grow_nodes(gc, set);
        int32_t idx = set->free_head;
        set->free_head = set->nodes[idx].next;
        return idx;
    }

    static inline void set_free_node(ObjSet *set, int32_t idx)
    {
        set->nodes[idx].key = val_nil();
        set->nodes[idx].hash = 0xFFFFFFFFu;
        set->nodes[idx].next = set->free_head;
        set->free_head = idx;
    }

    bool set_add(GC *gc, ObjSet *set, Value key)
    {
        if (__builtin_expect(set->bucket_count == 0, 0))
        {
            set_grow_nodes(gc, set);
            set_grow_buckets(gc, set);
        }
        /* Grow buckets if load factor > 0.875 */
        if (__builtin_expect(set->count * 8 >= set->bucket_count * 7, 0))
            set_grow_buckets(gc, set);

        uint32_t h = hash_value(key);
        int32_t mask = set->bucket_count - 1;
        int32_t bucket = (int32_t)(h & (uint32_t)mask);
        int32_t idx = set->buckets[bucket];

        while (idx != -1)
        {
            if (node_has_key(set, idx, h, key) != 0)
                return false; /* already exists */
            idx = set->nodes[idx].next;
        }

        int32_t ni = set_alloc_node(gc, set);
        SetNode *node = &set->nodes[ni];
        node->key = key;
        node->hash = h;
        node->next = set->buckets[bucket];
        set->buckets[bucket] = ni;
        set->count++;

        if (__builtin_expect(key.type == VAL_OBJ, 0))
        {
            if (key.as.obj->type == OBJ_STRING)
                key.as.obj->flags |= OBJ_FLAG_SHARED;
            gc_write_barrier(gc, (Obj *)set, key.as.obj);
        }
        return true;
    }

    bool set_contains(ObjSet *set, Value key)
    {
        if (__builtin_expect(set->count == 0, 0))
            return false;
        uint32_t h = hash_value(key);
        int32_t mask = set->bucket_count - 1;
        int32_t idx = set->buckets[(int32_t)(h & (uint32_t)mask)];

        while (idx != -1)
        {
            const int has = node_has_key(set, idx, h, key);
            if (has > 0)
                return true;
            if (has < 0)
                return false;
            idx = set->nodes[idx].next;
        }
        return false;
    }

    bool set_remove(ObjSet *set, Value key)
    {
        if (set->count == 0)
            return false;
        uint32_t h = hash_value(key);
        int32_t mask = set->bucket_count - 1;
        int32_t bucket = (int32_t)(h & (uint32_t)mask);
        int32_t idx = set->buckets[bucket];
        int32_t prev = -1;

        while (idx != -1)
        {
            const int has = node_has_key(set, idx, h, key);
            if (has > 0)
            {
                SetNode *n = &set->nodes[idx];
                if (prev == -1)
                    set->buckets[bucket] = n->next;
                else
                    set->nodes[prev].next = n->next;
                set_free_node(set, idx);
                set->count--;
                return true;
            }
            if (has < 0)
                return false;
            prev = idx;
            idx = set->nodes[idx].next;
        }
        return false;
    }

    /* as map_clear: the arrays stay, every node goes back to the free list */
    void set_clear(GC *gc, ObjSet *set)
    {
        for (int32_t i = 0; i < set->capacity; i++)
        {
            set->nodes[i].key = val_nil();
            set->nodes[i].hash = 0xFFFFFFFFu;
            set->nodes[i].next = (i + 1 < set->capacity) ? i + 1 : -1;
        }
        if (set->buckets)
            memset(set->buckets, 0xFF, sizeof(int32_t) * set->bucket_count);
        set->count = 0;
        set->free_head = set->capacity > 0 ? 0 : -1;
    }

    int32_t set_count(ObjSet *set) { return set->count; }

    /* =========================================================
    ** ObjBuffer — Typed buffer operations
    ** ========================================================= */

    ObjBuffer *new_buffer(GC *gc, BufferType btype, int32_t count)
    {
        ObjBuffer *buf = (ObjBuffer *)alloc_obj(gc, sizeof(ObjBuffer), OBJ_BUFFER);
        buf->btype = btype;
        buf->count = count;
        buf->capacity = count;
        buf->data = nullptr;
        int elem_sz = buffer_elem_size[btype];
        size_t bytes = (size_t)count * elem_sz;
        buf->data = (uint8_t *)zen_alloc_now(gc, bytes);
        if (bytes > 0)
            memset(buf->data, 0, bytes);
        return buf;
    }

    void buffer_set(ObjBuffer *buf, int32_t index, double val)
    {
        uint8_t *p = buf->data + (size_t)index * buffer_elem_size[buf->btype];
        auto wrap_unsigned = [](double v, double mod) -> uint64_t
        {
            if (!zen_isfinite(v))
                return 0;
            double wrapped = fmod(trunc(v), mod);
            if (wrapped < 0)
                wrapped += mod;
            return (uint64_t)wrapped;
        };
        auto wrap_signed = [&](double v, int bits) -> int64_t
        {
            double mod = ldexp(1.0, bits);
            uint64_t wrapped = wrap_unsigned(v, mod);
            uint64_t sign_bit = (uint64_t)1 << (bits - 1);
            if (wrapped >= sign_bit)
                return (int64_t)wrapped - (int64_t)((uint64_t)1 << bits);
            return (int64_t)wrapped;
        };
        switch (buf->btype)
        {
        case BUF_INT8:
            *(int8_t *)p = (int8_t)wrap_signed(val, 8);
            break;
        case BUF_INT16:
            *(int16_t *)p = (int16_t)wrap_signed(val, 16);
            break;
        case BUF_INT32:
            *(int32_t *)p = (int32_t)wrap_signed(val, 32);
            break;
        case BUF_UINT8:
            *(uint8_t *)p = (uint8_t)wrap_unsigned(val, 256.0);
            break;
        case BUF_UINT16:
            *(uint16_t *)p = (uint16_t)wrap_unsigned(val, 65536.0);
            break;
        case BUF_UINT32:
            *(uint32_t *)p = (uint32_t)wrap_unsigned(val, 4294967296.0);
            break;
        case BUF_FLOAT32:
            *(float *)p = (float)val;
            break;
        case BUF_FLOAT64:
            *(double *)p = val;
            break;
        }
    }

    double buffer_get(ObjBuffer *buf, int32_t index)
    {
        uint8_t *p = buf->data + (size_t)index * buffer_elem_size[buf->btype];
        switch (buf->btype)
        {
        case BUF_INT8:
            return (double)*(int8_t *)p;
        case BUF_INT16:
            return (double)*(int16_t *)p;
        case BUF_INT32:
            return (double)*(int32_t *)p;
        case BUF_UINT8:
            return (double)*(uint8_t *)p;
        case BUF_UINT16:
            return (double)*(uint16_t *)p;
        case BUF_UINT32:
            return (double)*(uint32_t *)p;
        case BUF_FLOAT32:
            return (double)*(float *)p;
        case BUF_FLOAT64:
            return *(double *)p;
        }
        return 0.0;
    }

    void buffer_fill(ObjBuffer *buf, double val)
    {
        for (int32_t i = 0; i < buf->count; i++)
            buffer_set(buf, i, val);
    }

    ObjClass *new_class(GC *gc, ObjString *name, ObjClass *parent)
    {
        ObjClass *cls = (ObjClass *)alloc_obj(gc, sizeof(ObjClass), OBJ_CLASS);
        cls->name = name;
        cls->parent = parent;
        cls->methods = nullptr; /* init before new_map to survive stress GC */
        cls->num_fields = 0;
        cls->field_names = nullptr;
        cls->field_defaults = nullptr;
        cls->num_field_defaults = 0;
        cls->cpp_type_id = 0;
        cls->vtable = nullptr;
        cls->vtable_size = 0;
        cls->vtable_used = nullptr;
        cls->doc = nullptr;
        cls->shared = nullptr;
        cls->vtable_used_count = 0;
        cls->vtable_used_cap = 0;
        for (int i = 0; i < kOperatorSlotCount; i++)
            cls->operator_slots[i] = val_nil();
        cls->native_ctor = nullptr;
        cls->native_dtor = nullptr;
        cls->props = nullptr;
        cls->num_props = 0;
        cls->persistent = parent ? parent->persistent : false;
        cls->constructable = true;
        cls->sealed = false;
        cls->stands_for = parent ? parent->stands_for : (uint8_t)STANDS_FOR_NONE;
        cls->first_dynamic_field = INT32_MAX;
        /* Allocate methods map AFTER all fields are safe for GC traversal */
        cls->methods = new_map(gc);
        return cls;
    }

    void class_vtable_grow(GC *gc, ObjClass *k, int32_t size)
    {
        if (size <= k->vtable_size)
            return;
        Value *vt = (Value *)zen_alloc_now(gc, sizeof(Value) * (size_t)size);
        for (int32_t i = 0; i < k->vtable_size; i++)
            vt[i] = k->vtable[i];
        for (int32_t i = k->vtable_size; i < size; i++)
            vt[i] = val_nil();
        if (k->vtable)
            zen_free(gc, k->vtable, sizeof(Value) * (size_t)k->vtable_size);
        k->vtable = vt;
        k->vtable_size = size;
    }

    void class_vtable_set(GC *gc, ObjClass *k, int32_t slot, Value v)
    {
        class_vtable_grow(gc, k, slot + 1);
        /* every non-nil slot is in vtable_used already */
        if (is_nil(k->vtable[slot]) && !is_nil(v))
        {
            if (k->vtable_used_count == k->vtable_used_cap)
            {
                const int32_t cap = k->vtable_used_cap < 8 ? 8 : k->vtable_used_cap * 2;
                int32_t *used = (int32_t *)zen_alloc_now(gc, sizeof(int32_t) * (size_t)cap);
                for (int32_t i = 0; i < k->vtable_used_count; i++)
                    used[i] = k->vtable_used[i];
                if (k->vtable_used)
                    zen_free(gc, k->vtable_used, sizeof(int32_t) * (size_t)k->vtable_used_cap);
                k->vtable_used = used;
                k->vtable_used_cap = cap;
            }
            k->vtable_used[k->vtable_used_count++] = slot;
        }
        k->vtable[slot] = v;
    }

    void class_vtable_inherit(GC *gc, ObjClass *k, ObjClass *p)
    {
        class_vtable_grow(gc, k, p->vtable_size);
        for (int32_t i = 0; i < p->vtable_used_count; i++)
        {
            const int32_t slot = p->vtable_used[i];
            if (is_nil(k->vtable[slot]))
                class_vtable_set(gc, k, slot, p->vtable[slot]);
        }
    }

    ObjInstance *new_instance(GC *gc, ObjClass *klass)
    {
        ObjInstance *inst;
        int nf = klass->num_fields;
        const size_t total_size = sizeof(ObjInstance) + sizeof(Value) * (size_t)nf;
        if (klass->persistent)
        {
            /* Persistent: arena alloc sem trigger GC, NUNCA entra na lista do GC.
            ** C++ é dono da memória. Chama vm.destroy_instance() para libertar. */
            inst = (ObjInstance *)zen_alloc_now(gc, total_size);
            inst->obj.type = OBJ_INSTANCE;
            inst->obj.color = gc->born_val;
            inst->obj.interned = 0;
            inst->obj.flags = 0;
            inst->obj.hash = 0;
        }
        else
        {
            /* One allocation, header and fields together; alloc_obj never
            ** collects, so nothing here needs the GC paused. */
            inst = (ObjInstance *)alloc_obj(gc, total_size, OBJ_INSTANCE);
            for (const ObjClass *k = klass; k; k = k->parent)
                if (__builtin_expect(k->native_dtor != nullptr, 0))
                {
                    obj_owns(&inst->obj);
                    break;
                }
        }

        inst->klass = klass;
        inst->native_data = nullptr;
        inst->borrowed = false;
        inst->num_fields = nf;
        inst->inline_field_count = nf;
        /* A zero-field instance still starts in the inline state: if a
        ** runtime field is later added, it must allocate a detached buffer
        ** rather than attempt to realloc a null/non-owned pointer. */
        inst->fields_inline = true;
        inst->fields = nullptr;
        if (nf > 0)
        {
            Value *const fields = (Value *)(inst + 1);
            inst->fields = fields;
            /* A field the class body gave a value starts on that value (None
            ** included). This is what makes "class A:" with "speed = 5.0"
            ** work without a constructor, and it runs before __init__ so a
            ** constructor can still overwrite whatever it wants. The rest are
            ** undefined until assigned: reading one is an AttributeError (bug 134). */
            const Value *const defaults = klass->field_defaults;
            const int nd = !defaults ? 0 : klass->num_field_defaults < nf ? klass->num_field_defaults : nf;
            int i = 0;
            for (; i < nd; i++)
                fields[i] = is_unset_default(defaults[i]) ? val_missing_field() : defaults[i];
            for (; i < nf; i++)
                fields[i] = val_missing_field();
        }
        else
        {
            inst->fields = nullptr;
        }
        return inst;
    }

    ObjRange *new_range(GC *gc, int64_t start, int64_t stop, int64_t step)
    {
        ObjRange *r = (ObjRange *)alloc_obj(gc, sizeof(ObjRange), OBJ_RANGE);
        r->start = start;
        r->stop = stop;
        r->step = step;
        return r;
    }

    ObjBoundMethod *new_bound_method(GC *gc, Value receiver, Value method)
    {
        ObjBoundMethod *bm = (ObjBoundMethod *)alloc_obj(gc, sizeof(ObjBoundMethod), OBJ_BOUND_METHOD);
        bm->receiver = receiver;
        bm->method = method;
        return bm;
    }

    /* Destroy a persistent instance — C++ owns lifetime, calls this explicitly */
    void destroy_instance(GC *gc, ObjInstance *inst)
    {
        if (!inst)
            return;
        /* Call native destructor — walk parent chain. A borrowed instance
        ** (VM::make_instance_borrowed) points at host-owned memory: no dtor. */
        if (inst->native_data && !inst->borrowed)
        {
            ObjClass *dtor_src = inst->klass;
            while (dtor_src && !dtor_src->native_dtor)
                dtor_src = dtor_src->parent;
            if (dtor_src && dtor_src->native_dtor)
            {
                dtor_src->native_dtor((VM *)gc->owner, inst->native_data);
                inst->native_data = nullptr;
            }
        }
        /* Detached dynamic fields have their own allocation. Inline fields
        ** live in the block released just below. */
        if (inst->fields && !inst->fields_inline)
        {
            zen_free(gc, inst->fields, sizeof(Value) * inst->num_fields);
        }
        /* Free the instance itself back to arena */
        zen_free(gc, inst, sizeof(ObjInstance) + sizeof(Value) * inst->inline_field_count);
    }

    /* =========================================================
    ** GC — Tri-color Mark & Sweep
    ** ========================================================= */

    void gc_mark_obj(GC *gc, Obj *obj)
    {
        if (obj == nullptr)
            return;
        if (obj->color != gc->white_val)
            return; /* já visitado */

        obj->color = GC_GRAY;

        /* Adiciona ao gray list */
        if (gc->gray_count >= gc->gray_capacity)
        {
            gc->gray_capacity = gc->gray_capacity < 8 ? 8 : gc->gray_capacity * 2;
            gc->gray_list = (Obj **)checked(realloc(gc->gray_list, sizeof(Obj *) * gc->gray_capacity),
                                            sizeof(Obj *) * gc->gray_capacity);
        }
        gc->gray_list[gc->gray_count++] = obj;
    }

    void gc_mark_value(GC *gc, Value v)
    {
        if (is_obj(v))
            gc_mark_obj(gc, v.as.obj);
    }

    /* Processa um objecto gray → marca os filhos, torna-o black */
    static void gc_blacken(GC *gc, Obj *obj)
    {
        obj->color = gc->black_val;
        if (obj->flags & OBJ_FLAG_PAGED)
            obj_page_set(obj_page_of(obj)->mark, obj);

        switch (obj->type)
        {
        case OBJ_STRING:
            /* strings não têm referências filhas */
            break;

        case OBJ_FUNC:
        {
            ObjFunc *fn = (ObjFunc *)obj;
            gc_mark_obj(gc, (Obj *)fn->name);
            gc_mark_obj(gc, (Obj *)fn->source);
            for (int i = 0; i < fn->const_count; i++)
                gc_mark_value(gc, fn->constants[i]);
            for (int i = 0; i < fn->default_count; i++)
                gc_mark_value(gc, fn->defaults[i]);
            for (int i = 0; i < fn->locvar_count; i++)
                gc_mark_obj(gc, (Obj *)fn->locvars[i].name);
            for (int i = 0; i < fn->param_name_count; i++)
                gc_mark_obj(gc, (Obj *)fn->param_names[i]);
            break;
        }

        case OBJ_NATIVE:
        {
            ObjNative *nat = (ObjNative *)obj;
            gc_mark_obj(gc, (Obj *)nat->name);
            break;
        }

        case OBJ_ARRAY:
        {
            ObjArray *arr = (ObjArray *)obj;
            int32_t n = arr_count(arr);
            for (int i = 0; i < n; i++)
                gc_mark_value(gc, arr->data[i]);
            break;
        }

        case OBJ_MAP:
        {
            ObjMap *map = (ObjMap *)obj;
            /* nodes from free_head on were never used since the last
            ** compaction or clear: their keys and values are nil */
            for (int i = 0; i < map->free_head; i++)
            {
                if (map->nodes[i].hash != 0xFFFFFFFFu)
                {
                    gc_mark_value(gc, map->nodes[i].key);
                    gc_mark_value(gc, map->nodes[i].value);
                }
            }
            if (map->slots)
                gc_mark_obj(gc, (Obj *)map->slots);
            break;
        }

        case OBJ_SET:
        {
            ObjSet *set = (ObjSet *)obj;
            for (int i = 0; i < set->capacity; i++)
            {
                if (set->nodes[i].hash != 0xFFFFFFFFu)
                    gc_mark_value(gc, set->nodes[i].key);
            }
            break;
        }

        case OBJ_BUFFER:
            /* No GC references in raw byte data */
            break;

        case OBJ_STRUCT_DEF:
        {
            ObjStructDef *def = (ObjStructDef *)obj;
            gc_mark_obj(gc, (Obj *)def->name);
            for (int32_t i = 0; i < def->num_fields; i++)
                gc_mark_obj(gc, (Obj *)def->field_names[i]);
            break;
        }

        case OBJ_STRUCT:
        {
            ObjStruct *s = (ObjStruct *)obj;
            gc_mark_obj(gc, (Obj *)s->def);
            for (int32_t i = 0; i < s->def->num_fields; i++)
                gc_mark_value(gc, s->fields[i]);
            break;
        }

        case OBJ_NATIVE_STRUCT_DEF:
        {
            NativeStructDef *def = (NativeStructDef *)obj;
            gc_mark_obj(gc, (Obj *)def->name);
            for (int16_t i = 0; i < def->num_fields; i++)
                gc_mark_obj(gc, (Obj *)def->fields[i].name);
            break;
        }

        case OBJ_NATIVE_STRUCT:
        {
            ObjNativeStruct *ns = (ObjNativeStruct *)obj;
            gc_mark_obj(gc, (Obj *)ns->def);
            break;
        }

        case OBJ_CLASS:
        {
            ObjClass *cls = (ObjClass *)obj;
            gc_mark_obj(gc, (Obj *)cls->name);
            gc_mark_obj(gc, (Obj *)cls->parent);
            if (cls->doc) gc_mark_obj(gc, (Obj *)cls->doc);
            if (cls->shared) gc_mark_obj(gc, (Obj *)cls->shared);
            if (cls->methods) gc_mark_obj(gc, (Obj *)cls->methods);
            /* Field names are interned strings compared by pointer in
            ** OP_GETFIELD/OP_SETFIELD. A class built from C++ (ClassBuilder)
            ** is their only holder, so without this they are swept and the
            ** pointer compare fails against a freshly interned name. */
            for (int32_t i = 0; i < cls->num_fields; i++)
                if (cls->field_names[i])
                    gc_mark_obj(gc, (Obj *)cls->field_names[i]);
            /* A class body default can be a string, and the class is its
            ** only holder until an instance copies it. */
            if (cls->field_defaults)
                for (int32_t i = 0; i < cls->num_field_defaults; i++)
                    gc_mark_value(gc, cls->field_defaults[i]);
            for (int32_t i = 0; i < cls->vtable_used_count; i++)
            {
                const Value v = cls->vtable[cls->vtable_used[i]];
                if (v.type == VAL_OBJ)
                    gc_mark_obj(gc, v.as.obj);
            }
            for (int32_t i = 0; i < kOperatorSlotCount; i++)
                if (cls->operator_slots[i].type == VAL_OBJ)
                    gc_mark_obj(gc, cls->operator_slots[i].as.obj);
            /* Native properties: interned names (compared by pointer) and the
            ** getter/setter natives are held only by the class. */
            for (int32_t i = 0; i < cls->num_props; i++)
            {
                gc_mark_obj(gc, (Obj *)cls->props[i].name);
                gc_mark_obj(gc, (Obj *)cls->props[i].getter);
                if (cls->props[i].setter)
                    gc_mark_obj(gc, (Obj *)cls->props[i].setter);
            }
            break;
        }

        case OBJ_INSTANCE:
        {
            ObjInstance *inst = (ObjInstance *)obj;
            gc_mark_obj(gc, (Obj *)inst->klass);
            int nf = inst->num_fields;
            for (int i = 0; i < nf; i++)
                gc_mark_value(gc, inst->fields[i]);
            break;
        }

        case OBJ_CLOSURE:
        {
            ObjClosure *cl = (ObjClosure *)obj;
            gc_mark_obj(gc, (Obj *)cl->func);
            for (int i = 0; i < cl->upvalue_count; i++)
                gc_mark_obj(gc, (Obj *)cl->upvalues[i]);
            if (cl->obj.flags & OBJ_FLAG_ATTRS)
                gc_mark_obj(gc, (Obj *)gc->func_attrs[cl->attrs].map);
            break;
        }

        case OBJ_UPVALUE:
        {
            ObjUpvalue *uv = (ObjUpvalue *)obj;
            gc_mark_value(gc, uv->closed);
            break;
        }

        case OBJ_FIBER:
        {
            ObjFiber *fiber = (ObjFiber *)obj;
            /* Mark stack values. stack_top is the top of the CURRENT frame
            ** (plus any native roots), which can sit below the top of a
            ** shallower frame: a callee whose window starts inside its
            ** caller's and is smaller leaves the caller's upper registers
            ** above stack_top while it runs. Those registers still hold
            ** (dead) Values; if they were skipped here their objects would
            ** be freed, and once the callee returned and stack_top rose back
            ** over them the next collection would mark a dangling pointer.
            ** So scan up to the highest frame window. Every slot in a live
            ** frame's window is initialised (cleared on entry), so this only
            ** keeps a few dead temporaries alive a little longer. */
            Value *scan_end = fiber->stack_top;
            for (int i = 0; i < fiber->frame_count; i++)
            {
                const CallFrame &f = fiber->frames[i];
                if (!f.func)
                    continue;
                Value *ftop = f.base + f.func->num_regs;
                if (ftop > scan_end && ftop <= fiber->stack_end)
                    scan_end = ftop;
            }
            for (Value *v = fiber->stack; v < scan_end; v++)
                gc_mark_value(gc, *v);
            /* Mark call frame closures */
            for (int i = 0; i < fiber->frame_count; i++)
            {
                if (fiber->frames[i].closure)
                    gc_mark_obj(gc, (Obj *)fiber->frames[i].closure);
            }
            /* Mark open upvalues */
            ObjUpvalue *uv = fiber->open_upvalues;
            while (uv)
            {
                gc_mark_obj(gc, (Obj *)uv);
                uv = uv->next;
            }
            /* Mark caller fiber */
            if (fiber->caller)
                gc_mark_obj(gc, (Obj *)fiber->caller);
            /* Mark error string */
            if (fiber->error)
                gc_mark_obj(gc, (Obj *)fiber->error);
            break;
        }

        case OBJ_RANGE:
            /* ObjRange has no GC references (plain integers) */
            break;

        case OBJ_BOUND_METHOD:
        {
            ObjBoundMethod *bm = (ObjBoundMethod *)obj;
            gc_mark_value(gc, bm->receiver);
            gc_mark_value(gc, bm->method);
            break;
        }
        }
    }

    /* Trace: processa todos os grays */
    static void gc_trace_refs(GC *gc)
    {
        while (gc->gray_count > 0)
        {
            Obj *obj = gc->gray_list[--gc->gray_count];
            gc_blacken(gc, obj);
        }
    }

    /* Calcula tamanho de um objecto para desalocar */
    /* Frees what an object owns (not its block) */
    static void free_obj_contents(GC *gc, Obj *obj)
    {
        switch (obj->type)
        {
        case OBJ_STRING:
            /* nada extra — chars[] está inline */
            break;
        case OBJ_FUNC:
        {
            ObjFunc *fn = (ObjFunc *)obj;
            if (fn->code)
                zen_free(gc, fn->code, sizeof(Instruction) * fn->code_count);
            if (fn->lines)
                zen_free(gc, fn->lines, sizeof(int32_t) * fn->code_count);
            if (fn->constants)
                zen_free(gc, fn->constants, sizeof(Value) * fn->const_count);
            if (fn->upval_descs)
                zen_free(gc, fn->upval_descs, sizeof(UpvalDesc) * fn->upvalue_count);
            if (fn->defaults)
                zen_free(gc, fn->defaults, sizeof(Value) * fn->default_count);
            if (fn->locvars)
                zen_free(gc, fn->locvars, sizeof(LocVar) * fn->locvar_count);
            if (fn->param_names)
                zen_free(gc, fn->param_names, sizeof(ObjString *) * fn->param_name_count);
            if (fn->handlers)
                zen_free(gc, fn->handlers, sizeof(ExcHandler) * fn->handler_count);
            break;
        }
        case OBJ_NATIVE:
            break;
        case OBJ_ARRAY:
        {
            ObjArray *arr = (ObjArray *)obj;
            if (arr->data && !arr_is_inline(arr))
                zen_free(gc, arr->data, sizeof(Value) * arr_capacity(arr));
            break;
        }
        case OBJ_MAP:
        {
            ObjMap *map = (ObjMap *)obj;
            if (map->buckets)
                table_free(gc, map->buckets, sizeof(int32_t) * map->bucket_count);
            if (map->nodes)
                table_free(gc, map->nodes, sizeof(MapNode) * map->capacity);
            break;
        }
        case OBJ_SET:
        {
            ObjSet *set = (ObjSet *)obj;
            if (set->buckets)
                table_free(gc, set->buckets, sizeof(int32_t) * set->bucket_count);
            if (set->nodes)
                table_free(gc, set->nodes, sizeof(SetNode) * set->capacity);
            break;
        }
        case OBJ_BUFFER:
        {
            ObjBuffer *buf = (ObjBuffer *)obj;
            if (buf->data)
                zen_free(gc, buf->data, (size_t)buf->capacity * buffer_elem_size[buf->btype]);
            break;
        }
        case OBJ_STRUCT_DEF:
        {
            ObjStructDef *def = (ObjStructDef *)obj;
            if (def->field_names)
                zen_free(gc, def->field_names, sizeof(ObjString *) * def->num_fields);
            break;
        }
        case OBJ_STRUCT:
        {
            ObjStruct *s = (ObjStruct *)obj;
            if (s->fields)
                zen_free(gc, s->fields, sizeof(Value) * s->def->num_fields);
            break;
        }
        case OBJ_NATIVE_STRUCT_DEF:
        {
            NativeStructDef *def = (NativeStructDef *)obj;
            if (def->fields)
                zen_free(gc, def->fields, sizeof(NativeFieldDef) * def->num_fields);
            break;
        }
        case OBJ_NATIVE_STRUCT:
        {
            ObjNativeStruct *ns = (ObjNativeStruct *)obj;
            if (ns->def->dtor)
                ns->def->dtor((VM *)gc->owner, ns->data);
            if (ns->data)
                zen_free(gc, ns->data, ns->def->struct_size);
            break;
        }
        case OBJ_CLASS:
        {
            ObjClass *cls = (ObjClass *)obj;
            if (cls->field_names)
                zen_free(gc, cls->field_names, sizeof(ObjString *) * cls->num_fields);
            if (cls->field_defaults)
                zen_free(gc, cls->field_defaults, sizeof(Value) * cls->num_field_defaults);
            if (cls->vtable)
                zen_free(gc, cls->vtable, sizeof(Value) * cls->vtable_size);
            if (cls->vtable_used)
                zen_free(gc, cls->vtable_used, sizeof(int32_t) * (size_t)cls->vtable_used_cap);
            if (cls->props)
                zen_free(gc, cls->props, sizeof(NativeProperty) * cls->num_props);
            break;
        }
        case OBJ_INSTANCE:
        {
            ObjInstance *inst = (ObjInstance *)obj;
            /* Call native destructor — walk parent chain to find dtor.
            ** Borrowed instances never run it: the host owns the pointee. */
            if (inst->native_data && !inst->borrowed)
            {
                ObjClass *dtor_src = inst->klass;
                while (dtor_src && !dtor_src->native_dtor)
                    dtor_src = dtor_src->parent;
                if (dtor_src && dtor_src->native_dtor)
                {
                    gc->in_destructor++;
                    dtor_src->native_dtor((VM *)gc->owner, inst->native_data);
                    gc->in_destructor--;
                    inst->native_data = nullptr;
                }
            }
            if (inst->fields && !inst->fields_inline)
                zen_free(gc, inst->fields, sizeof(Value) * inst->num_fields);
            break;
        }
        case OBJ_RANGE:
            /* No extra allocations to free */
            break;
        case OBJ_BOUND_METHOD:
            /* receiver/method are plain Values — nothing owned */
            break;
        case OBJ_CLOSURE:
        {
            ObjClosure *cl = (ObjClosure *)obj;
            if (cl->upvalues)
                zen_free(gc, cl->upvalues, sizeof(ObjUpvalue *) * cl->upvalue_count);
            if (cl->obj.flags & OBJ_FLAG_ATTRS)
            {
                gc->func_attrs[cl->attrs] = {nullptr, gc->func_attrs_free};
                gc->func_attrs_free = cl->attrs + 1;
            }
            break;
        }
        case OBJ_UPVALUE:
            /* No extra allocs — closed value is inline */
            break;
        case OBJ_FIBER:
        {
            ObjFiber *fiber = (ObjFiber *)obj;
            if (fiber->stack)
                zen_free(gc, fiber->stack, sizeof(Value) * fiber->stack_capacity);
            if (fiber->frames)
                zen_free(gc, fiber->frames, sizeof(CallFrame) * fiber->frame_capacity);
            break;
        }
        }
    }

#ifdef ZEN_DEBUG_STRESS_GC
    /* What the `owns` bit of a page must say; an object that owns memory without it would leak. */
    static bool obj_owns_memory(const Obj *o)
    {
        switch (o->type)
        {
        case OBJ_STRING:
            return o->interned;
        case OBJ_NATIVE:
        case OBJ_RANGE:
        case OBJ_BOUND_METHOD:
        case OBJ_UPVALUE:
            return false;
        case OBJ_INSTANCE:
        {
            const ObjInstance *inst = (const ObjInstance *)o;
            return inst->fields && !inst->fields_inline;
        }
        case OBJ_CLOSURE:
            return ((const ObjClosure *)o)->upvalues != nullptr || (o->flags & OBJ_FLAG_ATTRS);
        case OBJ_ARRAY:
        {
            const ObjArray *arr = (const ObjArray *)o;
            return arr->data && !arr_is_inline(arr);
        }
        default:
            return true;
        }
    }
#endif

    /* Takes a dead string out of the intern table (linear probing): the entries after it in its cluster move back
    ** into the gap when their home slot allows, so no tombstone is left and lookups stay short. The sweep visits each
    ** dead string anyway; the live ones are not touched (the table used to be rebuilt at every collection). */
    static void intern_table_remove(GC *gc, ObjString *s)
    {
        const uint32_t mask = (uint32_t)(gc->string_capacity - 1);
        uint32_t i = s->obj.hash & mask;
        while (gc->strings[i] != s)
        {
            if (gc->strings[i] == nullptr)
                return;
            i = (i + 1) & mask;
        }
        gc->string_count--;
        for (uint32_t j = (i + 1) & mask; gc->strings[j] != nullptr; j = (j + 1) & mask)
        {
            const uint32_t home = gc->strings[j]->obj.hash & mask;
            /* the entry at j may fill the gap at i unless its home lies cyclically in (i, j] */
            const bool stays = i <= j ? (home > i && home <= j) : (home > i || home <= j);
            if (!stays)
            {
                gc->strings[i] = gc->strings[j];
                i = j;
            }
        }
        gc->strings[i] = nullptr;
    }

#ifdef ZEN_DEBUG_STRESS_GC
    /* A vtable slot written past class_vtable_set is not in vtable_used and would be swept while the class lives. */
    static void gc_check_vtables(GC *gc)
    {
        gc_for_each_obj(gc, [](Obj *o, void *ud) {
            GC *gc = (GC *)ud;
            if (o->type != OBJ_CLASS || o->color == gc->white_val)
                return;
            const ObjClass *k = (const ObjClass *)o;
            for (int32_t i = 0; i < k->vtable_size; i++)
            {
                const Value v = k->vtable[i];
                if (v.type == VAL_OBJ && v.as.obj->color == gc->white_val)
                {
                    fprintf(stderr, "[zen gc] vtable slot %d of class '%s' is not marked\n", (int)i,
                            k->name ? k->name->chars : "?");
                    abort();
                }
            }
        }, gc);
    }
#endif

    static const int kGCEmptyPagesKept = 4;

    /* What a dead object leaves behind outside its block. */
    static void gc_finalize(GC *gc, Obj *o)
    {
        if (o->type != OBJ_STRING)
            free_obj_contents(gc, o);
        else if (o->interned)
            intern_table_remove(gc, (ObjString *)o);
    }

    /* Sweeps the pages by words: what is in use and was not marked dies, and only the dead that own something are read
    ** (Zenc's alloc.cpp: sweepPage, settle). The partial pages of each size class are linked in the order of a->pages,
    ** so the next allocations are sequential. No memory goes back before every dead object is finalized: a destructor
    ** may read the class of its object, dead in the same sweep. A destructor may also allocate: the bins are closed
    ** since the collection began (arena_obj_close_bins), so it gets new pages, after the first npages. */
    static size_t gc_sweep(GC *gc, int npages)
    {
        Arena *a = &gc->arena;
        ObjPage *head[kArenaNumBuckets] = {};
        ObjPage **tail[kArenaNumBuckets];
        for (int b = 0; b < kArenaNumBuckets; b++)
            tail[b] = &head[b];
        size_t freed = 0, live_bytes = 0;
        int empty_kept[kArenaNumBuckets] = {};
        ObjPage *empty = nullptr;
        for (int i = 0; i < npages; i++)
        {
            ObjPage *pg = a->pages[i];
            const uint64_t *starts = Arena::s_block_starts[pg->bucket];
            uint64_t room = 0;
            int live_count = 0, dead_count = 0;
            for (int w = 0; w < kObjPageWords; w++)
            {
                const uint64_t mark = pg->mark[w];
                const uint64_t dead = pg->alloc[w] & ~mark;
                if (dead)
                {
                    dead_count += popcount64(dead);
#ifdef ZEN_DEBUG_STRESS_GC
                    for (uint64_t bits = dead & ~pg->owns[w]; bits; bits &= bits - 1)
                        if (obj_owns_memory(obj_at(pg, w, bits)))
                        {
                            fprintf(stderr, "[zen gc] a dead object of type %d owns memory and is not marked so\n",
                                    (int)obj_at(pg, w, bits)->type);
                            abort();
                        }
#endif
                    for (uint64_t bits = dead & pg->owns[w]; bits; bits &= bits - 1)
                        gc_finalize(gc, obj_at(pg, w, bits));
                    pg->owns[w] &= ~dead;
                    pg->alloc[w] = mark;
                }
                pg->mark[w] = 0;
                if (mark)
                    live_count += popcount64(mark);
                room |= starts[w] & ~mark;
            }
            freed += (size_t)dead_count * (size_t)pg->block_size;
            live_bytes += (size_t)live_count * (size_t)pg->block_size;
            /* An empty page beyond the few kept per size class is given up, so a heap that has shrunk is not swept at
            ** its peak size. */
            if (!live_count && empty_kept[pg->bucket]++ >= kGCEmptyPagesKept)
            {
                pg->next = empty;
                empty = pg;
                a->pages[i] = nullptr;
            }
            else if (room)
            {
                *tail[pg->bucket] = pg;
                tail[pg->bucket] = &pg->next;
            }
        }
        /* An object born while marking lives, but the write barrier may have had it marked too: a bit left here would
        ** hide its death from the next collection. */
        for (int i = npages; i < a->page_count; i++)
            memset(a->pages[i]->mark, 0, sizeof(a->pages[i]->mark));
        for (int b = 0; b < kArenaNumBuckets; b++)
        {
            *tail[b] = nullptr;
            a->bins[b].partial = head[b];
        }
#ifdef ZEN_ASAN
        for (int i = 0; i < npages; i++)
            if (ObjPage *pg = a->pages[i])
                for (int w = 0; w < kObjPageWords; w++)
                    for (uint64_t bits = Arena::s_block_starts[pg->bucket][w] & ~pg->alloc[w]; bits; bits &= bits - 1)
                        ZEN_POISON(obj_at(pg, w, bits), pg->block_size);
#endif
        BigObj *dead_big = nullptr;
        BigObj **pp = &a->big;
        const uint8_t white = (uint8_t)gc->white_val;
        while (*pp)
        {
            BigObj *h = *pp;
            if (((Obj *)(h + 1))->color != white)
            {
                pp = &h->next;
                continue;
            }
            *pp = h->next;
            h->next = dead_big;
            dead_big = h;
        }
        for (BigObj *h = dead_big; h; h = h->next)
            gc_finalize(gc, (Obj *)(h + 1));
        while (dead_big)
        {
            BigObj *h = dead_big;
            dead_big = h->next;
            freed += h->size;
            free(h);
        }
        if (empty)
        {
            int k = 0;
            for (int i = 0; i < a->page_count; i++)
                if (a->pages[i])
                    a->pages[k++] = a->pages[i];
            a->page_count = k;
            while (empty)
            {
                ObjPage *next = empty->next;
                arena_obj_page_release(a, empty);
                empty = next;
            }
        }
        a->bytes_allocated -= freed;
        gc->bytes_allocated -= freed;
        return live_bytes;
    }

    /* gc_sweep_all — free ALL objects unconditionally (used in VM destructor) */
    void gc_sweep_all(GC *gc)
    {
        gc_for_each_obj(gc, [](Obj *o, void *ud) { gc_finalize((GC *)ud, o); }, gc);
        Arena *a = &gc->arena;
        arena_obj_free_pages(a);
        while (a->big)
        {
            BigObj *next = a->big->next;
            free(a->big);
            a->big = next;
        }
    }

    /* gc_collect — chamado pelo VM quando bytes_allocated > next_gc */
    void gc_collect(VM *vm)
    {
        vm->get_gc().collections++;
        GC *gc = &vm->get_gc();

        /* Prevent re-entrant GC */
        void *saved_vm = gc->vm;
        gc->vm = nullptr;

#ifdef ZEN_DEBUG_GC
        size_t before = gc->bytes_allocated;
#endif

        /* Reset gray list */
        gc->gray_count = 0; 

        gc->born_val = gc->black_val;
        /* What is born from here to the end of the sweep goes to pages after these, which are not swept. */
        arena_obj_close_bins(&gc->arena);
        const int npages = gc->arena.page_count;

        /* Mark roots */
        vm->gc_mark_roots();
        if (gc->extra_mark)
            gc->extra_mark(gc, gc->extra_mark_ud);

        /* Trace references */
        gc_trace_refs(gc);
        const bool dropped = vm->keep_dropped_generators();
        if (dropped)
            gc_trace_refs(gc);
#ifdef ZEN_DEBUG_STRESS_GC
        gc_check_vtables(gc);
#endif

        /* Sweep dead objects */
        const size_t live_bytes = gc_sweep(gc, npages);

        /* Epoch flip: survivors and what was born during this cycle (black_val) read
        ** as white next cycle. Equivalent to repainting every object white, in O(1). */
        {
            GCColor tmp = gc->white_val;
            gc->white_val = gc->black_val;
            gc->black_val = tmp;
        }
        gc->born_val = gc->white_val;

        /* Adjust next threshold. Under a pause (collect() from a script is a native call) next_gc is the "never"
        ** sentinel and the resume restores the saved slot: the new threshold goes there. */
        size_t &next = gc->pause_depth > 0 ? gc->pause_saved_next_gc : gc->next_gc;
        next = (size_t)((double)(gc->bytes_allocated - gc->fixed_bytes) * (double)gc->grow_factor);
        if (next < gc->min_threshold)
            next = gc->min_threshold;
        next += gc->fixed_bytes;
        while (next <= gc->bytes_allocated)
            next *= 2;
        /* The pages that objects can fill before the next collection stay (an eighth more, for what the page headers and
        ** half-used pages take): giving them back would only cost the page faults to take them again. */
        const size_t room = live_bytes + (next - gc->bytes_allocated);
        arena_obj_trim(&gc->arena, room + room / 8);
        if (gc->limit)
        {
            /* A collection runs when the heap reaches the limit; if what survives it is over the limit,
            ** the script has used its memory: the VM raises the error and every allocation from here
            ** on lands in a collection, so the next safepoint sees it. */
            if (gc->bytes_allocated > gc->limit)
            {
                gc->vm = saved_vm;
                vm->memory_exceeded();
                next = 0;
                return;
            }
            if (next > gc->limit)
                next = gc->limit;
        }
#ifdef ZEN_DEBUG_GC
        fprintf(stderr, "[GC] collected %zu bytes (%zu -> %zu), next at %zu\n",
                before - gc->bytes_allocated, before, gc->bytes_allocated, next);
#endif

        if (dropped && !vm->at_safepoint()) /* the next one closes them */
            next = 0;
        /* Re-enable GC trigger */
        gc->vm = saved_vm;
    }

    /* =========================================================
    ** Deep equality — recursive comparison for arrays, maps, sets.
    ** Used by OP_EQ / OP_EQ_OBJ for Python-like == semantics.
    ** ========================================================= */

    static bool deep_equal_step(Value a, Value b);

    /* A container pair already being compared further up is taken as equal (it is the same cycle, as
    ** CPython's recursion guard would end it), so a list that holds itself neither loops nor overflows
    ** the C stack. Nesting deeper than the table is a RecursionError, as in CPython. */
    bool values_deep_equal(Value a, Value b)
    {
        if (a.type == VAL_OBJ && b.type == VAL_OBJ && a.as.obj != b.as.obj && a.as.obj->type == b.as.obj->type &&
            (a.as.obj->type == OBJ_ARRAY || a.as.obj->type == OBJ_MAP || a.as.obj->type == OBJ_SET))
        {
            struct Pair { Obj *a, *b; };
            static thread_local Pair stack[1000];
            static thread_local int depth = 0;
            for (int i = 0; i < depth; i++)
                if (stack[i].a == a.as.obj && stack[i].b == b.as.obj)
                    return true;
            if (depth >= 1000)
            {
                deep_compare_too_deep();
                return false;
            }
            stack[depth++] = {a.as.obj, b.as.obj};
            bool r = deep_equal_step(a, b);
            depth--;
            return r;
        }
        return deep_equal_step(a, b);
    }

    /* An instance with __eq__ against something else (an int, a string, a list): its __eq__ decides, a's first. */
    static bool mixed_instance_equal(Value a, Value b, bool *decided)
    {
        for (int k = 0; k < 2; k++)
        {
            const Value x = k ? b : a;
            if (x.type == VAL_OBJ && x.as.obj->type == OBJ_INSTANCE &&
                !is_nil(((ObjInstance *)x.as.obj)->klass->operator_slots[kSlotEq]))
            {
                *decided = true;
                return instance_key_equal((ObjInstance *)x.as.obj, k ? a : b);
            }
        }
        *decided = false;
        return false;
    }

    bool is_builtin_type_name(const char *name)
    {
        static const char *const names[] = {"int", "float", "str", "bool", "list", "tuple", "dict", "set", "frozenset",
                                            "range", "type"};
        for (const char *n : names)
            if (!strcmp(n, name))
                return true;
        return false;
    }

    /* type(x) == int: the first is a name, the second the function that makes one */
    static bool type_name_equal(const Obj *name, const Obj *type)
    {
        if (name->type != OBJ_STRING || type->type != OBJ_NATIVE || !((const ObjNative *)type)->name)
            return false;
        const char *text = ((const ObjString *)name)->chars;
        return !strcmp(text, ((const ObjNative *)type)->name->chars) && is_builtin_type_name(text);
    }

    /* The keys (or items) of a dict against a set or other keys: the order says nothing. */
    static bool view_equal(Value a, Value b)
    {
        const Value view = is_dict_view(a) ? a : b, other = is_dict_view(a) ? b : a;
        const ObjArray *list = as_array(view);
        if (!is_set(other) && !is_dict_view(other))
            return false;
        if (arr_count(list) != (is_set(other) ? as_set(other)->count : (int32_t)arr_count(as_array(other))))
            return false;
        for (int i = 0; i < arr_count(list); i++)
        {
            bool found = false;
            if (is_set(other))
                found = set_contains(as_set(other), list->data[i]);
            else
                for (int k = 0; k < arr_count(as_array(other)) && !found; k++)
                    found = values_deep_equal(list->data[i], as_array(other)->data[k]);
            if (!found)
                return false;
        }
        return true;
    }

    static bool deep_equal_step(Value a, Value b)
    {
        bool decided;
        /* Different tags: only numbers can still be equal (1 == 1.0 == True), or an instance's __eq__ says so. */
        if (a.type != b.type)
        {
            if (a.type == VAL_OBJ || b.type == VAL_OBJ)
            {
                const bool r = mixed_instance_equal(a, b, &decided);
                if (decided)
                    return r;
            }
            return values_equal(a, b);
        }
        /* Fast path: same type + same bits */
        if (a.type == b.type)
        {
            switch (a.type)
            {
            case VAL_NIL:
                return true;
            case VAL_BOOL:
                return a.as.boolean == b.as.boolean;
            case VAL_INT:
                return a.as.integer == b.as.integer;
            case VAL_FLOAT:
                return a.as.number == b.as.number;
            case VAL_PTR:
                return a.as.pointer == b.as.pointer;
            case VAL_VEC2:
            case VAL_VEC3:
                return values_equal(a, b);
            case VAL_OBJ:
            {
                if (a.as.obj == b.as.obj)
                    return true;
                if (a.as.obj->type != b.as.obj->type)
                    return type_name_equal(a.as.obj, b.as.obj) || type_name_equal(b.as.obj, a.as.obj) ||
                           ((is_dict_view(a) || is_dict_view(b)) && view_equal(a, b)) ||
                           mixed_instance_equal(a, b, &decided);

                switch (a.as.obj->type)
                {
                case OBJ_STRING:
                {
                    ObjString *sa = (ObjString *)a.as.obj;
                    ObjString *sb = (ObjString *)b.as.obj;
                    return sa->length == sb->length &&
                           memcmp(sa->chars, sb->chars, (size_t)sa->length) == 0;
                }

                case OBJ_ARRAY:
                {
                    ObjArray *aa = (ObjArray *)a.as.obj;
                    ObjArray *ab = (ObjArray *)b.as.obj;
                    if (arr_count(aa) != arr_count(ab))
                        return false;
                    /* the lengths again on each step and at the end: a user __eq__ can change either list */
                    for (int i = 0; i < arr_count(aa) && i < arr_count(ab); i++)
                    {
                        if (!values_deep_equal(aa->data[i], ab->data[i]))
                            return is_dict_view(a) && is_dict_view(b) && view_equal(a, b);
                    }
                    return arr_count(aa) == arr_count(ab);
                }

                case OBJ_BOUND_METHOD: /* the same method of the same object */
                {
                    const ObjBoundMethod *ba = (const ObjBoundMethod *)a.as.obj, *bb = (const ObjBoundMethod *)b.as.obj;
                    return ba->receiver.type == bb->receiver.type && ba->receiver.as.obj == bb->receiver.as.obj &&
                           values_deep_equal(ba->method, bb->method);
                }

                case OBJ_RANGE: /* equal when they give the same numbers */
                {
                    const ObjRange *ra = (const ObjRange *)a.as.obj, *rb = (const ObjRange *)b.as.obj;
                    const uint64_t n = range_count(ra);
                    return n == range_count(rb) &&
                           (n == 0 || (ra->start == rb->start && (n == 1 || ra->step == rb->step)));
                }

                case OBJ_SET:
                {
                    ObjSet *sa = (ObjSet *)a.as.obj;
                    ObjSet *sb = (ObjSet *)b.as.obj;
                    if (sa->count != sb->count)
                        return false;
                    for (int32_t i = 0; i < sa->capacity; i++)
                        if (sa->nodes[i].hash != 0xFFFFFFFFu && !set_contains(sb, sa->nodes[i].key))
                            return false;
                    return true;
                }

                case OBJ_MAP:
                {
                    ObjMap *ma = (ObjMap *)a.as.obj;
                    ObjMap *mb = (ObjMap *)b.as.obj;
                    if (ma->count != mb->count)
                        return false;
                    /* Iterate through bucket chains of ma (only live entries). Nodes by index, read again after each
                    ** comparison: a user __eq__ can grow or shrink either dict; then the answer is False. */
                    for (int bi = 0; bi < ma->bucket_count; bi++)
                    {
                        int32_t idx = ma->buckets[bi];
                        while (idx >= 0)
                        {
                            /* Look up this key in mb */
                            uint32_t h = ma->nodes[idx].hash;
                            uint32_t mb_bucket = h & (uint32_t)(mb->bucket_count - 1);
                            int32_t mb_idx = mb->buckets[mb_bucket];
                            bool found = false;
                            while (mb_idx >= 0)
                            {
                                if (mb->nodes[mb_idx].hash == h)
                                {
                                    const int32_t ca = ma->capacity, cb = mb->capacity;
                                    const bool key_eq = values_deep_equal(mb->nodes[mb_idx].key, ma->nodes[idx].key);
                                    if (ma->capacity != ca || mb->capacity != cb || ma->count != mb->count)
                                        return false;
                                    if (key_eq)
                                    {
                                        if (!values_deep_equal(mb->nodes[mb_idx].value, ma->nodes[idx].value))
                                            return false;
                                        if (ma->capacity != ca || mb->capacity != cb || ma->count != mb->count)
                                            return false;
                                        found = true;
                                        break;
                                    }
                                }
                                mb_idx = mb->nodes[mb_idx].next;
                            }
                            if (!found)
                                return false;
                            idx = ma->nodes[idx].next;
                        }
                    }
                    return true;
                }

                case OBJ_INSTANCE:
                {
                    ObjInstance *ia = (ObjInstance *)a.as.obj;
                    if (is_nil(ia->klass->operator_slots[kSlotEq]))
                        return false;
                    return instance_key_equal(ia, b); /* the class has __eq__ */
                }

                default:
                    return false; /* other object types: reference equality */
                }
            }
            }
            return false;
        }
        /* Mixed int/float */
        if (a.type == VAL_INT && b.type == VAL_FLOAT)
            return (double)a.as.integer == b.as.number;
        if (a.type == VAL_FLOAT && b.type == VAL_INT)
            return a.as.number == (double)b.as.integer;
        return false;
    }

} /* namespace zen */

/* ---- Python-compatible ordering and float text (see value.h) ---- */
#include <cmath>
namespace zen
{
    int values_compare(Value a, Value b)
    {
        if (is_numeric_like(a) && is_numeric_like(b))
        {
            if (a.type == VAL_INT && b.type == VAL_INT)
                return a.as.integer < b.as.integer ? -1 : (a.as.integer > b.as.integer ? 1 : 0);
            const int c = compare_numbers(a, b);
            return c == 2 ? 0 : c;
        }
        if (is_string(a) && is_string(b))
        {
            ObjString *sa = as_string(a), *sb = as_string(b);
            int n = sa->length < sb->length ? sa->length : sb->length;
            int c = memcmp(sa->chars, sb->chars, (size_t)n);
            if (c != 0)
                return c < 0 ? -1 : 1;
            return sa->length < sb->length ? -1 : (sa->length > sb->length ? 1 : 0);
        }
        if (is_array(a) && is_array(b))
        {
            ObjArray *aa = as_array(a), *ab = as_array(b);
            int na = arr_count(aa), nb = arr_count(ab);
            int n = na < nb ? na : nb;
            for (int i = 0; i < n; i++)
            {
                int c = values_compare(aa->data[i], ab->data[i]);
                if (c != 0)
                    return c;
            }
            return na < nb ? -1 : (na > nb ? 1 : 0);
        }
        return 0;
    }

    /* f32: shortest digits that read back to the same float (the value is
    ** a float widened to double), instead of the same double. */
    static int format_float_impl(double d, bool f32, char *buf, size_t cap)
    {
        if (d != d)
            return snprintf(buf, cap, "nan");
        if (d == HUGE_VAL)
            return snprintf(buf, cap, "inf");
        if (d == -HUGE_VAL)
            return snprintf(buf, cap, "-inf");
        /* Shortest precision that round-trips. */
        char sci[40];
        int prec = 1;
        const int max_prec = f32 ? 9 : 17;
        int exp2;
        const bool power_of_two = !f32 && fabs(frexp(d, &exp2)) == 0.5;
        for (; prec <= max_prec; prec++)
        {
            c_snprintf(sci, sizeof sci, "%.*e", prec - 1, d);
            if (f32 ? c_strtof(sci, nullptr) == (float)d : c_strtod(sci, nullptr) == d)
                break;
            if (!power_of_two)
                continue;
            /* The doubles below a power of two are twice as close as those above: the next digits up may read
            ** back as it when the nearest ones do not, as in CPython's repr(2.0 ** -44). */
            char *q = strchr(sci, 'e') - 1;
            while (q > sci && (*q == '9' || *q == '.'))
            {
                if (*q == '9')
                    *q = '0';
                q--;
            }
            if (*q >= '0' && *q < '9')
            {
                ++*q;
                if (c_strtod(sci, nullptr) == d)
                    break;
            }
        }
        /* sci = [-]D.DDDDe[+-]XX : split digits and exponent */
        const char *p = sci;
        bool neg = false;
        if (*p == '-') { neg = true; p++; }
        char digits[24];
        int nd = 0;
        for (; *p && *p != 'e'; p++)
            if (*p != '.')
                digits[nd++] = *p;
        int exp10 = atoi(p + 1); /* value = d1.d2d3.. * 10^exp10 */
        while (nd > 1 && digits[nd - 1] == '0')
            nd--;
        digits[nd] = '\0';
        char *o = buf;
        char *end = buf + cap - 1;
        if (neg && o < end) *o++ = '-';
        if (exp10 >= -4 && exp10 < 16)
        {
            if (exp10 < 0)
            {
                if (o < end) *o++ = '0';
                if (o < end) *o++ = '.';
                for (int i = 0; i < -exp10 - 1 && o < end; i++) *o++ = '0';
                for (int i = 0; i < nd && o < end; i++) *o++ = digits[i];
            }
            else
            {
                for (int i = 0; i <= exp10 && o < end; i++) *o++ = i < nd ? digits[i] : '0';
                if (o < end) *o++ = '.';
                if (exp10 + 1 < nd)
                {
                    for (int i = exp10 + 1; i < nd && o < end; i++) *o++ = digits[i];
                }
                else if (o < end)
                    *o++ = '0';
            }
        }
        else
        {
            if (o < end) *o++ = digits[0];
            if (nd > 1)
            {
                if (o < end) *o++ = '.';
                for (int i = 1; i < nd && o < end; i++) *o++ = digits[i];
            }
            o += snprintf(o, (size_t)(end - o + 1), "e%c%02d", exp10 < 0 ? '-' : '+', exp10 < 0 ? -exp10 : exp10);
        }
        *o = '\0';
        return (int)(o - buf);
    }

    int format_float_py(double d, char *buf, size_t cap)
    {
        return format_float_impl(d, false, buf, cap);
    }

    int format_float32_py(float f, char *buf, size_t cap)
    {
        return format_float_impl((double)f, true, buf, cap);
    }

    int format_vec_py(Value v, char *buf, size_t cap)
    {
        const bool v3 = v.type == VAL_VEC3;
        float c[3] = {v.vx, v.as.v.y, v.as.v.z};
        size_t n = 0;
        auto put = [&](const char *s, size_t len) {
            for (size_t i = 0; i < len && n + 1 < cap; i++)
                buf[n++] = s[i];
        };
        put(v3 ? "Vec3(" : "Vec2(", 5);
        for (int k = 0; k < (v3 ? 3 : 2); k++)
        {
            if (k)
                put(", ", 2);
            char tmp[48];
            int len = format_float32_py(c[k], tmp, sizeof tmp);
            put(tmp, (size_t)len);
        }
        put(")", 1);
        if (cap)
            buf[n] = '\0';
        return (int)n;
    }
}
