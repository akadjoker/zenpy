/*
** invoke_chain.inl — OP_INVOKE on a receiver that is not a script instance: array, string,
** map, set, buffer, vector, class, else an error. Included once, in OP_INVOKE's final else;
** OP_INVOKE_N and the slow path of OP_INVOKE_VT reach it through op_invoke_entry.
*/
            /* list, dict and set methods save ip first: a user __eq__ or __hash__ can raise inside them */
            if (is_array(receiver))
            {
                SAVE_IP();
#include "invoke_array.inl"
            }
            else if (is_string(receiver))
            {
#include "invoke_string.inl"
            }
            else if (is_map(receiver))
            {
                SAVE_IP();
#include "invoke_map.inl"
                ZEN_KEY_CHECK();
            }
            else if (is_set(receiver))
            {
                SAVE_IP();
#include "invoke_set.inl"
                ZEN_KEY_CHECK();
            }
            else if (is_buffer(receiver))
            {
#include "invoke_buffer.inl"
            }
            else if (is_vec(receiver))
            {
#include "invoke_vec.inl"
            }
            else if (is_class(receiver))
            {
                /* Cls.method(obj, ...): the class's own function, with the
                ** instance passed by hand — `Base.__init__(self, x)`. */
                Value fn;
                if (!find_method_in_chain(as_class(receiver), method, &fn))
                    RT_ERROR("class '%s' has no method '%s'", as_class(receiver)->name->chars, mname);
                if (is_free_method(fn)) /* made by a decorator: called with the arguments as they are */
                {
                    int count;
                    SAVE_IP();
                    if (!prepare_call(fn, free_method_kind(fn) == 2 ? &receiver : nullptr, &R[base], arg_count, kwmap,
                                      fiber->stack_end, &count))
                    {
                        if (had_error_)
                            ERROR_EXIT();
                        RT_ERROR("'%s.%s' is not callable", as_class(receiver)->name->chars, mname);
                    }
                    call_a = base;
                    call_nargs = count;
                    call_nresults = nresults;
                    goto op_call_shared;
                }
                if (is_closure(fn) && as_closure(fn)->func->method_kind != 0)
                {
                    /* @staticmethod / @classmethod: the class goes in R0, every argument is an argument */
                    SAVE_IP();
                    int n = arg_count;
                    if (kwmap) /* a script function names its keyword arguments here, as OP_CALL does */
                    {
                        if (!bind_keyword_args(as_closure(fn)->func, args, &n, kwmap, fiber->stack_end))
                            ERROR_EXIT();
                        kwmap = nullptr;
                    }
                    Value bound = val_obj((Obj *)new_bound_method(&gc_, receiver, fn));
                    R[base] = bound;
                    Value result = call_fn(bound, args, n);
                    kwargs_ = nullptr;
                    if (had_error_)
                        ERROR_EXIT();
                    LOAD_STATE();
                    R[base] = result;
                    for (int ri = 1; ri < nresults; ri++)
                        R[base + ri] = val_nil_bare();
                }
                else
                {
                if (arg_count < 1)
                    RT_ERROR("%s.%s() needs the instance as its first argument",
                             as_class(receiver)->name->chars, mname);
                /* the method reads its fields by the class's slots: another class's instance would get them wrong */
                if (is_instance(args[0]) && !class_is_or_inherits(as_instance(args[0])->klass, as_class(receiver)))
                    RT_ERROR("TypeError: %s.%s() needs an instance of %s as self, got %s", as_class(receiver)->name->chars,
                             mname, as_class(receiver)->name->chars, as_instance(args[0])->klass->name->chars);
                SAVE_IP();
                int n = arg_count - 1;
                if (kwmap && is_closure(fn)) /* bug 182: the keywords were left for natives only, a script method lost them */
                {
                    if (!bind_keyword_args(as_closure(fn)->func, args + 1, &n, kwmap, fiber->stack_end))
                        ERROR_EXIT();
                    kwmap = nullptr;
                }
                Value bound = val_obj((Obj *)new_bound_method(&gc_, args[0], fn));
                R[base] = bound;
                Value result = kwmap && is_native(fn)
                                   ? call_native_from_cpp(as_native(fn), args[0], args + 1, n, true, false, kwmap)
                                   : call_fn(bound, args + 1, n);
                if (had_error_)
                    ERROR_EXIT();
                LOAD_STATE();
                R[base] = result;
                for (int ri = 1; ri < nresults; ri++)
                    R[base + ri] = val_nil_bare();
                }
            }
            else
            {
                /* int, float, range and the types themselves (str.lower(s)); the tables above jump here for a name they
                ** do not have and for the forms outside their fast case (builtin_methods.cpp) */
            op_invoke_extra:
                SAVE_IP();
                Value extra;
                const int done = is_fiber(receiver) ? generator_method(as_fiber(receiver), mname, args, arg_count, &extra)
                                                    : zen_extra_method(this, receiver, mname, args, arg_count, &extra);
                if (done < 0)
                    ERROR_EXIT();
                if (done == 0)
                    RT_ERROR("AttributeError: '%s' object has no attribute '%s'", zen_type_name_of(receiver), mname);
                LOAD_STATE();
                R[base] = extra;
            }
