#ifndef ZEN_INFLATE_H
#define ZEN_INFLATE_H

#include <cstddef>

namespace zen
{
    /* Where the text goes: a block of the caller's, or with `grows` one of malloc that it frees, whatever happens. */
    struct InflateOutput
    {
        char *data;
        size_t size; /* written so far */
        size_t room;
        bool grows;
        size_t most; /* with grows: never past this */

        bool room_for(size_t n);
    };

    extern const char *const kInflateShort;  /* the data ends too soon */
    extern const char *const kInflateNoRoom; /* more text than there is room for */

    /* Raw deflate. nullptr when it went well, else what is wrong (zlib's own words). Any input is safe. `used`: how many
    ** bytes of `in` it took. */
    const char *inflate(const unsigned char *in, size_t in_size, InflateOutput &out, size_t *used);
}

#endif
