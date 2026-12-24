/* =========================================================
** builtin_time.cpp — time module for Zen
**
** import time
**   time.time()      → float seconds since epoch (wall clock)
**   time.monotonic() → float seconds monotonic (for benchmarks)
**   time.sleep(s)    → sleep s seconds (float ok)
**   time.localtime([s]), gmtime([s]) → struct_time: t.tm_year, t[0]
**   time.mktime(t), strftime(fmt[, t]), asctime([t]), ctime([s])
**   time.time_ns(), monotonic_ns(), perf_counter_ns(), process_time()
** ========================================================= */

#include "module.h"
#include "vm.h"
#include "memory.h"
#include "platform_time.h"
#include "text_internal.h"
#include <cctype>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <ctime>

namespace zen
{
    /* time.time() → float: seconds since Unix epoch */
    static int nat_time_time(VM *vm, Value *args, int nargs)
    {
        (void)vm; (void)nargs;
        args[0] = val_float(platform_wall_seconds());
        return 1;
    }

    /* time.monotonic() → float: monotonic seconds (benchmark safe) */
    static int nat_time_monotonic(VM *vm, Value *args, int nargs)
    {
        (void)vm; (void)nargs;
        args[0] = val_float(platform_monotonic_seconds());
        return 1;
    }

    /* The same clocks as integers of nanoseconds; they step as finely as a double of seconds does. */
    static int nat_time_time_ns(VM *, Value *args, int)
    {
        args[0] = val_int((int64_t)(platform_wall_seconds() * 1e9));
        return 1;
    }

    static int nat_time_monotonic_ns(VM *, Value *args, int)
    {
        args[0] = val_int((int64_t)(platform_monotonic_seconds() * 1e9));
        return 1;
    }

    /* time.process_time() → float: processor time of the whole program */
    static int nat_time_process_time(VM *, Value *args, int)
    {
        args[0] = val_float((double)clock() / (double)CLOCKS_PER_SEC);
        return 1;
    }

    /* time.sleep(seconds) → nil */
    static int nat_time_sleep(VM *vm, Value *args, int nargs)
    {
        if (nargs < 1 || !(is_int(args[0]) || is_float(args[0]) || is_bool(args[0])))
        {
            vm->runtime_error("TypeError: '%s' object cannot be interpreted as an integer",
                              nargs < 1 ? "NoneType" : zen_type_name(args[0]));
            return -1;
        }
        double secs = to_number(args[0]);
        if (secs <= 0.0)
            return 0;
        /* In slices of 10 ms, looking at the host's stop request between them: a script asleep for
        ** minutes ends within a slice of request_stop() (the interpreter only looks every few
        ** thousand instructions, and a sleep executes none). */
        const double kSlice = 0.010;
        const double start = platform_monotonic_seconds();
        for (;;)
        {
            if (vm->poll_stop())
                return -1;
            const double left = secs - (platform_monotonic_seconds() - start);
            if (left <= 0.0)
                return 0;
            platform_sleep_seconds(left < kSlice ? left : kSlice);
        }
    }

    /* ---- broken-down time ---- */

    static const char *const kStructClass = "time.struct_time"; /* a hidden global: one class per VM */
    static const char *const kDays[] = {"Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"};
    static const char *const kMonths[] = {"January", "February", "March", "April", "May", "June", "July", "August",
                                          "September", "October", "November", "December"};
    static const char *const kFields[] = {"tm_year", "tm_mon", "tm_mday", "tm_hour", "tm_min", "tm_sec", "tm_wday",
                                          "tm_yday", "tm_isdst", "tm_zone", "tm_gmtoff"};
    static constexpr int kItems = 9; /* what t[i] and len(t) see; tm_zone and tm_gmtoff are only attributes */
    static constexpr int kZone = 9, kOffset = 10;

    /* Python's numbering: month 1..12, Monday 0, day of the year from 1 */
    struct BrokenTime
    {
        int64_t item[kItems];
        int64_t offset = 0;
        ct::String zone;
    };

