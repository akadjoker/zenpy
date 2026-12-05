/* =========================================================
** format_spec.cpp — the format mini-language: f"{x:>8.2f}", format(x, spec)
** and "{:x}".format(x). One engine for all three.
** ========================================================= */

#include <ct/string.hpp>
#include <cmath>
#include <cstdio>
#include <cstring>
#include "vm.h"
#include "memory.h"
#include "text_internal.h"

namespace zen
{
    namespace
    {
        struct Spec
        {
            char fill[5] = " ";
            int fill_len = 1;
            bool fill_set = false;
            char align = 0;
            char sign = '-';
            bool alt = false;
            bool zero = false;
            int width = -1;
            char group = 0;
            int prec = -1;
            char type = 0;
        };

        int utf8_len(unsigned char lead)
        {
            if (lead < 0x80) return 1;
            if ((lead >> 5) == 0x6) return 2;
            if ((lead >> 4) == 0xE) return 3;
            if ((lead >> 3) == 0x1E) return 4;
            return 1;
        }

        int utf8_count(const char *s, int n)
        {
            int c = 0;
            for (int i = 0; i < n; i++)
                if (((unsigned char)s[i] & 0xC0) != 0x80)
                    c++;
            return c;
        }

        bool is_align(char c) { return c == '<' || c == '>' || c == '^' || c == '='; }

        const char *type_name_of(Value v)
        {
            if (is_nil(v)) return "NoneType";
            if (is_bool(v)) return "bool";
            if (is_int(v)) return "int";
            if (is_float(v)) return "float";
            if (is_vec(v)) return "vector";
            if (is_string(v)) return "str";
            if (is_array(v)) return "list";
            if (is_map(v)) return "dict";
            if (is_set(v)) return "set";
            if (is_instance(v)) return as_instance(v)->klass->name->chars;
            return "object";
        }

        bool parse_spec(VM *vm, Value v, const char *s, int n, Spec &sp)
        {
            int i = 0;
            int first_len = n > 0 ? utf8_len((unsigned char)s[0]) : 1;
            if (n > first_len && is_align(s[first_len]))
            {
                memcpy(sp.fill, s, (size_t)first_len);
                sp.fill[first_len] = 0;
                sp.fill_len = first_len;
                sp.fill_set = true;
                sp.align = s[first_len];
                i = first_len + 1;
            }
            else if (n > 0 && is_align(s[0]))
            {
                sp.align = s[0];
                i = 1;
            }
            if (i < n && (s[i] == '+' || s[i] == '-' || s[i] == ' '))
                sp.sign = s[i++];
            if (i < n && s[i] == 'z')
                i++;
            if (i < n && s[i] == '#')
            {
                sp.alt = true;
                i++;
            }
            if (i < n && s[i] == '0')
            {
                sp.zero = true;
                i++;
            }
            if (i < n && s[i] >= '0' && s[i] <= '9')
            {
                int w = 0;
                while (i < n && s[i] >= '0' && s[i] <= '9')
                {
                    if (w > 100000000)
                    {
                        vm->runtime_error("ValueError: Too many decimal digits in format string");
                        return false;
                    }
                    w = w * 10 + (s[i++] - '0');
                }
                sp.width = w;
            }
            if (i < n && (s[i] == ',' || s[i] == '_'))
                sp.group = s[i++];
            if (i < n && (s[i] == ',' || s[i] == '_'))
            {
                vm->runtime_error("ValueError: Cannot specify both ',' and '_'.");
                return false;
            }
            if (i < n && s[i] == '.')
            {
                i++;
                if (i >= n || s[i] < '0' || s[i] > '9')
                {
                    vm->runtime_error("ValueError: Format specifier missing precision");
                    return false;
                }
                int p = 0;
                while (i < n && s[i] >= '0' && s[i] <= '9')
                {
                    if (p > 100000000)
                    {
                        vm->runtime_error("ValueError: Too many decimal digits in format string");
                        return false;
                    }
                    p = p * 10 + (s[i++] - '0');
                }
                sp.prec = p;
            }
            if (i < n)
            {
                sp.type = s[i++];
                if (i < n)
                {
                    vm->runtime_error("ValueError: Invalid format specifier '%.*s' for object of type '%s'", n, s, type_name_of(v));
                    return false;
                }
            }
            return true;
        }

