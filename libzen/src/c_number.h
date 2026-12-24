#ifndef ZEN_C_NUMBER_H
#define ZEN_C_NUMBER_H

#include <cstddef>

namespace zen
{
    /* strtod, strtof and snprintf follow the locale of the process: in a host that calls setlocale(LC_ALL, "") on a
    ** Portuguese system "3.14" reads as 3 and 1.5 prints as 1,5. These write and read '.' whatever the host chose. */
    double c_strtod(const char *text, char **end);
    float c_strtof(const char *text, char **end);
#if defined(__GNUC__) || defined(__clang__)
    __attribute__((format(printf, 3, 4)))
#endif
    int c_snprintf(char *buf, size_t cap, const char *format, ...);
}

#endif
