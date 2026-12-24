/*
** native_keywords.cpp — keyword arguments for natives and the methods of the builtin types.
**
** The compiler hands `f(x, name=v)` to a native as a trailing map. A native either reads it
** itself (vm->kwargs()) or names its parameters here, in which case the values are moved to
** their positions before the call. A keyword nobody takes is a TypeError, never ignored.
**
** Spec syntax: "name" is required, "name=default" is optional (default: None, True, False, an
** integer or 'text'), "name~" is accepted and dropped. A leading '*' means the native reads
** vm->kwargs() itself and only the listed names are valid.
*/
#include "zen/vm.h"
#include "text_internal.h"
#include <string.h>
#include <stdlib.h>

namespace zen
{
    namespace
    {
        struct KwSpec
        {
            const char *name;
            const char *params;
        };

        const KwSpec kSpecs[] = {
            {"int", "x,base=10"},
            {"print", "*sep,end,file,flush"},
            {"round", "number,ndigits=None"},
            {"sum", "iterable,start=0"},
            {"str", "object"},
            {"pow", "base,exp,mod=None"},
            {"open", "file,mode='r',buffering~,encoding~,errors~,newline=None"},
            {"sorted", "*key,reverse"},
            {"min", "*key,default"},
            {"max", "*key,default"},
            {"enumerate", "*start"},
            {"zip", "*strict"},
            {"getenv", "key,default=None"},
            {"makedirs", "name,exist_ok=False"},
            {"walk", "top,topdown=True,onerror=None,followlinks=False"},
            {"merge", "*key,reverse"},
            {"strptime", "string,format='%a %b %d %H:%M:%S %Y'"},
            {"nlargest", "n,iterable,key=None"},
            {"nsmallest", "n,iterable,key=None"},
            {"str.splitlines", "keepends=False"},
            {"str.expandtabs", "tabsize=8"},
            {"str.replace", "old,new,count=-1"},
            {"str.encode", "encoding='utf-8',errors~"},
            {"list.sort", "*key,reverse"},
            {"str.split", "*sep,maxsplit"},
            {"str.rsplit", "*sep,maxsplit"},
            {"str.format", "*"},
            {"dict.update", "*"},
        };

        struct Param
        {
            const char *name;
            int name_len;
            const char *dflt; /* nullptr = required */
            int dflt_len;
            bool dropped;
        };

        int parse_spec(const char *spec, Param *out, int max)
        {
            int n = 0;
            const char *p = spec;
            while (*p && n < max)
            {
                const char *end = p;
                bool quoted = false;
                while (*end && (quoted || *end != ','))
                {
                    if (*end == '\'')
                        quoted = !quoted;
                    end++;
                }
                Param &pr = out[n++];
                pr.name = p;
                pr.dflt = nullptr;
                pr.dflt_len = 0;
                pr.dropped = false;
                const char *q = p;
                while (q < end && *q != '=' && *q != '~')
                    q++;
                pr.name_len = (int)(q - p);
                if (q < end && *q == '~')
                    pr.dropped = true;
                else if (q < end && *q == '=')
                {
                    pr.dflt = q + 1;
                    pr.dflt_len = (int)(end - q - 1);
                }
                p = *end ? end + 1 : end;
            }
            return n;
        }

        Value default_value(VM *vm, const Param &p)
        {
            const char *d = p.dflt;
            int n = p.dflt_len;
            if (n == 4 && memcmp(d, "None", 4) == 0)
                return val_nil();
            if (n == 4 && memcmp(d, "True", 4) == 0)
                return val_bool(true);
            if (n == 5 && memcmp(d, "False", 5) == 0)
                return val_bool(false);
            if (n >= 2 && d[0] == '\'')
                return val_obj((Obj *)vm->make_string(d + 1, n - 2));
            return val_int(strtoll(d, nullptr, 10));
        }

        bool name_equals(const Param &p, ObjString *s)
        {
            return p.name_len == s->length && memcmp(p.name, s->chars, (size_t)p.name_len) == 0;
        }
    } /* namespace */