        /* sign + prefix + digits, padded to the width the spec asks for. */
        void emit_padded(ct::String &out, const Spec &sp, const char *sign, const char *prefix, const char *body, int body_len, char default_align)
        {
            char align = sp.align ? sp.align : default_align;
            const char *fill = sp.fill;
            int fill_len = sp.fill_len;
            static const char zero_fill[2] = "0";
            if (sp.zero && !sp.fill_set)
            {
                fill = zero_fill;
                fill_len = 1;
                if (!sp.align && default_align == '>')
                    align = '=';
            }
            const int sign_len = (int)strlen(sign);
            const int prefix_len = (int)strlen(prefix);
            const int used = sign_len + prefix_len + utf8_count(body, body_len);
            int pad = sp.width > used ? sp.width - used : 0;
            int left = 0, right = 0;
            if (align == '<') right = pad;
            else if (align == '>') left = pad;
            else if (align == '^') { left = pad / 2; right = pad - left; }
            if (align != '=')
                for (int k = 0; k < left; k++) out.append(fill, (size_t)fill_len);
            out.append(sign, (size_t)sign_len);
            out.append(prefix, (size_t)prefix_len);
            if (align == '=')
                for (int k = 0; k < pad; k++) out.append(fill, (size_t)fill_len);
            out.append(body, (size_t)body_len);
            for (int k = 0; k < right; k++) out.append(fill, (size_t)fill_len);
        }

        /* Digits "1234567" -> "1,234,567" (the part before any '.'). */
        void group_digits(ct::String &dst, const char *digits, int n, char sep, int every)
        {
            for (int i = 0; i < n; i++)
            {
                if (i > 0 && (n - i) % every == 0)
                    dst += sep;
                dst += digits[i];
            }
        }

        const char *sign_text(const Spec &sp, bool negative)
        {
            if (negative) return "-";
            if (sp.sign == '+') return "+";
            if (sp.sign == ' ') return " ";
            return "";
        }

        bool format_integer(VM *vm, Value v, const Spec &sp, ct::String &out)
        {
            int64_t iv = to_integer(v);
            const char t = sp.type ? sp.type : 'd';
            if (t == 'c')
            {
                if (sp.sign != '-' || sp.alt || sp.group)
                {
                    vm->runtime_error("ValueError: Sign not allowed with integer format specifier 'c'");
                    return false;
                }
                if (iv < 0 || iv > 0x10FFFF)
                {
                    vm->runtime_error("OverflowError: %%c arg not in range(0x110000)");
                    return false;
                }
                char buf[5];
                int len = 0;
                uint32_t cp = (uint32_t)iv;
                if (cp < 0x80) buf[len++] = (char)cp;
                else if (cp < 0x800) { buf[len++] = (char)(0xC0 | (cp >> 6)); buf[len++] = (char)(0x80 | (cp & 0x3F)); }
                else if (cp < 0x10000) { buf[len++] = (char)(0xE0 | (cp >> 12)); buf[len++] = (char)(0x80 | ((cp >> 6) & 0x3F)); buf[len++] = (char)(0x80 | (cp & 0x3F)); }
                else { buf[len++] = (char)(0xF0 | (cp >> 18)); buf[len++] = (char)(0x80 | ((cp >> 12) & 0x3F)); buf[len++] = (char)(0x80 | ((cp >> 6) & 0x3F)); buf[len++] = (char)(0x80 | (cp & 0x3F)); }
                emit_padded(out, sp, "", "", buf, len, '<');
                return true;
            }
            int base = 10;
            bool upper = false;
            const char *prefix = "";
            switch (t)
            {
            case 'd': case 'n': break;
            case 'b': base = 2; prefix = sp.alt ? "0b" : ""; break;
            case 'o': base = 8; prefix = sp.alt ? "0o" : ""; break;
            case 'x': base = 16; prefix = sp.alt ? "0x" : ""; break;
            case 'X': base = 16; upper = true; prefix = sp.alt ? "0X" : ""; break;
            default: return false;
            }
            if (sp.prec >= 0)
            {
                vm->runtime_error("ValueError: Precision not allowed in integer format specifier");
                return false;
            }
            if (sp.group == ',' && base != 10)
            {
                vm->runtime_error("ValueError: Cannot specify ',' with '%c'.", t);
                return false;
            }
            const bool neg = iv < 0;
            uint64_t mag = neg ? 0 - (uint64_t)iv : (uint64_t)iv;
            char digits[72];
            int nd = 0;
            if (mag == 0) digits[nd++] = '0';
            while (mag)
            {
                const int d = (int)(mag % (uint64_t)base);
                digits[nd++] = (char)(d < 10 ? '0' + d : (upper ? 'A' : 'a') + d - 10);
                mag /= (uint64_t)base;
            }
            for (int a = 0, b = nd - 1; a < b; a++, b--)
            {
                const char tmp = digits[a];
                digits[a] = digits[b];
                digits[b] = tmp;
            }
            ct::String body;
            if (sp.group)
            {
                if (sp.zero && !sp.fill_set && sp.width > 0)
                {
                    const int sign_len = (int)strlen(sign_text(sp, neg));
                    const int pre_len = (int)strlen(prefix);
                    const int every = base == 10 ? 3 : 4;
                    int target = sp.width - sign_len - pre_len;
                    ct::String padded;
                    int cur = nd;
                    while (true)
                    {
                        const int with_sep = cur + (cur - 1) / every;
                        if (with_sep >= target) break;
                        cur++;
                    }
                    for (int k = 0; k < cur - nd; k++) padded += '0';
                    padded.append(digits, (size_t)nd);
                    group_digits(body, padded.c_str(), (int)padded.size(), sp.group, every);
                    if (!body.empty() && body[0] == sp.group)
                        body = ct::String("0") + body;
                }
                else
                    group_digits(body, digits, nd, sp.group, base == 10 ? 3 : 4);
            }
            else
                body.append(digits, (size_t)nd);
            emit_padded(out, sp, sign_text(sp, neg), prefix, body.c_str(), (int)body.size(), '>');
            return true;
        }