    static int64_t days_from_civil(int64_t y, int64_t m, int64_t d) /* days since 1970-01-01 */
    {
        y -= m <= 2;
        const int64_t era = (y >= 0 ? y : y - 399) / 400;
        const int64_t yoe = y - era * 400;
        const int64_t doy = (153 * (m + (m > 2 ? -3 : 9)) + 2) / 5 + d - 1;
        return era * 146097 + yoe * 365 + yoe / 4 - yoe / 100 + doy - 719468;
    }

    static int64_t seconds_as_utc(const tm &t)
    {
        return days_from_civil((int64_t)t.tm_year + 1900, t.tm_mon + 1, t.tm_mday) * 86400 + t.tm_hour * 3600 +
               t.tm_min * 60 + t.tm_sec;
    }

#if defined(_WIN32)
    /* Windows' C library knows the years 1970 to 3000. The calendar repeats every 400 years, the days of the week too, so another
    ** year is asked for as its equal one from 1971 to 2370, with the same rules for the clocks as any year has there. */
    static constexpr int64_t kSeconds400Years = 146097LL * 86400;
    static constexpr int64_t kStart1971 = 365LL * 86400;

    static int64_t floor_div(int64_t a, int64_t b) { return a / b - (a % b < 0); }
#endif

    static bool split_time(time_t at, bool local, tm *out)
    {
#if defined(_WIN32)
        const int64_t cycles = floor_div((int64_t)at - kStart1971, kSeconds400Years);
        at -= cycles * kSeconds400Years;
        if ((local ? localtime_s(out, &at) : gmtime_s(out, &at)) != 0)
            return false;
        out->tm_year += (int)(cycles * 400);
        return true;
#else
        return (local ? localtime_r(&at, out) : gmtime_r(&at, out)) != nullptr;
#endif
    }

    /* mktime for any year; false when it fails */
    static bool join_time(tm *t, time_t *out)
    {
        t->tm_wday = -1; /* mktime sets it on success: -1 is also the second before the epoch */
#if defined(_WIN32)
        const int64_t cycles = floor_div((int64_t)t->tm_year + 1900 - 1971, 400);
        t->tm_year -= (int)(cycles * 400);
        *out = mktime(t);
        if (*out == (time_t)-1 && t->tm_wday == -1)
            return false;
        t->tm_year += (int)(cycles * 400);
        *out += cycles * kSeconds400Years;
        return true;
#else
        *out = mktime(t);
        return *out != (time_t)-1 || t->tm_wday != -1;
#endif
    }

    /* The seconds of an optional argument (None and nothing: now); false with the error set. */
    static bool seconds_arg(VM *vm, const Value *args, int nargs, time_t *out)
    {
        double s = platform_wall_seconds();
        if (nargs >= 1 && !is_nil(args[0]))
        {
            if (!(is_int(args[0]) || is_float(args[0]) || is_bool(args[0])))
            {
                vm->runtime_error("TypeError: '%s' object cannot be interpreted as an integer", zen_type_name(args[0]));
                return false;
            }
            s = to_number(args[0]);
        }
        s = floor(s);
        const time_t t = s > -1e15 && s < 1e15 ? (time_t)s : 0;
        if (!((double)t == s))
        {
            vm->runtime_error("OverflowError: timestamp out of range for platform time_t");
            return false;
        }
        *out = t;
        return true;
    }

    static int give_struct(VM *vm, Value *args, int nargs, bool local)
    {
        time_t at;
        if (!seconds_arg(vm, args, nargs, &at))
            return -1;
        tm t;
        memset(&t, 0, sizeof t);
        const int global = vm->find_global(kStructClass);
        if (global < 0 || !split_time(at, local, &t))
        {
            vm->runtime_error("OSError: the system cannot split this time into a date");
            return -1;
        }
        char zone[64] = "GMT"; /* as CPython names it on Linux */
        if (local && strftime(zone, sizeof zone, "%Z", &t) == 0)
            zone[0] = '\0';
        const int64_t v[kItems] = {(int64_t)t.tm_year + 1900, t.tm_mon + 1, t.tm_mday, t.tm_hour, t.tm_min, t.tm_sec,
                                   (t.tm_wday + 6) % 7, t.tm_yday + 1, t.tm_isdst > 0 ? 1 : t.tm_isdst};
        ObjInstance *inst = new_instance(&vm->get_gc(), as_class(vm->get_global(global)));
        for (int i = 0; i < kItems; i++)
            inst->fields[i] = val_int(v[i]);
        inst->fields[kZone] = val_obj((Obj *)vm->make_string(zone));
        inst->fields[kOffset] = val_int(seconds_as_utc(t) - (int64_t)at);
        args[0] = val_obj((Obj *)inst);
        return 1;
    }

