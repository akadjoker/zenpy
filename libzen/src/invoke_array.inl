/*
** invoke_array.inl — Array method dispatch for OP_INVOKE.
** Included inside CASE(OP_INVOKE) when receiver is OBJ_ARRAY.
**
** Available variables:
**   base      — register index of receiver (R[base] = array)
**   arg_count — number of arguments
**   receiver  — Value of the array
**   mname     — method name (const char*)
**   mlen      — method name length
**   args      — pointer to first argument (R[base+1])
**   R         — register file
**   K         — constant pool
**   sel_slot  — compile-time-resolved method selector (see BuiltinSelectors
**               in vm.h and docs/plano-selector-dispatch-builtins.md)
*/

ObjArray *arr = as_array(receiver);

const uint8_t vm_method = arr_method(sel_slot);
switch (vm_method)
{
case ARR_PUSH:
case ARR_APPEND:
{
    /* arr.push(val) → append, returns new length */
    if (arg_count < 1 || (vm_method == ARR_APPEND && arg_count != 1))
    {
        RT_ERROR(vm_method == ARR_APPEND ? "TypeError: list.append() takes exactly one argument (%d given)" : "push() expects at least 1 argument",
                 arg_count);
    }
    for (int ai = 0; ai < arg_count; ai++)
        array_push(&gc_, arr, args[ai]);
    /* push() returns the new length; append() returns None, as in Python */
    R[base] = vm_method == ARR_PUSH ? val_int(arr_count(arr)) : val_nil();
    break;
}
case ARR_POP:
{
    /* arr.pop() → remove+return last element; arr.pop(i) → at index i */
    if (arr_count(arr) == 0)
    {
        RT_ERROR("pop from empty list");
    }
    if (arg_count >= 1)
    {
        if (arg_count > 1)
            RT_ERROR("TypeError: pop() takes at most 1 argument (%d given)", arg_count);
        if (args[0].type != VAL_INT && args[0].type != VAL_BOOL)
            RT_ERROR("TypeError: '%s' object cannot be interpreted as an integer", zen_type_name_of(args[0]));
        int64_t pi = args[0].type == VAL_BOOL ? (int64_t)args[0].as.boolean : args[0].as.integer;
        if (pi < 0) pi += arr_count(arr);
        if (pi < 0 || pi >= arr_count(arr))
            RT_ERROR("pop index out of range");
        R[base] = arr->data[pi];
        array_remove(arr, (int32_t)pi);
        break;
    }
    R[base] = *--arr->end;
    break;
}
case ARR_LEN:
{
    /* arr.len() → length */
    R[base] = val_int(arr_count(arr));
    break;
}
case ARR_REMOVE:
{
    /* arr.remove(x) → drop the first item equal to x (user __eq__ counts), None */
    if (arg_count != 1)
    {
        RT_ERROR("TypeError: list.remove() takes exactly one argument (%d given)", arg_count);
    }
    const auto found = array_find(arr, args[0]);
    ZEN_KEY_CHECK();
    if (found < 0)
    {
        RT_ERROR("ValueError: list.remove(x): x not in list");
    }
    const int32_t count = arr_count(arr);
    if (found < count) /* the __eq__ that matched may have shrunk the list */
    {
        memmove(&arr->data[found], &arr->data[found + 1], (size_t)(count - found - 1) * sizeof(Value));
        arr->end--;
    }
    R[base] = val_nil();
    break;
}
case ARR_INSERT:
{
    /* arr.insert(idx, val) → insert at position */
    if (arg_count != 2 || !is_int(args[0]))
    {
        RT_ERROR("insert() expects (int, value)");
    }
    int64_t idx = args[0].as.integer;
    int32_t count = arr_count(arr);
    if (idx < 0)
        idx += count;
    if (idx < 0)
        idx = 0;
    if (idx > count)
        idx = count;
    array_push(&gc_, arr, val_nil()); /* ensure capacity, end++ */
    /* shift right */
    memmove(&arr->data[idx + 1], &arr->data[idx], (size_t)(count - idx) * sizeof(Value));
    arr->data[idx] = args[1];
    R[base] = val_int(arr_count(arr));
    break;
}
case ARR_SLICE:
{
    /* arr.slice(start, end?) → new array [start, end) */
    int32_t count = arr_count(arr);
    int32_t start = 0, end_idx = count;
    if (arg_count >= 1 && is_int(args[0]))
        start = clamp_slice_i32(args[0].as.integer);
    if (arg_count >= 2 && is_int(args[1]))
        end_idx = clamp_slice_i32(args[1].as.integer);
    if (start < 0)
        start += count;
    if (end_idx < 0)
        end_idx += count;
    if (start < 0)
        start = 0;
    if (end_idx > count)
        end_idx = count;
    ObjArray *result = new_array(&gc_);
    R[base] = val_obj((Obj *)result); /* root before reserve triggers GC */
    if (start < end_idx)
    {
        int32_t new_count = end_idx - start;
        array_reserve(&gc_, as_array(R[base]), new_count);
        result = as_array(R[base]);
        memcpy(result->data, &arr->data[start], (size_t)new_count * sizeof(Value));
        result->end = result->data + new_count;
    }
    break;
}
case ARR_REVERSE:
{
    /* arr.reverse() → in-place reverse, returns arr */
    NO_ARGS();
    array_reverse(arr);
    R[base] = receiver;
    break;
}
case ARR_CLEAR:
{
    /* arr.clear() → empty the array */
    NO_ARGS();
    array_clear(arr);
    R[base] = val_nil();
    break;
}
case ARR_CONTAINS:
{
    /* arr.contains(val) → bool */
    if (arg_count != 1)
    {
        RT_ERROR("contains() expects 1 argument");
    }
    R[base] = val_bool(array_contains(arr, args[0]));
    ZEN_KEY_CHECK();
    break;
}
case ARR_JOIN:
{
    /* arr.join(sep?) → string */
    const char *sep = "";
    int sep_len = 0;
    if (arg_count >= 1 && is_string(args[0]))
    {
        sep = as_cstring(args[0]);
        sep_len = as_string(args[0])->length;
    }
    int32_t count = arr_count(arr);
    char num_buf[64];
    /* First pass: compute length */
    int total_len = 0;
    for (int32_t ji = 0; ji < count; ji++)
    {
        if (ji > 0)
            total_len += sep_len;
        Value v = arr->data[ji];
        if (is_string(v))
            total_len += as_string(v)->length;
        else if (is_int(v))
            total_len += int_to_cstr(v.as.integer, num_buf);
        else if (is_float(v))
            total_len += snprintf(num_buf, sizeof(num_buf), "%g", v.as.number);
        else if (is_nil(v))
            total_len += 3;
        else if (is_bool(v))
            total_len += v.as.boolean ? 4 : 5;
        else
            total_len += 3;
    }
    /* Second pass: build string */
    char *buf = (char *)checked(malloc(total_len + 1), (size_t)(total_len + 1));
    char *p = buf;
    for (int32_t ji = 0; ji < count; ji++)
    {
        if (ji > 0)
        {
            memcpy(p, sep, sep_len);
            p += sep_len;
        }
        Value v = arr->data[ji];
        if (is_string(v))
        {
            memcpy(p, as_cstring(v), as_string(v)->length);
            p += as_string(v)->length;
        }
        else if (is_int(v))
        {
            int n = int_to_cstr(v.as.integer, num_buf);
            memcpy(p, num_buf, n);
            p += n;
        }
        else if (is_float(v))
        {
            int n = snprintf(num_buf, sizeof(num_buf), "%g", v.as.number);
            memcpy(p, num_buf, n);
            p += n;
        }
        else if (is_nil(v))
        {
            memcpy(p, "nil", 3);
            p += 3;
        }
        else if (is_bool(v))
        {
            const char *s = v.as.boolean ? "true" : "false";
            int n = v.as.boolean ? 4 : 5;
            memcpy(p, s, n);
            p += n;
        }
        else
        {
            memcpy(p, "???", 3);
            p += 3;
        }
    }
    R[base] = val_obj((Obj *)create_string(&gc_, buf, total_len));
    free(buf);
    break;
}
case ARR_SORT:
{
    /* arr.sort() / arr.sort("desc") / arr.sort(key=f, reverse=True): stable,
    ** in place, __lt__ on instances. */
    bool descending = false;
    if (arg_count > 1)
        RT_ERROR("TypeError: sort() takes at most 1 positional argument (%d given)", arg_count);
    if (arg_count >= 1 && is_string(args[0]) && as_string(args[0])->length == 4 && memcmp(as_string(args[0])->chars, "desc", 4) == 0)
        descending = true;
    Value keyfn = val_nil();
    if (kwmap)
    {
        bool found;
        Value v = map_get(kwmap, val_obj((Obj *)make_string("reverse")), &found);
        if (found && is_truthy_full(v)) descending = true;
        v = map_get(kwmap, val_obj((Obj *)make_string("key")), &found);
        if (found) keyfn = v;
    }
    if (arr_count(arr) > 1)
    {
        SAVE_IP();
        if (!sort_list(arr, keyfn, descending))
            ERROR_EXIT();
        LOAD_STATE();
    }
    R[base] = val_nil();
    break;
}
case ARR_INDEX_OF:
case ARR_INDEX:
{
    /* arr.index_of(val) → index or -1; arr.index(val) → ValueError when missing */
    if (arg_count != 1)
    {
        RT_ERROR("TypeError: %s() takes exactly one argument (no start/end: search a slice, xs[i:].index(v) + i)",
                 vm_method == ARR_INDEX ? "index" : "index_of");
    }
    const auto found = array_find(arr, args[0]);
    ZEN_KEY_CHECK();
    if (__builtin_expect(found < 0 && vm_method == ARR_INDEX, 0))
    {
        SAVE_IP();
        ct::String text;
        zen_append_value(this, text, args[0], true);
        if (had_error_)
            ERROR_EXIT();
        RT_ERROR("ValueError: %s is not in list", text.c_str());
    }
    R[base] = val_int(found);
    break;
}
case ARR_DUMP:
{
    /* arr.dump() → pretty-print contents recursively */
    dump_value_rec(receiver, 0);
    putchar('\n');
    R[base] = val_nil();
    break;
}
/* ---- Python list methods ---- */
case ARR_COUNT:
{
    if (arg_count != 1) RT_ERROR("count() expects 1 argument");
    int32_t n = 0;
    for (int32_t k = 0; k < arr_count(arr); k++)
        if (values_deep_equal(arr->data[k], args[0])) n++;
    ZEN_KEY_CHECK();
    R[base] = val_int(n);
    break;
}
case ARR_EXTEND:
{
    if (arg_count != 1) RT_ERROR("extend() expects 1 argument");
    if (!is_array(args[0]) && !is_string(args[0]))
        RT_ERROR("TypeError: extend() takes a list or a string; for a range or another iterable use xs.extend(list(it))");
    list_extend(&gc_, arr, args[0]);
    R[base] = val_nil();
    break;
}
case ARR_COPY:
{
    NO_ARGS();
    gc_pause(&gc_);
    ObjArray *copy = new_array(&gc_);
    if (arr_count(arr) > 0)
        array_push_n(&gc_, copy, arr->data, arr_count(arr));
    gc_resume(&gc_);
    R[base] = val_obj((Obj *)copy);
    break;
}
default:
{
    RT_ERROR("'list' object has no attribute '%s'", mname);
}
}