        bool format_float(VM *vm, double d, const Spec &sp, ct::String &out)
        {
            char t = sp.type;
            if (t == 'n') t = 'g';
            if (t != 0 && !strchr("eEfFgG%", t))
                return false;
            const bool neg = std::signbit(d);
            const double mag = neg ? -d : d;
            char buf[512];
            ct::String text;
            if (zen_isnan(d) || zen_isinf(d))
            {
                const bool upper = t == 'E' || t == 'F' || t == 'G';
                text = zen_isnan(d) ? (upper ? "NAN" : "nan") : (upper ? "INF" : "inf");
                if (t == '%') text += '%';
                const char *sg = zen_isnan(d) ? sign_text(sp, false) : sign_text(sp, neg);
                emit_padded(out, sp, sg, "", text.c_str(), (int)text.size(), '>');
                return true;
            }
            double value = mag;
            if (t == '%') value *= 100.0;
            int prec = sp.prec;
            if (t == 0)
            {
                if (prec < 0)
                {
                    format_float_py(value, buf, sizeof buf);
                    text = buf;
                }
                else
                {
                    if (prec == 0) prec = 1;
                    snprintf(buf, sizeof buf, "%.*g", prec, value);
                    text = buf;
                    if (!strpbrk(buf, ".en"))
                        text += ".0";
                }
            }
            else
            {
                if (prec < 0) prec = 6;
                char fmt[8];
                int fi = 0;
                fmt[fi++] = '%';
                if (sp.alt) fmt[fi++] = '#';
                fmt[fi++] = '.';
                fmt[fi++] = '*';
                fmt[fi++] = t == '%' ? 'f' : t;
                fmt[fi] = 0;
                if (prec > 400) prec = 400;
                const int needed = snprintf(buf, sizeof buf, fmt, prec, value);
                if (needed >= (int)sizeof buf)
                {
                    ct::String big;
                    big.resize((size_t)needed + 1);
                    snprintf(&big[0], (size_t)needed + 1, fmt, prec, value);
                    text.append(big.c_str(), (size_t)needed);
                }
                else
                    text = buf;
                if (t == '%') text += '%';
            }
            ct::String body;
            if (sp.group)
            {
                int ip_end = 0;
                while (ip_end < (int)text.size() && text[ip_end] >= '0' && text[ip_end] <= '9')
                    ip_end++;
                if (sp.zero && !sp.fill_set && sp.width > 0)
                {
                    const int sign_len = (int)strlen(sign_text(sp, neg));
                    const int tail = (int)text.size() - ip_end;
                    int cur = ip_end;
                    while (cur + (cur - 1) / 3 + tail + sign_len < sp.width)
                        cur++;
                    ct::String padded;
                    for (int k = 0; k < cur - ip_end; k++) padded += '0';
                    padded.append(text.c_str(), (size_t)ip_end);
                    group_digits(body, padded.c_str(), (int)padded.size(), sp.group, 3);
                    if (!body.empty() && body[0] == sp.group)
                        body = ct::String("0") + body;
                }
                else
                    group_digits(body, text.c_str(), ip_end, sp.group, 3);
                body.append(text.c_str() + ip_end, text.size() - (size_t)ip_end);
            }
            else
                body = text;
            emit_padded(out, sp, sign_text(sp, neg), "", body.c_str(), (int)body.size(), '>');
            return true;
        }

