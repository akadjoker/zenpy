/* Deflate (RFC 1951), only the reading: for the modules inside the binary and for zlib.decompress. Written small, not fast: a code is
** read bit by bit, as the RFC describes canonical Huffman codes. */

#include "inflate.h"
#include <cstdint>
#include <cstdlib>
#include <cstring>

namespace zen
{
    const char *const kInflateShort = "incomplete or truncated stream";

    namespace
    {
        struct Codes
        {
            uint16_t count[16]; /* how many codes of each length */
            uint16_t symbol[288]; /* in the order of the codes */

            void build(const uint8_t *lengths, int n)
            {
                memset(count, 0, sizeof count);
                for (int i = 0; i < n; i++)
                    count[lengths[i]]++;
                count[0] = 0;
                uint16_t at[16] = {0};
                for (int k = 1; k < 15; k++)
                    at[k + 1] = (uint16_t)(at[k] + count[k]);
                for (int i = 0; i < n; i++)
                    if (lengths[i])
                        symbol[at[lengths[i]]++] = (uint16_t)i;
            }
        };

        struct Reader
        {
            const unsigned char *in;
            const unsigned char *end;
            uint32_t held = 0;
            int held_bits = 0;
            const char *wrong = nullptr; /* what is wrong with the data; reading goes on with zeros and the loops look at it */

            int bits(int n) /* n <= 16 */
            {
                while (held_bits < n)
                {
                    if (in == end)
                    {
                        if (!wrong)
                            wrong = kInflateShort;
                        return 0;
                    }
                    held |= (uint32_t)*in++ << held_bits;
                    held_bits += 8;
                }
                const int v = (int)(held & ((1u << n) - 1));
                held >>= n;
                held_bits -= n;
                return v;
            }

            int symbol(const Codes &codes)
            {
                int code = 0, first = 0, index = 0;
                for (int k = 1; k < 16; k++)
                {
                    code |= bits(1);
                    const int n = codes.count[k];
                    if (code - first < n)
                        return codes.symbol[index + code - first];
                    index += n;
                    first = (first + n) << 1;
                    code <<= 1;
                }
                if (!wrong)
                    wrong = "invalid code";
                return 256;
            }
        };

        /* Base and extra bits of the lengths 257..285 and of the distances: each group of 4 (2) codes has one more bit. */
        int length_of(Reader &r, int symbol)
        {
            const int s = symbol - 257;
            if (s < 8)
                return 3 + s;
            if (s == 28)
                return 258;
            const int extra = s / 4 - 1;
            return 3 + ((4 + s % 4) << extra) + r.bits(extra);
        }

        int distance_of(Reader &r, int symbol)
        {
            if (symbol < 4)
                return 1 + symbol;
            const int extra = symbol / 2 - 1;
            return 1 + ((2 + symbol % 2) << extra) + r.bits(extra);
        }

        void read_tables(Reader &r, Codes &literals, Codes &distances)
        {
            static const uint8_t kOrder[19] = {16, 17, 18, 0, 8, 7, 9, 6, 10, 5, 11, 4, 12, 3, 13, 2, 14, 1, 15};
            uint8_t lengths[288 + 32] = {0};
            const int literal_count = r.bits(5) + 257, distance_count = r.bits(5) + 1, order_count = r.bits(4) + 4;
            for (int i = 0; i < order_count; i++)
                lengths[kOrder[i]] = (uint8_t)r.bits(3);
            literals.build(lengths, 19);
            memset(lengths, 0, sizeof lengths);
            const int total = literal_count + distance_count;
            if (literal_count > 286 || distance_count > 30)
                r.wrong = "too many length or distance symbols";
            for (int i = 0; i < total && !r.wrong;)
            {
                const int s = r.symbol(literals);
                if (s < 16)
                {
                    lengths[i++] = (uint8_t)s;
                    continue;
                }
                if (s > 18 || (s == 16 && i == 0))
                {
                    r.wrong = "invalid bit length repeat";
                    return;
                }
                const uint8_t value = s == 16 ? lengths[i - 1] : 0;
                int again = s == 16 ? 3 + r.bits(2) : s == 17 ? 3 + r.bits(3) : 11 + r.bits(7);
                if (again > total - i)
                {
                    r.wrong = "invalid bit length repeat";
                    return;
                }
                while (again--)
                    lengths[i++] = value;
            }
            literals.build(lengths, literal_count);
            distances.build(lengths + literal_count, distance_count);
        }
    } /* namespace */

    const char *const kInflateNoRoom = "the text does not fit";

    bool InflateOutput::room_for(size_t n)
    {
        if (n <= room - size)
            return true;
        if (!grows || n > most - size)
            return false;
        size_t wanted = room < most / 2 ? room * 2 : most;
        if (wanted < size + n)
            wanted = size + n;
        char *p = (char *)realloc(data, wanted);
        if (!p)
            return false;
        data = p;
        room = wanted;
        return true;
    }

    const char *inflate(const unsigned char *in, size_t in_size, InflateOutput &out, size_t *used)
    {
        Reader r;
        r.in = in;
        r.end = in + in_size;
        for (bool last = false; !last && !r.wrong;)
        {
            last = r.bits(1) != 0;
            const int kind = r.bits(2);
            if (r.wrong)
                break;
            if (kind == 0) /* stored: from the next whole byte */
            {
                r.held = 0;
                r.held_bits = 0;
                const size_t n = (size_t)r.bits(16);
                const size_t check = (size_t)r.bits(16);
                if (r.wrong)
                    break;
                if ((n ^ check) != 0xffff)
                    return "invalid stored block lengths";
                if (n > (size_t)(r.end - r.in))
                    return kInflateShort;
                if (!out.room_for(n))
                    return kInflateNoRoom;
                if (n)
                    memcpy(out.data + out.size, r.in, n);
                r.in += n;
                out.size += n;
                continue;
            }
            Codes literals, distances;
            if (kind == 1)
            {
                uint8_t lengths[288];
                for (int i = 0; i < 288; i++)
                    lengths[i] = i < 144 ? 8 : i < 256 ? 9 : i < 280 ? 7 : 8;
                literals.build(lengths, 288);
                memset(lengths, 5, 30);
                distances.build(lengths, 30);
            }
            else if (kind == 2)
                read_tables(r, literals, distances);
            else
                return "invalid block type";
            while (!r.wrong)
            {
                const int s = r.symbol(literals);
                if (s == 256)
                    break;
                if (s < 256)
                {
                    if (!out.room_for(1))
                        return kInflateNoRoom;
                    out.data[out.size++] = (char)s;
                    continue;
                }
                if (s > 285)
                    return "invalid literal/length code";
                const size_t n = (size_t)length_of(r, s);
                const int d = r.symbol(distances);
                if (r.wrong)
                    break;
                if (d > 29)
                    return "invalid distance code";
                const size_t back = (size_t)distance_of(r, d);
                if (r.wrong)
                    break;
                if (back > out.size)
                    return "invalid distance too far back";
                if (!out.room_for(n))
                    return kInflateNoRoom;
                char *to = out.data + out.size;
                for (size_t i = 0; i < n; i++) /* byte by byte: the two may overlap */
                    to[i] = *(to + i - back);
                out.size += n;
            }
        }
        if (used)
            *used = (size_t)(r.in - in);
        return r.wrong;
    }
} /* namespace zen */