    static int nat_time_localtime(VM *vm, Value *args, int nargs) { return give_struct(vm, args, nargs, true); }
    static int nat_time_gmtime(VM *vm, Value *args, int nargs) { return give_struct(vm, args, nargs, false); }

    static bool is_struct_time(VM *vm, Value v)
    {
        const int global = is_instance(v) ? vm->find_global(kStructClass) : -1;
        return global >= 0 && as_instance(v)->klass == as_class(vm->get_global(global));
    }

    /* A struct_time or a tuple of nine ints; zone and offset are known only for a struct_time. */
    static bool read_time(VM *vm, Value v, BrokenTime *out, bool *has_zone)
    {
        *has_zone = is_struct_time(vm, v);
        const Value *items = *has_zone ? as_instance(v)->fields : is_array(v) ? as_array(v)->data : nullptr;
        if (!items)
        {
            vm->runtime_error("TypeError: Tuple or struct_time argument required");
            return false;
        }
        if (!*has_zone && arr_count(as_array(v)) != kItems)
        {
            vm->runtime_error("TypeError: time tuple must have 9 items, not %d", (int)arr_count(as_array(v)));
            return false;
        }
        for (int i = 0; i < kItems; i++)
        {
            if (!is_int(items[i]) && !is_bool(items[i]))
            {
                vm->runtime_error("TypeError: '%s' object cannot be interpreted as an integer", zen_type_name(items[i]));
                return false;
            }
            out->item[i] = to_integer(items[i]);
            if (out->item[i] < -1000000000 || out->item[i] > 1000000000)
            {
                vm->runtime_error("OverflowError: a field of the time tuple is out of range");
                return false;
            }
        }
        if (*has_zone && is_string(items[kZone]) && is_int(items[kOffset]))
        {
            out->zone = as_string(items[kZone])->chars;
            out->offset = items[kOffset].as.integer;
        }
        else
            *has_zone = false;
        return true;
    }

    static tm as_tm(const BrokenTime &b)
    {
        tm t;
        memset(&t, 0, sizeof t);
        t.tm_year = (int)(b.item[0] - 1900);
        t.tm_mon = (int)b.item[1] - 1;
        t.tm_mday = (int)b.item[2];
        t.tm_hour = (int)b.item[3];
        t.tm_min = (int)b.item[4];
        t.tm_sec = (int)b.item[5];
        t.tm_isdst = (int)b.item[8];
        return t;
    }

    /* time.mktime(t) → float: the local time t as seconds since the epoch */
    static int nat_time_mktime(VM *vm, Value *args, int)
    {
        BrokenTime b;
        bool has_zone;
        if (!read_time(vm, args[0], &b, &has_zone))
            return -1;
        tm t = as_tm(b);
        time_t at;
        if (!join_time(&t, &at))
        {
            vm->runtime_error("OverflowError: mktime argument out of range");
            return -1;
        }
        args[0] = val_float((double)at);
        return 1;
    }

    /* The bounds CPython checks before it formats; 0 stands for the first month, day and day of the year. */
    static bool check_time(VM *vm, BrokenTime *b)
    {
        static const struct { const char *name; int low, high; } kRange[] = {
            {"month", 0, 12}, {"day of month", 0, 31}, {"hour", 0, 23}, {"minute", 0, 59},
            {"seconds", 0, 61}, {"day of week", 0, INT32_MAX}, {"day of year", 0, 366}};
        for (int i = 0; i < 7; i++)
            if (b->item[i + 1] < kRange[i].low || b->item[i + 1] > kRange[i].high)
            {
                vm->runtime_error("ValueError: %s out of range", kRange[i].name);
                return false;
            }
        for (int i : {1, 2, 7})
            if (b->item[i] == 0)
                b->item[i] = 1;
        b->item[6] %= 7;
        return true;
    }