        bool format_string(VM *vm, Value v, const Spec &sp, ct::String &out)
        {
            if (sp.type && sp.type != 's')
                return false;
            if (sp.sign != '-')
            {
                vm->runtime_error("ValueError: Sign not allowed in string format specifier");
                return false;
            }
            if (sp.alt)
            {
                vm->runtime_error("ValueError: Alternate form (#) not allowed in string format specifier");
                return false;
            }
            if (sp.align == '=')
            {
                vm->runtime_error("ValueError: '=' alignment not allowed in string format specifier");
                return false;
            }
            if (sp.group)
            {
                vm->runtime_error("ValueError: Cannot specify '%c' with 's'.", sp.group);
                return false;
            }
            ObjString *s = as_string(v);
            int len = s->length;
            if (sp.prec >= 0)
            {
                int chars = 0, i = 0;
                while (i < len && chars < sp.prec)
                {
                    i += utf8_len((unsigned char)s->chars[i]);
                    chars++;
                }
                if (i < len) len = i;
            }
            Spec nz = sp;
            nz.zero = sp.zero && sp.fill_set;
            emit_padded(out, sp.zero && !sp.fill_set ? sp : nz, "", "", s->chars, len, '<');
            return true;
        }
    } /* namespace */

    Value zen_format_value(VM *vm, Value v, const char *spec, int spec_len)
    {
        ct::String out;
        if (is_instance(v))
        {
            Value fn;
            if (vm->find_instance_method(v, "__format__", &fn))
            {
                Value arg = val_obj((Obj *)vm->make_string(spec, spec_len));
                Value r = vm->call_method(v, fn, &arg, 1);
                if (vm->had_error())
                    return val_nil();
                if (!is_string(r))
                {
                    vm->runtime_error("TypeError: __format__ must return a str, not %s", type_name_of(r));
                    return val_nil();
                }
                return r;
            }
            if (spec_len > 0)
            {
                vm->runtime_error("TypeError: unsupported format string passed to %s.__format__", type_name_of(v));
                return val_nil();
            }
        }
        if (spec_len == 0)
        {
            zen_append_value(vm, out, v, false);
            return val_obj((Obj *)vm->make_string(out.c_str(), (int)out.size()));
        }
        Spec sp;
        if (!parse_spec(vm, v, spec, spec_len, sp))
            return val_nil();
        bool ok;
        if (is_string(v))
            ok = format_string(vm, v, sp, out);
        else if (is_bool(v) || is_int(v))
        {
            if (sp.type && strchr("eEfFgG%", sp.type))
                ok = format_float(vm, to_number(v), sp, out);
            else if (!sp.type && is_bool(v))
            {
                ct::String text;
                zen_append_value(vm, text, v, false);
                Spec ns = sp;
                ok = format_string(vm, val_obj((Obj *)vm->make_string(text.c_str(), (int)text.size())), ns, out);
            }
            else
            {
                ok = format_integer(vm, v, sp, out);
            }
        }
        else if (is_float(v))
            ok = format_float(vm, v.as.number, sp, out);
        else
        {
            vm->runtime_error("TypeError: unsupported format string passed to %s.__format__", type_name_of(v));
            return val_nil();
        }
        if (!ok)
        {
            if (!vm->had_error())
                vm->runtime_error("ValueError: Unknown format code '%c' for object of type '%s'", sp.type ? sp.type : '?', type_name_of(v));
            return val_nil();
        }
        return val_obj((Obj *)vm->make_string(out.c_str(), (int)out.size()));
    }