    /* 1: the keywords were moved into args (*nargs updated); 2: the native reads them itself;
    ** 0: error set. */
    int VM::bind_native_keywords(const char *qname, Value *args, int *nargs_io, ObjMap *kw, const Value *stack_end)
    {
        const char *shown = strrchr(qname, '.');
        shown = shown ? shown + 1 : qname;
        const KwSpec *spec = nullptr;
        for (const KwSpec &s : kSpecs)
            if (strcmp(s.name, qname) == 0)
            {
                spec = &s;
                break;
            }

        Param params[12];
        int np = 0;
        bool aware = false;
        if (spec)
        {
            const char *text = spec->params;
            if (*text == '*')
            {
                aware = true;
                text++;
            }
            np = parse_spec(text, params, 12);
        }
        else
            aware = true; /* unknown to the table: the native either reads vm->kwargs() or it is an error afterwards */

        if (aware)
        {
            if (spec)
            {
                if (spec->params[0] == '*' && spec->params[1] == 0)
                    return 2;
                for (int32_t mi = 0; mi < kw->capacity; mi++)
                {
                    if (kw->nodes[mi].hash == 0xFFFFFFFFu)
                        continue;
                    Value key = kw->nodes[mi].key;
                    bool known = false;
                    for (int i = 0; i < np && is_string(key); i++)
                        known |= name_equals(params[i], as_string(key));
                    if (!known)
                    {
                        runtime_error("TypeError: %s() got an unexpected keyword argument '%s'", shown,
                                      is_string(key) ? as_string(key)->chars : "?");
                        return 0;
                    }
                }
            }
            return 2;
        }

        const int given = *nargs_io;
        if (args + np + 1 > stack_end)
        {
            runtime_error("stack overflow (data)");
            return 0;
        }
        int used = 0;
        int last = given;
        for (int i = 0; i < np; i++)
        {
            bool found = false;
            ObjString *key = make_string(params[i].name, params[i].name_len);
            Value v = map_get(kw, val_obj((Obj *)key), &found);
            if (i < given)
            {
                if (found)
                {
                    runtime_error("TypeError: %s() got multiple values for argument '%s'", shown, key->chars);
                    return 0;
                }
                continue;
            }
            if (found)
            {
                used++;
                if (params[i].dropped)
                    continue;
                args[i] = v;
                last = i + 1;
            }
        }
        if (used < kw->count)
        {
            for (int32_t mi = 0; mi < kw->capacity; mi++)
            {
                if (kw->nodes[mi].hash == 0xFFFFFFFFu)
                    continue;
                Value key = kw->nodes[mi].key;
                bool known = false;
                for (int i = 0; i < np && is_string(key); i++)
                    known |= name_equals(params[i], as_string(key));
                if (!known)
                {
                    runtime_error("TypeError: %s() got an unexpected keyword argument '%s'", shown,
                                  is_string(key) ? as_string(key)->chars : "?");
                    return 0;
                }
            }
        }
        /* gaps below the last given keyword take their defaults */
        for (int i = given; i < last; i++)
        {
            bool found = false;
            ObjString *key = make_string(params[i].name, params[i].name_len);
            map_get(kw, val_obj((Obj *)key), &found);
            if (found && !params[i].dropped)
                continue;
            if (params[i].dflt)
                args[i] = default_value(this, params[i]);
            else if (params[i].dropped)
                args[i] = val_nil();
            else
            {
                runtime_error("TypeError: %s() missing required argument '%.*s'", shown, params[i].name_len, params[i].name);
                return 0;
            }
        }
        /* a required parameter nobody gave */
        for (int i = last; i < np; i++)
        {
            if (params[i].dflt || params[i].dropped)
                continue;
            if (i < given)
                continue;
            runtime_error("TypeError: %s() missing required argument '%.*s'", shown, params[i].name_len, params[i].name);
            return 0;
        }
        *nargs_io = last;
        return 1;
    }

    /* The key into the table for a method of a builtin type. */
    const char *VM::builtin_type_prefix(Value receiver)
    {
        if (is_string(receiver)) return "str.";
        if (is_array(receiver)) return "list.";
        if (is_map(receiver)) return "dict.";
        if (is_set(receiver)) return "set.";
        if (is_buffer(receiver)) return "buffer.";
        if (is_vec(receiver)) return "vec.";
        return "";
    }

    /* A method of a builtin type called with keywords. 1: bound (kw handled); 2: the method reads
    ** the map itself; 0: error. */
    int VM::bind_method_keywords(Value receiver, const char *mname, Value *args, int *nargs_io, ObjMap *kw,
                                 const Value *stack_end)
    {
        if (is_closure(receiver)) /* f.name(k=v): relay_function_call hands the map on */
            return 2;
        char qname[96];
        const char *prefix = builtin_type_prefix(receiver);
        const size_t pl = strlen(prefix), ml = strlen(mname);
        if (pl + ml >= sizeof(qname))
            return bind_native_keywords(mname, args, nargs_io, kw, stack_end);
        memcpy(qname, prefix, pl);
        memcpy(qname + pl, mname, ml + 1);
        bool listed = false;
        for (const KwSpec &s : kSpecs)
            listed |= strcmp(s.name, qname) == 0;
        if (!listed && !builtin_type_has_method(receiver, mname))
        {
            runtime_error("AttributeError: '%s' object has no attribute '%s'", zen_type_name(receiver), mname);
            return 0;
        }
        if (!listed)
        {
            ObjString *first = nullptr;
            for (int32_t mi = 0; mi < kw->capacity && !first; mi++)
                if (kw->nodes[mi].hash != 0xFFFFFFFFu && is_string(kw->nodes[mi].key))
                    first = as_string(kw->nodes[mi].key);
            runtime_error("TypeError: %s%s() got an unexpected keyword argument '%s'", prefix, mname,
                          first ? first->chars : "?");
            return 0;
        }
        return bind_native_keywords(qname, args, nargs_io, kw, stack_end);
    }
} /* namespace zen */