    /* The argument at args[at], or the local time now when there is none. */
    static bool time_or_now(VM *vm, Value *args, int nargs, int at, BrokenTime *b, bool *has_zone)
    {
        Value now[1] = {val_nil()};
        if (nargs <= at && give_struct(vm, now, 0, true) < 0)
            return false;
        return read_time(vm, nargs > at ? args[at] : now[0], b, has_zone) && check_time(vm, b);
    }

    static void put_number(ct::String &out, int64_t v, int width, char fill = '0')
    {
        char buf[32];
        snprintf(buf, sizeof buf, fill == ' ' ? "%*lld" : "%0*lld", width, (long long)v);
        out += buf;
    }

    /* Week 1..53 of the ISO year, and that year: the year that holds the week's Thursday. */
    static int iso_week(const BrokenTime &b, int64_t *year)
    {
        auto leap = [](int64_t y) { return (y % 4 == 0 && y % 100 != 0) || y % 400 == 0; };
        int64_t thursday = b.item[7] - b.item[6] + 3; /* its day of the year, 1 = January 1st */
        *year = b.item[0];
        if (thursday < 1)
            thursday += leap(--*year) ? 366 : 365;
        else if (thursday > (leap(*year) ? 366 : 365))
        {
            ++*year;
            thursday = 1;
        }
        return (int)((thursday - 1) / 7 + 1);
    }

    /* Written here and not with the C library's strftime: the same codes and the same (English) names on every system,
    ** and an unknown code ends a Windows program. */
    static bool format_time(VM *vm, ct::String &out, const char *f, const char *end, const BrokenTime &b, bool has_zone)
    {
        const int64_t *t = b.item;
        const int64_t hour12 = (t[3] + 11) % 12 + 1;
        int64_t iso_year;
        const int week = iso_week(b, &iso_year);
        for (; f < end; f++)
        {
            if (*f != '%' || f + 1 >= end)
            {
                out += *f;
                continue;
            }
            if (f[1] == '-' && f + 2 < end) /* %-d: the number without its padding */
            {
                const char code[2] = {'%', f[2]};
                ct::String padded;
                if (!format_time(vm, padded, code, code + 2, b, has_zone))
                    return false;
                const char *digits = padded.c_str();
                while ((*digits == '0' || *digits == ' ') && digits[1])
                    digits++;
                out += digits;
                f += 2;
                continue;
            }
            const char *whole = nullptr; /* a code that stands for others */
            switch (*++f)
            {
            case 'a': out.append(kDays[t[6]], 3); break;
            case 'A': out += kDays[t[6]]; break;
            case 'b': case 'h': out.append(kMonths[t[1] - 1], 3); break;
            case 'B': out += kMonths[t[1] - 1]; break;
            case 'C': put_number(out, t[0] / 100, 2); break;
            case 'd': put_number(out, t[2], 2); break;
            case 'e': put_number(out, t[2], 2, ' '); break;
            case 'g': put_number(out, iso_year % 100, 2); break;
            case 'G': put_number(out, iso_year, 1); break;
            case 'H': put_number(out, t[3], 2); break;
            case 'I': put_number(out, hour12, 2); break;
            case 'j': put_number(out, t[7], 3); break;
            case 'm': put_number(out, t[1], 2); break;
            case 'M': put_number(out, t[4], 2); break;
            case 'n': out += '\n'; break;
            case 'p': out += t[3] < 12 ? "AM" : "PM"; break;
            case 'S': put_number(out, t[5], 2); break;
            case 't': out += '\t'; break;
            case 'u': put_number(out, t[6] + 1, 1); break;
            case 'U': put_number(out, (t[7] + 6 - (t[6] + 1) % 7) / 7, 2); break;
            case 'V': put_number(out, week, 2); break;
            case 'w': put_number(out, (t[6] + 1) % 7, 1); break;
            case 'W': put_number(out, (t[7] + 6 - t[6]) / 7, 2); break;
            case 'y': put_number(out, ((t[0] % 100) + 100) % 100, 2); break;
            case 'Y': put_number(out, t[0], 1); break;
            case '%': out += '%'; break;
            case 'c': whole = "%a %b %e %H:%M:%S %Y"; break;
            case 'D': case 'x': whole = "%m/%d/%y"; break;
            case 'F': whole = "%Y-%m-%d"; break;
            case 'r': whole = "%I:%M:%S %p"; break;
            case 'R': whole = "%H:%M"; break;
            case 'T': case 'X': whole = "%H:%M:%S"; break;
            case 'z': case 'Z':
            {
                int64_t offset = b.offset;
                ct::String zone = b.zone;
                if (!has_zone) /* a plain tuple is local time */
                {
                    tm local = as_tm(b);
                    time_t at;
                    char name[64];
                    if (join_time(&local, &at))
                        offset = seconds_as_utc(local) - (int64_t)at;
                    name[strftime(name, sizeof name, "%Z", &local)] = '\0';
                    zone = name;
                }
                if (*f == 'Z')
                {
                    out += zone;
                    break;
                }
                const int64_t minutes = (offset < 0 ? -offset : offset) / 60;
                out += offset < 0 ? '-' : '+';
                put_number(out, minutes / 60, 2);
                put_number(out, minutes % 60, 2);
                break;
            }
            default:
                vm->runtime_error("ValueError: strftime() does not know the code '%%%c'", *f);
                return false;
            }
            if (whole && !format_time(vm, out, whole, whole + strlen(whole), b, has_zone))
                return false;
        }
        return true;
    }