    namespace
    {
        struct FormatArgs
        {
            VM *vm;
            Value *args;
            int nargs;
            ObjMap *kw;
            int next_auto;
            int used_mode; /* 0 unset, 1 automatic, 2 manual */
        };

        bool lookup_field(FormatArgs &fa, const char *name, int len, Value *out)
        {
            VM *vm = fa.vm;
            int i = 0;
            const char *first_end = name;
            while (first_end < name + len && *first_end != '.' && *first_end != '[')
                first_end++;
            const int head_len = (int)(first_end - name);
            Value cur;
            bool digits = head_len > 0;
            for (int k = 0; k < head_len; k++)
                if (name[k] < '0' || name[k] > '9')
                    digits = false;
            if (head_len == 0)
            {
                if (fa.used_mode == 2)
                {
                    vm->runtime_error("ValueError: cannot switch from manual field specification to automatic field numbering");
                    return false;
                }
                fa.used_mode = 1;
                i = fa.next_auto++;
                if (i >= fa.nargs)
                {
                    vm->runtime_error("IndexError: Replacement index %d out of range for positional args tuple", i);
                    return false;
                }
                cur = fa.args[i];
            }
            else if (digits)
            {
                if (fa.used_mode == 1)
                {
                    vm->runtime_error("ValueError: cannot switch from automatic field numbering to manual field specification");
                    return false;
                }
                fa.used_mode = 2;
                i = 0;
                for (int k = 0; k < head_len; k++)
                    i = i * 10 + (name[k] - '0');
                if (i >= fa.nargs)
                {
                    vm->runtime_error("IndexError: Replacement index %d out of range for positional args tuple", i);
                    return false;
                }
                cur = fa.args[i];
            }
            else
            {
                bool found = false;
                if (fa.kw)
                    cur = map_get(fa.kw, val_obj((Obj *)vm->make_string(name, head_len)), &found);
                if (!found)
                {
                    vm->runtime_error("KeyError: '%.*s'", head_len, name);
                    return false;
                }
            }
            const char *p = first_end;
            const char *end = name + len;
            while (p < end)
            {
                if (*p == '.')
                {
                    p++;
                    const char *a = p;
                    while (p < end && *p != '.' && *p != '[')
                        p++;
                    const int alen = (int)(p - a);
                    bool ok = false;
                    if (is_instance(cur))
                    {
                        ObjInstance *inst = as_instance(cur);
                        for (int f = 0; f < inst->klass->num_fields && f < inst->num_fields; f++)
                        {
                            ObjString *fn = inst->klass->field_names[f];
                            if (fn && fn->length == alen && memcmp(fn->chars, a, (size_t)alen) == 0 &&
                                !is_missing_field(inst->fields[f]))
                            {
                                cur = inst->fields[f];
                                ok = true;
                                break;
                            }
                        }
                    }
                    if (!ok)
                    {
                        vm->runtime_error("AttributeError: '%s' object has no attribute '%.*s'", type_name_of(cur), alen, a);
                        return false;
                    }
                }
                else if (*p == '[')
                {
                    p++;
                    const char *a = p;
                    while (p < end && *p != ']')
                        p++;
                    const int klen = (int)(p - a);
                    if (p < end)
                        p++;
                    bool numeric = klen > 0;
                    for (int k = 0; k < klen; k++)
                        if (a[k] < '0' || a[k] > '9')
                            numeric = false;
                    if (is_array(cur) && numeric)
                    {
                        int idx = 0;
                        for (int k = 0; k < klen; k++)
                            idx = idx * 10 + (a[k] - '0');
                        if (idx >= arr_count(as_array(cur)))
                        {
                            vm->runtime_error("IndexError: list index out of range");
                            return false;
                        }
                        cur = as_array(cur)->data[idx];
                    }
                    else if (is_map(cur))
                    {
                        Value key = numeric ? val_int(atoll(a)) : val_obj((Obj *)vm->make_string(a, klen));
                        bool found;
                        Value v = map_get(as_map(cur), key, &found);
                        if (!found)
                        {
                            vm->runtime_error("KeyError: '%.*s'", klen, a);
                            return false;
                        }
                        cur = v;
                    }
                    else
                    {
                        vm->runtime_error("TypeError: '%s' object is not subscriptable", type_name_of(cur));
                        return false;
                    }
                }
                else
                {
                    vm->runtime_error("ValueError: Only '.' or '[' may follow ']' in format field specifier");
                    return false;
                }
            }
            *out = cur;
            return true;
        }

