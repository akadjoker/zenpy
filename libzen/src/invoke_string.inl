/*
** invoke_string.inl — String method dispatch for OP_INVOKE.
** Included inside CASE(OP_INVOKE) when receiver is OBJ_STRING.
**
** Available variables: base, arg_count, receiver, mname, mlen, args, R, K,
** sel_slot (compile-time-resolved method selector — see BuiltinSelectors in
** vm.h and docs/plano-selector-dispatch-builtins.md).
**
** Dispatches on sel_slot instead of comparing mname against a chain of
** literals: same idea as the class-vtable path just above, applied to a
** builtin receiver. A handful of methods share one case (aliases, or names
** that only differ in a small runtime flag) — those re-check sel_slot
** against the specific BuiltinSelectors field instead of re-comparing the
** name string, which is what the pre-switch version did via STR_METHOD().
*/

ObjString *str = as_string(receiver);

const uint8_t vm_method = str_method(sel_slot);
switch (vm_method)
{
case STR_LEN:
{
    R[base] = val_int(str->length);
    break;
}
case STR_SUB:
{
    /* str.sub(start, end?) → substring [start, end) */
    int32_t slen = str->length;
    int32_t start = 0, end = slen;
    if (arg_count >= 1 && is_int(args[0]))
        start = args[0].as.integer;
    if (arg_count >= 2 && is_int(args[1]))
        end = args[1].as.integer;
    if (start < 0)
        start += slen;
    if (end < 0)
        end += slen;
    if (start < 0)
        start = 0;
    if (end > slen)
        end = slen;
    if (start >= end)
        R[base] = val_obj((Obj *)create_string(&gc_, "", 0));
    else
        R[base] = val_obj((Obj *)create_string(&gc_, str->chars + start, end - start));
    break;
}
case STR_FIND:
{
    /* str.find(needle[, start]) → index or -1 */
    if ((unsigned)(arg_count - 1) > 1u || !is_string(args[0]))
    {
        RT_ERROR("find() expects (sub[, start])");
    }
    ObjString *needle = as_string(args[0]);
    int start_at = (arg_count >= 2 && is_int(args[1])) ? (int)args[1].as.integer : 0;
    if (start_at < 0) start_at += str->length;
    if (start_at < 0) start_at = 0;
    if (start_at > str->length)
    {
        R[base] = val_int(-1);
    }
    else if (needle->length == 0)
    {
        R[base] = val_int(start_at);
    }
    else
    {
        const char *found = find_sep(str->chars + start_at, str->length - start_at, needle->chars, needle->length);
        R[base] = found ? val_int((int64_t)(found - str->chars)) : val_int(-1);
    }
    break;
}
case STR_UPPER:
{
    /* str.upper() → new uppercase string */
    NO_ARGS();
    char *buf = (char *)checked(malloc(str->length), (size_t)(str->length));
    for (int si = 0; si < str->length; si++)
        buf[si] = (str->chars[si] >= 'a' && str->chars[si] <= 'z') ? str->chars[si] - 32 : str->chars[si];
    R[base] = val_obj((Obj *)create_string(&gc_, buf, str->length));
    free(buf);
    break;
}
case STR_LOWER:
{
    /* str.lower() → new lowercase string */
    NO_ARGS();
    char *buf = (char *)checked(malloc(str->length), (size_t)(str->length));
    for (int si = 0; si < str->length; si++)
        buf[si] = (str->chars[si] >= 'A' && str->chars[si] <= 'Z') ? str->chars[si] + 32 : str->chars[si];
    R[base] = val_obj((Obj *)create_string(&gc_, buf, str->length));
    free(buf);
    break;
}
case STR_SPLIT:
case STR_RSPLIT:
{
    ObjString *sep;
    int maxsplit;
    SAVE_IP();
    if (!split_arguments(this, mname, args, arg_count, kwmap, &sep, &maxsplit))
        ERROR_EXIT();
    if (sep && sep->length == 0)
        RT_ERROR("ValueError: empty separator");
    if (vm_method == STR_SPLIT)
        R[base] = val_obj((Obj *)string_split(&gc_, str, sep, maxsplit));
    else
        R[base] = val_obj((Obj *)string_rsplit(&gc_, str, sep, maxsplit));
    break;
}
case STR_TRIM:
case STR_STRIP:
case STR_LSTRIP:
case STR_RSTRIP:
{
    /* str.strip() → whitespace; str.strip(chars) → any of those characters */
    const bool left = vm_method != STR_RSTRIP, right = vm_method != STR_LSTRIP;
    const char *set = " \t\n\r\v\f";
    int set_len = left && right ? 6 : 4;
    if (arg_count >= 1 && is_string(args[0]))
    {
        set = as_string(args[0])->chars;
        set_len = as_string(args[0])->length;
    }
    else if (arg_count >= 1 && !is_nil(args[0]))
        RT_ERROR("TypeError: %s arg must be None or str", !right ? "lstrip" : !left ? "rstrip" : "strip");
    int start = 0, end = str->length;
    while (left && start < end && memchr(set, str->chars[start], (size_t)set_len))
        start++;
    while (right && end > start && memchr(set, str->chars[end - 1], (size_t)set_len))
        end--;
    R[base] = val_obj((Obj *)create_string(&gc_, str->chars + start, end - start));
    break;
}
#define STR_SIZE_OK(n64)                                          \
    do                                                            \
    {                                                             \
        const int64_t str_size_ = (n64);                          \
        if (str_size_ > 0x7FFFFFFF || str_size_ < 0)              \
            RT_ERROR("MemoryError: string too large");                   \
        SAVE_IP();                                                \
        if (!check_alloc((size_t)str_size_))                      \
            ERROR_EXIT();                                         \
    } while (0)
case STR_REPLACE:
{
    /* str.replace(old, new[, count]) → new string with occurrences replaced */
    if ((unsigned)(arg_count - 2) > 1u || !is_string(args[0]) || !is_string(args[1]))
    {
        RT_ERROR("replace() expects (old, new[, count])");
    }
    int64_t replace_limit = (arg_count >= 3 && is_int(args[2])) ? args[2].as.integer : -1;
    ObjString *old_s = as_string(args[0]);
    ObjString *new_s = as_string(args[1]);
    if (old_s->length == 0)
    {
        /* before every character and at the end */
        int64_t places = 1;
        for (int k = 0; k < str->length; k++)
            places += k == 0 || (str->chars[k] & 0xC0) != 0x80;
        if (str->length == 0)
            places = 1;
        if (replace_limit >= 0 && places > replace_limit)
            places = replace_limit;
        const int64_t new_len64 = (int64_t)str->length + places * new_s->length;
        STR_SIZE_OK(new_len64);
        ObjString *res = new_string_uninit(&gc_, (int)new_len64);
        char *wp = res->chars;
        int64_t put = 0;
        for (int k = 0; k <= str->length; k++)
        {
            if (put < places && (k == 0 || k == str->length || (str->chars[k] & 0xC0) != 0x80))
            {
                memcpy(wp, new_s->chars, (size_t)new_s->length);
                wp += new_s->length;
                put++;
            }
            if (k < str->length)
                *wp++ = str->chars[k];
        }
        R[base] = val_obj((Obj *)res);
    }
    else
    {
        /* Count occurrences first */
        int occurrences = 0;
        const char *sp = str->chars;
        const char *ep = str->chars + str->length;
        while (sp < ep)
        {
            const char *f = find_sep(sp, ep - sp, old_s->chars, old_s->length);
            if (!f)
                break;
            occurrences++;
            sp = f + old_s->length;
        }
        if (replace_limit >= 0 && occurrences > (int)replace_limit)
            occurrences = (int)replace_limit;
        if (occurrences == 0)
        {
            R[base] = receiver;
        }
        else
        {
            int replaced = 0;
            const int64_t new_len64 = (int64_t)str->length + (int64_t)occurrences * ((int64_t)new_s->length - old_s->length);
            STR_SIZE_OK(new_len64);
            ObjString *res = new_string_uninit(&gc_, (int)new_len64);
            char *wp = res->chars;
            sp = str->chars;
            while (sp < ep)
            {
                const char *f = replaced < occurrences ? find_sep(sp, ep - sp, old_s->chars, old_s->length) : nullptr;
                if (!f)
                {
                    memcpy(wp, sp, ep - sp);
                    wp += (ep - sp);
                    break;
                }
                memcpy(wp, sp, f - sp);
                wp += (f - sp);
                memcpy(wp, new_s->chars, new_s->length);
                wp += new_s->length;
                sp = f + old_s->length;
                replaced++;
            }
            R[base] = val_obj((Obj *)res);
        }
    }
    break;
}
case STR_STARTS_WITH:
case STR_STARTSWITH:
{
    if (arg_count != 1 || !is_string(args[0]))
    {
        if (arg_count == 1 && is_array(args[0]))
            RT_ERROR("TypeError: startswith() takes one string, not a tuple of them; test each with 'or' or any(s.startswith(p) for p in ps)");
        RT_ERROR("TypeError: startswith() takes one string argument (no start/end)");
    }
    ObjString *prefix = as_string(args[0]);
    bool match = (prefix->length <= str->length) &&
                 (memcmp(str->chars, prefix->chars, prefix->length) == 0);
    R[base] = val_bool(match);
    break;
}
case STR_ENDS_WITH:
case STR_ENDSWITH:
{
    if (arg_count != 1 || !is_string(args[0]))
    {
        if (arg_count == 1 && is_array(args[0]))
            RT_ERROR("TypeError: endswith() takes one string, not a tuple of them; test each with 'or' or any(s.endswith(p) for p in ps)");
        RT_ERROR("TypeError: endswith() takes one string argument (no start/end)");
    }
    ObjString *suffix = as_string(args[0]);
    bool match = (suffix->length <= str->length) &&
                 (memcmp(str->chars + str->length - suffix->length, suffix->chars, suffix->length) == 0);
    R[base] = val_bool(match);
    break;
}
case STR_CHAR_AT:
{
    /* str.char_at(idx) → single-char string */
    if (arg_count != 1 || !is_int(args[0]))
    {
        RT_ERROR("char_at() expects an integer");
    }
    int64_t idx = args[0].as.integer;
    if (idx < 0 || idx >= str->length)
    {
        R[base] = val_nil();
    }
    else
    {
        R[base] = val_obj((Obj *)create_string(&gc_, &str->chars[idx], 1));
    }
    break;
}
case STR_BYTE_AT:
{
    /* str.byte_at(idx) → integer byte value */
    if (arg_count != 1 || !is_int(args[0]))
    {
        RT_ERROR("byte_at() expects an integer");
    }
    int64_t idx = args[0].as.integer;
    if (idx < 0 || idx >= str->length)
    {
        R[base] = val_int(0);
    }
    else
    {
        R[base] = val_int((uint8_t)str->chars[idx]);
    }
    break;
}
case STR_REPEAT:
{
    /* str.repeat(n) → string repeated n times */
    if (arg_count != 1 || !is_int(args[0]))
    {
        RT_ERROR("repeat() expects an integer");
    }
    const int64_t n = args[0].as.integer;
    if (n <= 0 || str->length == 0)
    {
        R[base] = val_obj((Obj *)create_string(&gc_, "", 0));
        break;
    }
    /* n was cut to 32 bits and the length could wrap: a short buffer, then n copies into it */
    int64_t new_len;
    if (__builtin_mul_overflow((int64_t)str->length, n, &new_len) || new_len > 0x7FFFFFFF)
    {
        RT_ERROR("MemoryError: string repetition too large");
    }
    char *buf = (char *)checked(malloc((size_t)new_len), (size_t)((size_t)new_len));
    if (!buf)
    {
        RT_ERROR("MemoryError: string repetition too large");
    }
    for (int64_t ri = 0; ri < n; ri++)
        memcpy(buf + ri * str->length, str->chars, (size_t)str->length);
    R[base] = val_obj((Obj *)create_string(&gc_, buf, (int)new_len));
    free(buf);
    break;
}
case STR_COUNT:
{
    /* str.count(needle) → number of non-overlapping occurrences */
    if (arg_count != 1 || !is_string(args[0]))
    {
        RT_ERROR("count() expects a string");
    }
    ObjString *needle = as_string(args[0]);
    if (needle->length == 0)
    {
        R[base] = val_int(str->length + 1);
        break;
    }
    int32_t cnt = 0;
    const char *sp = str->chars;
    const char *ep = str->chars + str->length;
    while (sp < ep)
    {
        const char *f = find_sep(sp, ep - sp, needle->chars, needle->length);
        if (!f)
            break;
        cnt++;
        sp = f + needle->length;
    }
    R[base] = val_int(cnt);
    break;
}
case STR_PAD_LEFT:
{
    /* str.pad_left(width [, char=' ']) → right-justify string in field of width */
    if ((unsigned)(arg_count - 1) > 1u || !is_int(args[0]))
    {
        RT_ERROR("pad_left() expects (width[, char])");
    }
    int32_t width = (int32_t)args[0].as.integer;
    char pad_ch = ' ';
    if (arg_count >= 2 && is_string(args[1]) && as_string(args[1])->length > 0)
        pad_ch = as_string(args[1])->chars[0];
    int32_t pad = width - str->length;
    if (pad <= 0)
    {
        R[base] = receiver;
        break;
    }
    char *buf = (char *)checked(malloc(width), (size_t)(width));
    memset(buf, pad_ch, pad);
    memcpy(buf + pad, str->chars, str->length);
    R[base] = val_obj((Obj *)create_string(&gc_, buf, width));
    free(buf);
    break;
}
case STR_PAD_RIGHT:
{
    /* str.pad_right(width [, char=' ']) → left-justify string in field of width */
    if ((unsigned)(arg_count - 1) > 1u || !is_int(args[0]))
    {
        RT_ERROR("pad_right() expects (width[, char])");
    }
    int32_t width = (int32_t)args[0].as.integer;
    char pad_ch = ' ';
    if (arg_count >= 2 && is_string(args[1]) && as_string(args[1])->length > 0)
        pad_ch = as_string(args[1])->chars[0];
    int32_t pad = width - str->length;
    if (pad <= 0)
    {
        R[base] = receiver;
        break;
    }
    char *buf = (char *)checked(malloc(width), (size_t)(width));
    memcpy(buf, str->chars, str->length);
    memset(buf + str->length, pad_ch, pad);
    R[base] = val_obj((Obj *)create_string(&gc_, buf, width));
    free(buf);
    break;
}
case STR_CONTAINS:
{
    /* str.contains(needle) → bool */
    if (arg_count != 1 || !is_string(args[0]))
    {
        RT_ERROR("contains() expects a string");
    }
    ObjString *needle = as_string(args[0]);
    if (needle->length == 0)
    {
        R[base] = val_bool(true);
        break;
    }
    const char *f = find_sep(str->chars, str->length, needle->chars, needle->length);
    R[base] = val_bool(f != nullptr);
    break;
}
case STR_REVERSE:
{
    /* str.reverse() → reversed string (byte-level, not UTF-8 aware) */
    NO_ARGS();
    char *buf = (char *)checked(malloc(str->length), (size_t)(str->length));
    for (int ri = 0; ri < str->length; ri++)
        buf[ri] = str->chars[str->length - 1 - ri];
    R[base] = val_obj((Obj *)create_string(&gc_, buf, str->length));
    free(buf);
    break;
}
case STR_JOIN:
{
    /* sep.join(iterable) → join elements with sep. Any other iterable (a string,
    ** a set, a dict, a range, a generator) becomes a list first; the GC stays
    ** paused until the result exists, since nothing roots that list. */
    if (arg_count != 1)
    {
        RT_ERROR("TypeError: str.join() takes exactly one argument (%d given)", arg_count);
    }
    gc_pause(&gc_);
    Value join_src = args[0];
    if (!is_array(join_src) && !zen_spread_to_array(this, join_src, &join_src))
    {
        gc_resume(&gc_);
        SAVE_IP();
        ERROR_EXIT();
    }
    ObjArray *arr = as_array(join_src);
    int32_t arr_len = arr_count(arr);
    if (arr_len == 0)
    {
        R[base] = val_obj((Obj *)create_string(&gc_, "", 0));
        gc_resume(&gc_);
        break;
    }
    /* Calculate total length */
    int64_t total64 = 0;
    for (int32_t ji = 0; ji < arr_len; ji++)
    {
        if (!is_string(arr->data[ji]))
        {
            gc_resume(&gc_);
            RT_ERROR("TypeError: sequence item %d: expected str instance, %s found", (int)ji, zen_type_name(arr->data[ji]));
        }
        total64 += as_string(arr->data[ji])->length;
    }
    total64 += (int64_t)str->length * (arr_len - 1); /* separators */
    if (total64 > 0x7FFFFFFF)
    {
        gc_resume(&gc_);
        RT_ERROR("MemoryError: string too large");
    }
    SAVE_IP();
    if (!check_alloc((size_t)total64))
    {
        gc_resume(&gc_);
        ERROR_EXIT();
    }
    int32_t total = (int32_t)total64;
    char *buf = (char *)checked(malloc(total), (size_t)(total));
    char *wp = buf;
    for (int32_t ji = 0; ji < arr_len; ji++)
    {
        if (ji > 0)
        {
            memcpy(wp, str->chars, str->length);
            wp += str->length;
        }
        ObjString *elem = as_string(arr->data[ji]);
        memcpy(wp, elem->chars, elem->length);
        wp += elem->length;
    }
    R[base] = val_obj((Obj *)create_string(&gc_, buf, total));
    free(buf);
    gc_resume(&gc_);
    break;
}
case STR_TITLE:
case STR_CAPITALIZE:
case STR_SWAPCASE:
{
    NO_ARGS();
    bool title = vm_method == STR_TITLE, cap = vm_method == STR_CAPITALIZE;
    gc_pause(&gc_);
    ObjString *out = create_string(&gc_, str->chars, str->length);
    char *p = (char *)out->chars;
    bool start = true;
    for (int k = 0; k < out->length; k++)
    {
        unsigned char ch = (unsigned char)p[k];
        if (title)
            /* a byte of a multi-byte character is part of the word (its case stays) */
            p[k] = (char)(isalpha(ch) ? (start ? toupper(ch) : tolower(ch)) : ch), start = !isalpha(ch) && ch < 0x80;
        else if (cap)
            p[k] = (char)(k == 0 ? toupper(ch) : tolower(ch));
        else
            p[k] = (char)(isupper(ch) ? tolower(ch) : (islower(ch) ? toupper(ch) : ch));
    }
    gc_resume(&gc_);
    R[base] = val_obj((Obj *)out);
    break;
}
case STR_ISALPHA:
case STR_ISDIGIT:
case STR_ISALNUM:
case STR_ISSPACE:
case STR_ISUPPER:
case STR_ISLOWER:
{
    NO_ARGS();
    int kind = vm_method == STR_ISALPHA ? 0 : vm_method == STR_ISDIGIT ? 1 : vm_method == STR_ISALNUM ? 2 : vm_method == STR_ISSPACE ? 3 : vm_method == STR_ISUPPER ? 4 : 5;
    bool ok = str->length > 0, cased = false;
    for (int k = 0; k < str->length && ok; k++)
    {
        unsigned char ch = (unsigned char)str->chars[k];
        switch (kind)
        {
        case 0: ok = isalpha(ch); break;
        case 1: ok = isdigit(ch); break;
        case 2: ok = isalnum(ch); break;
        case 3: ok = isspace(ch); break;
        case 4: ok = !islower(ch); if (isupper(ch)) cased = true; break;
        default: ok = !isupper(ch); if (islower(ch)) cased = true; break;
        }
    }
    if (kind >= 4) ok = ok && cased;
    R[base] = val_bool(ok);
    break;
}
case STR_INDEX:
case STR_RFIND:
case STR_RINDEX:
{
    if (arg_count != 1 || !is_string(args[0]))
        RT_ERROR("%s() expects one string argument", mname);
    ObjString *needle = as_string(args[0]);
    bool from_right = mname[0] == 'r';
    int pos = -1;
    if (needle->length <= str->length)
    {
        if (from_right)
        {
            for (int k = str->length - needle->length; k >= 0; k--)
                if (memcmp(str->chars + k, needle->chars, (size_t)needle->length) == 0) { pos = k; break; }
        }
        else
        {
            const char *found = needle->length == 0 ? str->chars : find_sep(str->chars, str->length, needle->chars, needle->length);
            pos = found ? (int)(found - str->chars) : -1;
        }
    }
    if (pos < 0 && (vm_method == STR_INDEX || vm_method == STR_RINDEX))
        RT_ERROR("substring not found");
    R[base] = val_int(pos);
    break;
}
case STR_CENTER:
case STR_LJUST:
case STR_RJUST:
case STR_ZFILL:
{
    if ((unsigned)(arg_count - 1) > (unsigned)(vm_method != STR_ZFILL) || !is_int(args[0]))
        RT_ERROR("%s() expects a width (and a fill character, except zfill)", mname);
    const int64_t width64 = args[0].as.integer;
    STR_SIZE_OK(width64 > str->length ? width64 : (int64_t)str->length);
    int width = (int)width64;
    char fill = vm_method == STR_ZFILL ? '0' : ' ';
    if (arg_count >= 2)
    {
        if (!is_string(args[1]) || as_string(args[1])->length != 1)
            RT_ERROR("TypeError: %s() fill character must be one byte (zenpy strings are UTF-8 bytes)", mname);
        fill = as_string(args[1])->chars[0];
    }
    /* the width counts characters, as in Python and in f"{s:>8}" */
    int chars = 0;
    for (int k = 0; k < str->length; k++)
        chars += ((unsigned char)str->chars[k] & 0xC0) != 0x80;
    int padn = width > chars ? width - chars : 0;
    int left = vm_method == STR_LJUST ? 0 : (vm_method == STR_RJUST || vm_method == STR_ZFILL) ? padn : padn / 2 + (padn & width & 1); /* CPython's split of an odd padding */
    ObjString *res = new_string_uninit(&gc_, str->length + padn);
    char *p = res->chars;
    int k = 0;
    if (vm_method == STR_ZFILL && str->length > 0 && (str->chars[0] == '-' || str->chars[0] == '+') && padn > 0)
    {
        p[k++] = str->chars[0];
        for (int z = 0; z < padn; z++) p[k++] = '0';
        memcpy(p + k, str->chars + 1, (size_t)str->length - 1);
    }
    else
    {
        for (int z = 0; z < left; z++) p[k++] = fill;
        memcpy(p + k, str->chars, (size_t)str->length);
        k += str->length;
        for (int z = left; z < padn; z++) p[k++] = fill;
    }
    R[base] = val_obj((Obj *)res);
    break;
}
case STR_SPLITLINES:
{
    if (arg_count > 1)
        RT_ERROR("TypeError: splitlines() takes at most 1 argument (%d given)", arg_count);
    const bool keepends = arg_count == 1 && is_truthy_full(args[0]);
    gc_pause(&gc_);
    ObjArray *result = new_array(&gc_);
    R[base] = val_obj((Obj *)result);
    int startp = 0;
    for (int k = 0; k < str->length; k++)
    {
        if (str->chars[k] == '\n' || str->chars[k] == '\r')
        {
            const int line_end = k;
            if (str->chars[k] == '\r' && k + 1 < str->length && str->chars[k + 1] == '\n') k++;
            array_push(&gc_, result,
                       val_obj((Obj *)create_string(&gc_, str->chars + startp, (keepends ? k + 1 : line_end) - startp)));
            startp = k + 1;
        }
    }
    if (startp < str->length)
        array_push(&gc_, result, val_obj((Obj *)create_string(&gc_, str->chars + startp, str->length - startp)));
    gc_resume(&gc_);
    break;
}
case STR_PARTITION:
case STR_RPARTITION:
{
    if (arg_count != 1 || !is_string(args[0]) || as_string(args[0])->length == 0)
        RT_ERROR("%s() expects one non-empty separator", mname);
    ObjString *sep = as_string(args[0]);
    gc_pause(&gc_);
    ObjArray *result = new_array(&gc_);
    R[base] = val_obj((Obj *)result);
    bool right = vm_method == STR_RPARTITION;
    int k = -1;
    if (right) { for (int j = str->length - sep->length; j >= 0; j--) if (memcmp(str->chars + j, sep->chars, (size_t)sep->length) == 0) { k = j; break; } }
    else { const char *f = find_sep(str->chars, str->length, sep->chars, sep->length); k = f ? (int)(f - str->chars) : -1; }
    if (k < 0)
    {
        array_push(&gc_, result, right ? val_obj((Obj *)create_string(&gc_, "", 0)) : receiver);
        array_push(&gc_, result, val_obj((Obj *)create_string(&gc_, "", 0)));
        array_push(&gc_, result, right ? receiver : val_obj((Obj *)create_string(&gc_, "", 0)));
    }
    else
    {
        array_push(&gc_, result, val_obj((Obj *)create_string(&gc_, str->chars, k)));
        array_push(&gc_, result, val_obj((Obj *)sep));
        array_push(&gc_, result, val_obj((Obj *)create_string(&gc_, str->chars + k + sep->length, str->length - k - sep->length)));
    }
    gc_resume(&gc_);
    break;
}
case STR_FORMAT:
{
    SAVE_IP();
    Value formatted = zen_str_format(this, str, args, arg_count, kwmap);
    if (had_error_)
        ERROR_EXIT();
    R[base] = formatted;
    break;
}
default:
{
    RT_ERROR("'str' object has no attribute '%s'", mname);
}
}