    /* time.strftime(format[, t]) → str */
    static int nat_time_strftime(VM *vm, Value *args, int nargs)
    {
        if (nargs < 1 || !is_string(args[0]))
        {
            vm->runtime_error("TypeError: strftime() argument 1 must be str, not %s", nargs < 1 ? "nothing" : zen_type_name(args[0]));
            return -1;
        }
        BrokenTime b;
        bool has_zone;
        ct::String out;
        const ObjString *f = as_string(args[0]);
        if (!time_or_now(vm, args, nargs, 1, &b, &has_zone) ||
            !format_time(vm, out, f->chars, f->chars + f->length, b, has_zone))
            return -1;
        args[0] = val_obj((Obj *)vm->make_string(out.c_str(), (int)out.size()));
        return 1;
    }

    /* time.asctime([t]) → "Sun Jun 20 23:21:05 1993" */
    static int nat_time_asctime(VM *vm, Value *args, int nargs)
    {
        static const char kForm[] = "%a %b %e %H:%M:%S %Y";
        BrokenTime b;
        bool has_zone;
        ct::String out;
        if (!time_or_now(vm, args, nargs, 0, &b, &has_zone) ||
            !format_time(vm, out, kForm, kForm + sizeof kForm - 1, b, has_zone))
            return -1;
        args[0] = val_obj((Obj *)vm->make_string(out.c_str(), (int)out.size()));
        return 1;
    }

    /* time.ctime([seconds]) is asctime(localtime(seconds)) */
    static int nat_time_ctime(VM *vm, Value *args, int nargs)
    {
        return give_struct(vm, args, nargs, true) < 0 ? -1 : nat_time_asctime(vm, args, 1);
    }

    /* ---- strptime ---- */

    struct ParsedTime
    {
        int64_t year = 1900, month = 1, day = 1, hour = 0, minute = 0, second = 0;
        int64_t weekday = -1, yearday = 0, dst = -1, offset = 0;
        bool has_year = false, has_month = false, has_day = false, hour12 = false, pm = false, has_offset = false;
    };

    static bool is_space(char c) { return c == ' ' || (c >= '\t' && c <= '\r'); }

    /* As many digits as `most`, one less when the number passes `high`. False when there is none in range. */
    static bool take_number(const char *&s, const char *end, int most, int64_t low, int64_t high, int64_t *out)
    {
        for (int want = most; want > 0; want--)
        {
            int64_t v = 0;
            int n = 0;
            while (n < want && s + n < end && s[n] >= '0' && s[n] <= '9')
                v = v * 10 + (s[n++] - '0');
            if (n == want && v >= low && v <= high)
            {
                *out = v;
                s += n;
                return true;
            }
        }
        return false;
    }