        bool format_template(FormatArgs &fa, const char *t, int n, ct::String &out, int depth)
        {
            VM *vm = fa.vm;
            for (int i = 0; i < n;)
            {
                const char c = t[i];
                if (c == '{')
                {
                    if (i + 1 < n && t[i + 1] == '{')
                    {
                        out += '{';
                        i += 2;
                        continue;
                    }
                    int j = i + 1;
                    int nest = 0;
                    while (j < n && !(t[j] == '}' && nest == 0))
                    {
                        if (t[j] == '{') nest++;
                        else if (t[j] == '}') nest--;
                        j++;
                    }
                    if (j >= n)
                    {
                        vm->runtime_error("ValueError: expected '}' before end of string");
                        return false;
                    }
                    const char *f = t + i + 1;
                    const int flen = j - i - 1;
                    int name_end = 0;
                    int sq = 0;
                    while (name_end < flen && !(sq == 0 && (f[name_end] == '!' || f[name_end] == ':')))
                    {
                        if (f[name_end] == '[') sq++;
                        else if (f[name_end] == ']') sq--;
                        name_end++;
                    }
                    Value v;
                    if (!lookup_field(fa, f, name_end, &v))
                        return false;
                    char conv = 0;
                    int k = name_end;
                    if (k < flen && f[k] == '!')
                    {
                        if (k + 1 >= flen)
                        {
                            vm->runtime_error("ValueError: end of string while looking for conversion specifier");
                            return false;
                        }
                        conv = f[k + 1];
                        if (conv != 'r' && conv != 's' && conv != 'a')
                        {
                            vm->runtime_error("ValueError: Unknown conversion specifier %c", conv);
                            return false;
                        }
                        k += 2;
                    }
                    ct::String spec;
                    if (k < flen && f[k] == ':')
                    {
                        if (depth >= 2)
                        {
                            vm->runtime_error("ValueError: Max string recursion exceeded");
                            return false;
                        }
                        if (!format_template(fa, f + k + 1, flen - k - 1, spec, depth + 1))
                            return false;
                    }
                    else if (k < flen)
                    {
                        vm->runtime_error("ValueError: expected ':' after conversion specifier");
                        return false;
                    }
                    if (conv)
                    {
                        ct::String text;
                        zen_append_value(vm, text, v, conv != 's');
                        if (vm->had_error())
                            return false;
                        v = val_obj((Obj *)vm->make_string(text.c_str(), (int)text.size()));
                    }
                    Value piece = zen_format_value(vm, v, spec.c_str(), (int)spec.size());
                    if (vm->had_error())
                        return false;
                    out.append(as_string(piece)->chars, (size_t)as_string(piece)->length);
                    i = j + 1;
                    continue;
                }
                if (c == '}')
                {
                    if (i + 1 < n && t[i + 1] == '}')
                    {
                        out += '}';
                        i += 2;
                        continue;
                    }
                    vm->runtime_error("ValueError: Single '}' encountered in format string");
                    return false;
                }
                out += c;
                i++;
            }
            return true;
        }
    } /* namespace */

    Value zen_str_format(VM *vm, ObjString *tmpl, Value *args, int nargs, ObjMap *kw)
    {
        FormatArgs fa{vm, args, nargs, kw, 0, 0};
        ct::String out;
        if (!format_template(fa, tmpl->chars, tmpl->length, out, 0))
            return val_nil();
        return val_obj((Obj *)vm->make_string(out.c_str(), (int)out.size()));
    }

} /* namespace zen */
