/*
** invoke_prologue.inl — the head of OP_INVOKE and OP_INVOKE_N: decodes the two words
** (base, arg_count, nresults, sel_slot, name_ki, receiver, method, args), takes a keyword
** map and a spread out of the arguments, marks string arguments shared. Included once, at
** op_invoke_entry; invoke_nresults is set by the opcode.
*/
            uint32_t i = *ip;
            uint8_t base = ZEN_A(i);
            int arg_count = ZEN_B(i);
            uint8_t nresults = (uint8_t)invoke_nresults;
            uint32_t word2 = *(++ip); /* packed: (selector_slot << 16) | name_ki */
            uint16_t sel_slot = (uint16_t)(word2 >> 16);
            uint16_t name_ki = (uint16_t)(word2 & 0xFFFF);
            Value receiver = R[base];
            ObjString *method = as_string(K[name_ki]);
            const char *mname = method->chars;
            Value *args = &R[base + 1];

            /* A keyword map (bit 6) is taken out before the spread is
            ** unpacked: unpacking would run over its slot. */
            ObjMap *kwmap = nullptr;
            if (__builtin_expect(arg_count & 0x40, 0))
            {
                const int slots = arg_count & 0x3F;
                kwmap = as_map(args[slots - 1]);
                arg_count = (arg_count & 0x80) | (slots - 1);

                /* A method of a builtin type with keywords: bound to positions or refused,
                ** unless the method reads the map itself (split, format, sort). */
                if (!is_instance(receiver) && !is_class(receiver) &&
                    (!is_map(receiver) || (!as_map(receiver)->is_module && map_method(sel_slot) != MAP_NONE)))
                {
                    SAVE_IP();
                    int kst = bind_method_keywords(receiver, mname, args, &arg_count, kwmap, fiber->stack_end);
                    if (kst == 0)
                        ERROR_EXIT();
                    if (kst == 1)
                        kwmap = nullptr;
                }
            }

            /* `obj.m(a, *xs)`: B has bit 7 set and counts the spread list
            ** as one argument. Unpack it in place, exactly as OP_CALL does
            ** for a free function. */
            if (__builtin_expect(arg_count & 0x80, 0))
            {
                int fixed = (arg_count & 0x7F) - 1;
                Value spread_val = args[fixed];
                SPREAD_AS_LIST(spread_val)
                ObjArray *arr = as_array(spread_val);
                int arr_len = arr_count(arr);
                if (args + fixed + arr_len > fiber->stack_end)
                {
                    RT_ERROR("stack overflow (data)");
                }
                for (int si = 0; si < arr_len; si++)
                    args[fixed + si] = arr->data[si];
                arg_count = fixed + arr_len;
                if (!cover_spread(fiber, frame, args + arg_count, kwmap))
                    RT_ERROR("stack overflow (data)");
            }

            /* Mark string args as shared — matches OP_CALL behaviour */
            for (int ai = 0; ai < arg_count; ai++) {
                if (__builtin_expect(is_string(args[ai]), 0))
                    args[ai].as.obj->flags |= OBJ_FLAG_SHARED;
            }