    static bool take_text(const char *&s, const char *end, const char *text, size_t n)
    {
        if ((size_t)(end - s) < n)
            return false;
        for (size_t i = 0; i < n; i++)
            if (tolower((unsigned char)s[i]) != tolower((unsigned char)text[i]))
                return false;
        s += n;
        return true;
    }

    /* One of the English names, whole or its first three letters. */
    static int take_name(const char *&s, const char *end, const char *const *names, int count, bool whole)
    {
        for (int i = 0; i < count; i++)
            if (take_text(s, end, names[i], whole ? strlen(names[i]) : 3))
                return i;
        return -1;
    }

    /* 1: s matched to the end of the format; 0: it does not match; -1: a code strptime does not take (error set). */
    static int parse_time(VM *vm, const char *&s, const char *end, const char *f, const char *fend, ParsedTime *t)
    {
        int64_t v;
        for (; f < fend; f++)
        {
            if (is_space(*f))
            {
                if (s >= end || !is_space(*s))
                    return 0;
                while (f + 1 < fend && is_space(f[1]))
                    f++;
                while (s < end && is_space(*s))
                    s++;
                continue;
            }
            if (*f != '%' || f + 1 >= fend)
            {
                if (!take_text(s, end, f, 1))
                    return 0;
                continue;
            }
            const char *whole = nullptr; /* a code that stands for others */
            switch (*++f)
            {
            case 'Y':
                if (end - s < 4 || !take_number(s, end, 4, 0, 9999, &t->year))
                    return 0;
                t->has_year = true;
                break;
            case 'y':
                if (end - s < 2 || !take_number(s, end, 2, 0, 99, &v))
                    return 0;
                t->year = v + (v <= 68 ? 2000 : 1900);
                t->has_year = true;
                break;
            case 'm':
                if (!take_number(s, end, 2, 1, 12, &t->month))
                    return 0;
                t->has_month = true;
                break;
            case 'd':
                if (s < end && *s == ' ')
                    s++;
                if (!take_number(s, end, 2, 1, 31, &t->day))
                    return 0;
                t->has_day = true;
                break;
            case 'j':
                if (!take_number(s, end, 3, 1, 366, &t->yearday))
                    return 0;
                break;
            case 'H':
                if (!take_number(s, end, 2, 0, 23, &t->hour))
                    return 0;
                t->hour12 = false;
                break;
            case 'I':
                if (!take_number(s, end, 2, 1, 12, &t->hour))
                    return 0;
                t->hour12 = true;
                break;
            case 'M':
                if (!take_number(s, end, 2, 0, 59, &t->minute))
                    return 0;
                break;
            case 'S':
                if (!take_number(s, end, 2, 0, 61, &t->second))
                    return 0;
                break;
            case 'f': /* read, but a struct_time has no place for it */
                if (!take_number(s, end, 6, 0, 999999, &v))
                    return 0;
                break;
            case 'a': case 'A':
                if ((t->weekday = take_name(s, end, kDays, 7, *f == 'A')) < 0)
                    return 0;
                break;
            case 'b': case 'B':
                if ((v = take_name(s, end, kMonths, 12, *f == 'B')) < 0)
                    return 0;
                t->month = v + 1;
                t->has_month = true;
                break;
            case 'p':
                if (take_text(s, end, "PM", 2))
                    t->pm = true;
                else if (!take_text(s, end, "AM", 2))
                    return 0;
                break;
            case 'w':
                if (!take_number(s, end, 1, 0, 6, &v))
                    return 0;
                t->weekday = (v + 6) % 7;
                break;
            case 'u':
                if (!take_number(s, end, 1, 1, 7, &v))
                    return 0;
                t->weekday = v - 1;
                break;
            case 'z':
            {
                t->has_offset = true;
                if (s < end && *s == 'Z')
                {
                    s++;
                    break;
                }
                if (s >= end || (*s != '+' && *s != '-'))
                    return 0;
                const bool negative = *s++ == '-';
                int64_t hours, minutes, seconds = 0;
                if (end - s < 4 || !take_number(s, end, 2, 0, 99, &hours))
                    return 0;
                const bool colon = *s == ':';
                s += colon;
                if (end - s < 2 || !take_number(s, end, 2, 0, 59, &minutes))
                    return 0;
                if (colon && end - s >= 3 && *s == ':' && s[1] >= '0' && s[1] <= '5' && s[2] >= '0' && s[2] <= '9')
                {
                    s++;
                    take_number(s, end, 2, 0, 59, &seconds);
                }
                t->offset = (hours * 3600 + minutes * 60 + seconds) * (negative ? -1 : 1);
                break;
            }
            case 'Z':
                if (!take_text(s, end, "UTC", 3) && !take_text(s, end, "GMT", 3))
                    return 0;
                t->dst = 0;
                break;
            case '%':
                if (!take_text(s, end, "%", 1))
                    return 0;
                break;
            case 'c': whole = "%a %b %d %H:%M:%S %Y"; break;
            case 'x': whole = "%m/%d/%y"; break;
            case 'X': whole = "%H:%M:%S"; break;
            default:
                vm->runtime_error("ValueError: '%c' is a bad directive in the format of strptime()", *f);
                return -1;
            }
            if (whole)
            {
                const int r = parse_time(vm, s, end, whole, whole + strlen(whole), t);
                if (r <= 0)
                    return r;
            }
        }
        return 1;
    }

