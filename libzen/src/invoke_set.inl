/*
** invoke_set.inl — Set method dispatch for OP_INVOKE.
** Included inside CASE(OP_INVOKE) when receiver is OBJ_SET.
**
** Available variables: base, arg_count, receiver, mname, mlen, args, R, K,
** sel_slot (compile-time-resolved method selector — see BuiltinSelectors in
** vm.h and docs/plano-selector-dispatch-builtins.md).
*/

ObjSet *set = as_set(receiver);

const uint8_t vm_method = set_method(sel_slot);
switch (vm_method)
{
case SET_ADD:
{
    if (arg_count != 1) { RT_ERROR("TypeError: set.add() takes exactly one argument (%d given)", arg_count); }
    set_add(&gc_, set, args[0]);
    R[base] = val_nil();
    break;
}
case SET_HAS:
{
    /* set.has(val) → bool */
    if (arg_count != 1) { RT_ERROR("has() expects 1 argument"); }
    R[base] = val_bool(set_contains(set, args[0]));
    break;
}
case SET_DELETE:
{
    /* set.delete(val) → returns true if was present */
    if (arg_count != 1) { RT_ERROR("delete() expects 1 argument"); }
    R[base] = val_bool(set_remove(set, args[0]));
    break;
}
case SET_SIZE:
{
    /* set.size() → number of elements */
    R[base] = val_int(set->count);
    break;
}
case SET_CLEAR:
{
    /* set.clear() → remove all elements */
    set_clear(&gc_, set);
    R[base] = val_nil();
    break;
}
case SET_VALUES:
{
    /* set.values() → array of all values */
    NO_ARGS();
    ObjArray *result = new_array(&gc_);
    R[base] = val_obj((Obj *)result);
    for (int32_t si = 0; si < set->capacity; si++) {
        if (set->nodes[si].hash != 0xFFFFFFFFu) {
            array_push(&gc_, as_array(R[base]), set->nodes[si].key);
        }
    }
    break;
}
case SET_DUMP:
{
    /* set.dump() → pretty-print contents recursively */
    dump_value_rec(receiver, 0);
    putchar('\n');
    R[base] = val_nil();
    break;
}
/* ---- Python set methods ---- */
case SET_DISCARD:
case SET_REMOVE:
{
    if (arg_count != 1) RT_ERROR("%s() expects 1 argument", mname);
    bool was = set_remove(set, args[0]);
    if (!was && vm_method == SET_REMOVE)
    {
        SAVE_IP();
        raise_key_error(args[0]);
        ERROR_EXIT();
    }
    R[base] = val_nil();
    break;
}
case SET_ISSUBSET:
case SET_ISSUPERSET:
case SET_ISDISJOINT:
case SET_UNION:
case SET_INTERSECTION:
case SET_DIFFERENCE:
case SET_SYMMETRIC_DIFFERENCE:
case SET_COPY:
default:
    goto op_invoke_extra;
}
