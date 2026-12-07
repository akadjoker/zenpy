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
                if (arg_count < 1)
                    RT_ERROR("%s.%s() needs the instance as its first argument",
                             as_class(receiver)->name->chars, mname);
                /* the method reads its fields by the class's slots: another class's instance would get them wrong */
                if (is_instance(args[0]) && !class_is_or_inherits(as_instance(args[0])->klass, as_class(receiver)))
                    RT_ERROR("TypeError: %s.%s() needs an instance of %s as self, got %s", as_class(receiver)->name->chars,
                             mname, as_class(receiver)->name->chars, as_instance(args[0])->klass->name->chars);
                SAVE_IP();
                Value bound = val_obj((Obj *)new_bound_method(&gc_, args[0], fn));
                R[base] = bound;
                kwargs_ = kwmap;
                Value result = call_fn(bound, args + 1, arg_count - 1);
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
                RT_ERROR("AttributeError: '%s' object has no attribute '%s'", zen_type_name_of(receiver), mname);
            }