    /* time.strptime(string[, format]) → struct_time */
    static int nat_time_strptime(VM *vm, Value *args, int nargs)
    {
        for (int i = 0; i < nargs || i < 1; i++)
            if (nargs < 1 || !is_string(args[i]))
            {
                vm->runtime_error("TypeError: strptime() argument %d must be str, not %s", i + 1,
                                  nargs < 1 ? "nothing" : zen_type_name(args[i]));
                return -1;
            }
        static const char kForm[] = "%a %b %d %H:%M:%S %Y";
        const char *format = nargs >= 2 ? as_string(args[1])->chars : kForm;
        const size_t format_len = nargs >= 2 ? (size_t)as_string(args[1])->length : sizeof kForm - 1;
        const char *s = as_string(args[0])->chars, *end = s + as_string(args[0])->length;
        ParsedTime t;
        const int matched = parse_time(vm, s, end, format, format + format_len, &t);
        if (matched < 0)
            return -1;
        if (matched == 0)
        {
            ct::String text;
            text += "time data ";
            zen_append_value(vm, text, args[0], true);
            text += " does not match format ";
            zen_append_value(vm, text, val_obj((Obj *)vm->make_string(format, (int)format_len)), true);
            vm->runtime_error("ValueError: %s", text.c_str());
            return -1;
        }
        if (s < end)
        {
            vm->runtime_error("ValueError: unconverted data remains: %s", s);
            return -1;
        }
        if (t.hour12)
            t.hour = t.hour % 12 + (t.pm ? 12 : 0);
        /* February 29 with no year: 1900 has none, so the days are counted in 1904, as CPython does */
        const int64_t year = !t.has_year && t.month == 2 && t.day == 29 ? 1904 : t.year;
        const int64_t first = days_from_civil(year, 1, 1);
        const bool leap = days_from_civil(year + 1, 1, 1) - first == 366;
        static const int kLengths[] = {31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31};
        auto month_days = [&](int64_t month) { return kLengths[month - 1] + (month == 2 && leap ? 1 : 0); };
        if (t.yearday > 0 && !t.has_month && !t.has_day)
        {
            int64_t left = t.yearday;
            t.month = 1;
            while (t.month < 12 && left > month_days(t.month))
                left -= month_days(t.month++);
            t.day = left;
        }
        if (t.day > month_days(t.month))
        {
            vm->runtime_error("ValueError: day is out of range for month");
            return -1;
        }
        const int64_t days = days_from_civil(year, t.month, t.day);
        if (t.yearday == 0)
            t.yearday = days - first + 1;
        if (t.weekday < 0)
            t.weekday = ((days + 3) % 7 + 7) % 7; /* 1970-01-01 was a Thursday */
        const int64_t v[kItems] = {t.year, t.month, t.day, t.hour, t.minute, t.second, t.weekday, t.yearday, t.dst};
        ObjInstance *inst = new_instance(&vm->get_gc(), as_class(vm->get_global(vm->find_global(kStructClass))));
        for (int i = 0; i < kItems; i++)
            inst->fields[i] = val_int(v[i]);
        inst->fields[kZone] = val_nil();
        inst->fields[kOffset] = t.has_offset ? val_int(t.offset) : val_nil();
        args[0] = val_obj((Obj *)inst);
        return 1;
    }

