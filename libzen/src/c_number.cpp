/* =========================================================
** c_number.cpp — numbers as text, with '.' in every locale
** ========================================================= */

#include "c_number.h"
#include <clocale>
#include <cstdarg>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#if !defined(_WIN32) && !defined(__ANDROID__)
#include <langinfo.h>
#endif

namespace zen
{
    /* What the process's locale writes for the decimal point; usually one byte, two or three in a few locales. */
    static inline const char *locale_point()
    {
#if defined(__ANDROID__)
        return "."; /* bionic has no other, and no nl_langinfo before API 26 */
#elif defined(_WIN32)
        return localeconv()->decimal_point;
#else
        return nl_langinfo(RADIXCHAR);
#endif
    }

    static inline bool is_plain(const char *point) { return point[0] == '.' || point[0] == '\0'; }

    template <typename T>
    static T read_number(const char *text, char **end, const char *point, T (*read)(const char *, char **))
    {
        /* the number's own characters, with the locale's point in the place of '.' */
        const size_t point_len = strlen(point);
        const char *stop = text;
        while (*stop == ' ' || (*stop >= '\t' && *stop <= '\r'))
            stop++;
        while (*stop == '.' || *stop == '+' || *stop == '-' || (*stop >= '0' && *stop <= '9') ||
               ((*stop | 0x20) >= 'a' && (*stop | 0x20) <= 'z'))
            stop++;
        const char *dot = (const char *)memchr(text, '.', (size_t)(stop - text));
        const size_t need = (size_t)(stop - text) + point_len + 1;
        char small[128];
        char *copy = need <= sizeof small ? small : (char *)malloc(need);
        if (!copy)
        {
            if (end)
                *end = (char *)text;
            return 0;
        }
        /* the first '.' only: a second one ends the number in any locale */
        size_t n = dot ? (size_t)(dot - text) : (size_t)(stop - text);
        memcpy(copy, text, n);
        if (dot)
        {
            memcpy(copy + n, point, point_len);
            n += point_len;
            memcpy(copy + n, dot + 1, (size_t)(stop - dot - 1));
            n += (size_t)(stop - dot - 1);
        }
        copy[n] = '\0';
        char *copy_end = copy;
        const T value = read(copy, &copy_end);
        if (end)
        {
            size_t used = (size_t)(copy_end - copy);
            if (dot && used > (size_t)(dot - text))
                used -= point_len - 1;
            *end = (char *)text + used;
        }
        if (copy != small)
            free(copy);
        return value;
    }

    double c_strtod(const char *text, char **end)
    {
        const char *point = locale_point();
        return is_plain(point) ? strtod(text, end) : read_number<double>(text, end, point, strtod);
    }

    float c_strtof(const char *text, char **end)
    {
        const char *point = locale_point();
        return is_plain(point) ? strtof(text, end) : read_number<float>(text, end, point, strtof);
    }

    int c_snprintf(char *buf, size_t cap, const char *format, ...)
    {
        va_list args;
        va_start(args, format);
        int n = vsnprintf(buf, cap, format, args);
        va_end(args);
        const char *point = locale_point();
        if (n <= 0 || is_plain(point))
            return n;
        /* again into room for all of it: a longer point than '.' could push the last digits out of `buf` */
        char small[128];
        char *full = (size_t)n < sizeof small ? small : (char *)malloc((size_t)n + 1);
        if (!full)
            return n;
        va_start(args, format);
        vsnprintf(full, (size_t)n + 1, format, args);
        va_end(args);
        if (char *at = strstr(full, point))
        {
            const size_t extra = strlen(point) - 1;
            *at = '.';
            memmove(at + 1, at + 1 + extra, strlen(at + 1 + extra) + 1);
            n -= (int)extra;
        }
        if (cap > 0)
        {
            const size_t kept = (size_t)n < cap ? (size_t)n : cap - 1;
            memcpy(buf, full, kept);
            buf[kept] = '\0';
        }
        if (full != small)
            free(full);
        return n;
    }
}
