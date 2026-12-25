/*
** invoke_map.inl — Map method dispatch for OP_INVOKE.
** Included inside CASE(OP_INVOKE) when receiver is OBJ_MAP.
**
** Available variables: base, arg_count, receiver, mname, mlen, args, R, K,
** sel_slot (compile-time-resolved method selector — see BuiltinSelectors in
** vm.h and docs/plano-selector-dispatch-builtins.md).
*/

ObjMap *map = as_map(receiver);

/* Modules are ObjMaps but should NOT expose built-in map methods.
** Modules never expose the builtin map methods, so force the switch to its
** default (the key lookup below) rather than jumping over vm_method's
** initialisation — a goto across it does not compile. */
const uint8_t vm_method = map->is_module ? (uint8_t)MAP_NONE : map_method(sel_slot);
switch (vm_method)
{
case MAP_SET:
{
    /* map.set(key, val) → sets key, returns val */
    if (arg_count != 2)
    {
        RT_ERROR("set() expects (key, value)");
    }
    map_set(&gc_, map, args[0], args[1]);
    R[base] = args[1];
    break;
}
case MAP_GET:
{
    /* map.get(key) or map.get(key, default) → value or nil/default */
    if ((unsigned)(arg_count - 1) > 1u)
    {
        RT_ERROR("get() expects (key[, default])");
    }
    bool found;
    Value result = map_get(map, args[0], &found);
    if (found)
        R[base] = result;
    else
        R[base] = (arg_count >= 2) ? args[1] : val_nil();
    break;
}
case MAP_HAS:
{
    /* map.has(key) → bool */
    if (arg_count != 1)
    {
        RT_ERROR("has() expects a key");
    }
    R[base] = val_bool(map_contains(map, args[0]));
    break;
}
case MAP_DELETE:
{
    /* map.delete(key) → removes key, returns true if existed */
    if (arg_count != 1)
    {
        RT_ERROR("delete() expects a key");
    }
    R[base] = val_bool(map_delete(map, args[0]));
    break;
}
case MAP_KEYS:
{
    /* map.keys() → array of keys */
    NO_ARGS();
    if (feeds_loop(ip, base)) /* `for ... in d.keys()`: the loop walks the dict itself, no list is made */
    {
        R[base - 1] = receiver;
        R[base].type = VAL_INT;
        R[base].as.integer = 0;
        ip += 2; /* the MOVE and the LOADI that this did */
        break;
    }
    if (ZEN_OP(ip[1]) == OP_CONTAINS && ZEN_A(ip[1]) == base && ZEN_C(ip[1]) == base && ZEN_B(ip[1]) != base)
    {
        R[base] = receiver; /* `k in d.keys()` writes over the keys: the dict answers it, with no list made */
        break;
    }
    ObjArray *result = new_array(&gc_);
    R[base] = val_obj((Obj *)result);
    map_keys(&gc_, map, as_array(R[base]));
    result->obj.flags |= OBJ_FLAG_VIEW;
    break;
}
case MAP_VALUES:
{
    /* map.values() → array of values */
    NO_ARGS();
    if (feeds_loop(ip, base)) /* `for ... in d.values()`: the loop walks the dict itself, no list is made */
    {
        R[base - 1] = receiver;
        R[base].type = LOOP_VALUES;
        R[base].as.integer = 0;
        ip += 2; /* the MOVE and the LOADI that this did */
        break;
    }
    ObjArray *result = new_array(&gc_);
    R[base] = val_obj((Obj *)result);
    map_values(&gc_, map, as_array(R[base]));
    break;
}
case MAP_ITEMS:
{
    /* map.items() → array of [key, value] pairs */
    NO_ARGS();
    if (feeds_loop(ip, base)) /* `for ... in d.items()`: the loop walks the dict itself, no list is made */
    {
        R[base - 1] = receiver;
        R[base].type = LOOP_ITEMS;
        R[base].as.integer = 0;
        ip += 2; /* the MOVE and the LOADI that this did */
        break;
    }
    gc_pause(&gc_);
    ObjArray *result = new_array(&gc_);
    for (int32_t mi = 0; mi < map->capacity; mi++)
    {
        if (map->nodes[mi].hash != 0xFFFFFFFFu)
        {
            ObjArray *pair = new_tuple(&gc_, 2);
            array_push(&gc_, pair, map->nodes[mi].key);
            array_push(&gc_, pair, map->nodes[mi].value);
            array_push(&gc_, result, val_obj((Obj *)pair));
        }
    }
    result->obj.flags |= OBJ_FLAG_VIEW;
    R[base] = val_obj((Obj *)result);
    gc_resume(&gc_);
    break;
}
case MAP_SIZE:
{
    /* map.size() → number of entries */
    R[base] = val_int(map->count);
    break;
}
case MAP_CLEAR:
{
    /* map.clear() → remove all entries */
    map_clear(&gc_, map);
    R[base] = val_nil();
    break;
}
case MAP_DUMP:
{
    /* map.dump() → pretty-print contents recursively */
    dump_value_rec(receiver, 0);
    putchar('\n');
    R[base] = val_nil();
    break;
}
    /* ---- Python dict methods ---- */
    case MAP_UPDATE:
    {
        if (arg_count > 1)
            RT_ERROR("TypeError: update expected at most 1 argument, got %d", arg_count);
        gc_pause(&gc_);
        const bool filled = (arg_count == 0 || zen_map_fill(this, map, args[0])) &&
                            (!kwmap || zen_map_fill(this, map, val_obj((Obj *)kwmap))); /* update(d, a=1) */
        gc_resume(&gc_);
        if (!filled)
            ERROR_EXIT();
        LOAD_STATE();
        R[base] = val_nil();
        break;
    }
    case MAP_SETDEFAULT:
    {
        if ((unsigned)(arg_count - 1) > 1u) RT_ERROR("setdefault() expects (key[, default])");
        bool found;
        Value cur = map_get(map, args[0], &found);
        if (found)
            R[base] = cur;
        else
        {
            Value dflt = arg_count >= 2 ? args[1] : val_nil();
            map_set(&gc_, map, args[0], dflt);
            R[base] = dflt;
        }
        break;
    }
    case MAP_POP:
    {
        if ((unsigned)(arg_count - 1) > 1u) RT_ERROR("pop() expects (key[, default])");
        bool found;
        Value cur = map_get(map, args[0], &found);
        if (found)
        {
            map_delete(map, args[0]);
            R[base] = cur;
        }
        else if (arg_count >= 2)
            R[base] = args[1];
        else
        {
            SAVE_IP();
            raise_key_error(args[0]);
            ERROR_EXIT();
        }
        break;
    }
    case MAP_COPY:
    {
        NO_ARGS();
        gc_pause(&gc_);
        ObjMap *copy = new_map(&gc_);
        for (int32_t mi = 0; mi < map->capacity; mi++)
            if (map->nodes[mi].hash != 0xFFFFFFFFu)
                map_set(&gc_, copy, map->nodes[mi].key, map->nodes[mi].value);
        gc_resume(&gc_);
        R[base] = val_obj((Obj *)copy);
        break;
    }
default:
{
    /* Not a built-in map method — check if the map contains a callable
    ** with this name (module function dispatch: math.sin(x)).
    **
    ** The key is the selector's own interned string when we have one: the
    ** compiler already interned that name and its hash is stored. Rebuilding
    ** it here meant strlen + hash_string + a lookup in the intern table on
    ** every single call, which is why `math.sqrt(x)` in a loop cost nearly
    ** twice what `from math import sqrt` did. */
    ObjString *key = (sel_slot >= 0) ? selector_obj(sel_slot) : nullptr;
    if (!key)
        key = intern_string(&gc_, mname, (int)strlen(mname),
                            hash_string(mname, (int)strlen(mname)));
    bool found;
    Value callable;
    if (map->slots && module_global(map, val_obj((Obj *)key), &callable))
        found = true;
    else
        callable = map_get_string(map, key, &found);
    if (found && is_native(callable))
    {
        ObjNative *nat = as_native(callable);
        /* Module functions don't take receiver (no self) */
        SAVE_IP();
        int nret = __builtin_expect(kwmap != nullptr, 0) ? call_native_kw(this, nat, args, arg_count, kwmap, fiber->stack_end)
                         : call_native(this, nat, args, arg_count);
        if (nret >= 0)
        {
            COPY_NATIVE_RESULTS(&R[base], args, nret, nresults);
        }
        else if (had_error_)
            ERROR_EXIT();
        else
            RT_ERROR("native function '%s' returned error", mname);
        NEXT();
    }
    if (found && (is_closure(callable) || is_class(callable) || is_bound_method(callable)))
    {
        /* Module-level closure or class — call without self. Hand off to the shared
        ** closure-call body (op_call_shared, same one OP_CALL/OP_CALLGLOBAL
        ** use) so constants, upvalues, defaults, *args, generators and the
        ** GC safe point all behave as for any other call. The receiver slot
        ** R[base] becomes the callee and the arguments already sit in
        ** R[base+1..]; spread/keyword bits were stripped above, so
        ** arg_count is the plain count. ip is on the second word of this
        ** instruction, the last one, as op_call_shared expects. */
        R[base] = callable;
        call_a = base;
        call_nargs = kwmap ? ((arg_count + 1) | 0x40) : arg_count;
        call_nresults = nresults;
        goto op_call_shared;
    }
    if (!found)
        goto op_invoke_extra;
    RT_ERROR("'%s' object is not callable", zen_type_name_of(callable));
}
}