    /* ---- struct_time ---- */

    static int struct_time_getitem(VM *vm, Value *args, int nargs)
    {
        if (nargs != 1 || !(is_int(args[0]) || is_bool(args[0])))
        {
            vm->runtime_error("TypeError: tuple indices must be integers or slices, not %s",
                              nargs < 1 ? "nothing" : zen_type_name(args[0]));
            return -1;
        }
        int64_t i = to_integer(args[0]);
        i += i < 0 ? kItems : 0;
        if (i < 0 || i >= kItems)
        {
            vm->runtime_error("IndexError: tuple index out of range");
            return -1;
        }
        args[0] = as_instance(args[-1])->fields[i];
        return 1;
    }

    static int struct_time_len(VM *, Value *args, int)
    {
        args[0] = val_int(kItems);
        return 1;
    }

    static int struct_time_repr(VM *vm, Value *args, int)
    {
        const ObjInstance *self = as_instance(args[-1]);
        ct::String out;
        for (int i = 0; i < kItems; i++)
        {
            out += i ? ", " : "time.struct_time(";
            out += kFields[i];
            out += '=';
            zen_append_value(vm, out, self->fields[i], true);
        }
        out += ')';
        args[0] = val_obj((Obj *)vm->make_string(out.c_str(), (int)out.size()));
        return 1;
    }

    static void time_init(VM *vm)
    {
        if (vm->find_global(kStructClass) < 0)
        {
            VM::ClassBuilder b = vm->def_class("struct_time");
            for (const char *field : kFields)
                b.field(field);
            ObjClass *klass = b.constructable(false)
                                  .method("__getitem__", struct_time_getitem, 2)
                                  .method("__len__", struct_time_len, 0)
                                  .method("__repr__", struct_time_repr, 0)
                                  .end(false);
            vm->def_global(kStructClass, val_obj((Obj *)klass));
        }
        if (vm->importing_module())
            vm->module_define("struct_time", vm->get_global(vm->find_global(kStructClass)));
    }

    static const NativeReg time_functions[] = {
        {"time",            nat_time_time,         0},
        {"monotonic",       nat_time_monotonic,    0},
        {"perf_counter",    nat_time_monotonic,    0},
        {"sleep",           nat_time_sleep,        1},
        {"time_ns",         nat_time_time_ns,      0},
        {"monotonic_ns",    nat_time_monotonic_ns, 0},
        {"perf_counter_ns", nat_time_monotonic_ns, 0},
        {"process_time",    nat_time_process_time, 0},
        {"localtime",       nat_time_localtime,    -1, ZEN_NATIVE_MAX(1)},
        {"gmtime",          nat_time_gmtime,       -1, ZEN_NATIVE_MAX(1)},
        {"mktime",          nat_time_mktime,       1},
        {"strftime",        nat_time_strftime,     -1, ZEN_NATIVE_MAX(2)},
        {"strptime",        nat_time_strptime,     -1, ZEN_NATIVE_MAX(2)},
        {"asctime",         nat_time_asctime,      -1, ZEN_NATIVE_MAX(1)},
        {"ctime",           nat_time_ctime,        -1, ZEN_NATIVE_MAX(1)},
    };

    const NativeLib zen_lib_time = {
        "time",
        time_functions,
        (int)(sizeof(time_functions) / sizeof(time_functions[0])),
        nullptr,
        0,
        time_init,
    };

} /* namespace zen */
