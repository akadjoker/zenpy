/*
** builtin_hashlib.cpp: the hashlib module: md5, sha1, sha256, sha512 and new(name). Data is a str (its bytes) or a
** Uint8Array; digest() gives a str of raw bytes.
** MD5 and SHA-256 come from zenjs/runtime/src/builtin_crypto.cpp (the same code as zenvm/libzen/src/builtin_crypto.cpp),
** made to take the data in pieces. That file has no SHA-1 and no SHA-512: they are written from FIPS 180-4 in the same
** form. Every word is put together byte by byte, so byte order and alignment do not matter.
*/
#include "module.h"
#include "vm.h"
#include "memory.h"
#include "native_args.h"
#include <cstdio>
#include <cstdlib>

namespace zen
{
    namespace
    {
        inline uint32_t rol(uint32_t x, int n) { return x << n | x >> (32 - n); }
        inline uint32_t ror(uint32_t x, int n) { return x >> n | x << (32 - n); }
        inline uint64_t ror(uint64_t x, int n) { return x >> n | x << (64 - n); }

        inline uint32_t load_le32(const uint8_t *p)
        {
            return (uint32_t)p[0] | (uint32_t)p[1] << 8 | (uint32_t)p[2] << 16 | (uint32_t)p[3] << 24;
        }
        inline uint32_t load_be32(const uint8_t *p)
        {
            return (uint32_t)p[0] << 24 | (uint32_t)p[1] << 16 | (uint32_t)p[2] << 8 | (uint32_t)p[3];
        }
        inline void load_be(const uint8_t *p, uint32_t *out) { *out = load_be32(p); }
        inline void load_be(const uint8_t *p, uint64_t *out) { *out = (uint64_t)load_be32(p) << 32 | load_be32(p + 4); }

        /* ---- MD5 (RFC 1321) ---- */

        void md5_block(uint32_t s[4], const uint8_t *p)
        {
            static const uint32_t K[64] = {
                0xd76aa478, 0xe8c7b756, 0x242070db, 0xc1bdceee, 0xf57c0faf, 0x4787c62a, 0xa8304613, 0xfd469501,
                0x698098d8, 0x8b44f7af, 0xffff5bb1, 0x895cd7be, 0x6b901122, 0xfd987193, 0xa679438e, 0x49b40821,
                0xf61e2562, 0xc040b340, 0x265e5a51, 0xe9b6c7aa, 0xd62f105d, 0x02441453, 0xd8a1e681, 0xe7d3fbc8,
                0x21e1cde6, 0xc33707d6, 0xf4d50d87, 0x455a14ed, 0xa9e3e905, 0xfcefa3f8, 0x676f02d9, 0x8d2a4c8a,
                0xfffa3942, 0x8771f681, 0x6d9d6122, 0xfde5380c, 0xa4beea44, 0x4bdecfa9, 0xf6bb4b60, 0xbebfbc70,
                0x289b7ec6, 0xeaa127fa, 0xd4ef3085, 0x04881d05, 0xd9d4d039, 0xe6db99e5, 0x1fa27cf8, 0xc4ac5665,
                0xf4292244, 0x432aff97, 0xab9423a7, 0xfc93a039, 0x655b59c3, 0x8f0ccc92, 0xffeff47d, 0x85845dd1,
                0x6fa87e4f, 0xfe2ce6e0, 0xa3014314, 0x4e0811a1, 0xf7537e82, 0xbd3af235, 0x2ad7d2bb, 0xeb86d391,
            };
            uint32_t m[16];
            for (int i = 0; i < 16; i++)
                m[i] = load_le32(p + i * 4);
            uint32_t a = s[0], b = s[1], c = s[2], d = s[3];
#define MD5_STEP(f, a, b, c, d, i, g, r) a = b + rol(a + (f) + K[i] + m[(g) & 15], r)
            for (int i = 0; i < 16; i += 4)
            {
                MD5_STEP(d ^ (b & (c ^ d)), a, b, c, d, i, i, 7);
                MD5_STEP(c ^ (a & (b ^ c)), d, a, b, c, i + 1, i + 1, 12);
                MD5_STEP(b ^ (d & (a ^ b)), c, d, a, b, i + 2, i + 2, 17);
                MD5_STEP(a ^ (c & (d ^ a)), b, c, d, a, i + 3, i + 3, 22);
            }
            for (int i = 16; i < 32; i += 4)
            {
                MD5_STEP(c ^ (d & (b ^ c)), a, b, c, d, i, 5 * i + 1, 5);
                MD5_STEP(b ^ (c & (a ^ b)), d, a, b, c, i + 1, 5 * i + 6, 9);
                MD5_STEP(a ^ (b & (d ^ a)), c, d, a, b, i + 2, 5 * i + 11, 14);
                MD5_STEP(d ^ (a & (c ^ d)), b, c, d, a, i + 3, 5 * i + 16, 20);
            }
            for (int i = 32; i < 48; i += 4)
            {
                MD5_STEP(b ^ c ^ d, a, b, c, d, i, 3 * i + 5, 4);
                MD5_STEP(a ^ b ^ c, d, a, b, c, i + 1, 3 * i + 8, 11);
                MD5_STEP(d ^ a ^ b, c, d, a, b, i + 2, 3 * i + 11, 16);
                MD5_STEP(c ^ d ^ a, b, c, d, a, i + 3, 3 * i + 14, 23);
            }
            for (int i = 48; i < 64; i += 4)
            {
                MD5_STEP(c ^ (b | ~d), a, b, c, d, i, 7 * i, 6);
                MD5_STEP(b ^ (a | ~c), d, a, b, c, i + 1, 7 * i + 7, 10);
                MD5_STEP(a ^ (d | ~b), c, d, a, b, i + 2, 7 * i + 14, 15);
                MD5_STEP(d ^ (c | ~a), b, c, d, a, i + 3, 7 * i + 21, 21);
            }
#undef MD5_STEP
            s[0] += a;
            s[1] += b;
            s[2] += c;
            s[3] += d;
        }

        /* ---- SHA-1 (FIPS 180-4, 6.1) ---- */

        void sha1_block(uint32_t s[5], const uint8_t *p)
        {
            uint32_t w[80];
            for (int i = 0; i < 16; i++)
                w[i] = load_be32(p + i * 4);
            for (int i = 16; i < 80; i++)
                w[i] = rol(w[i - 3] ^ w[i - 8] ^ w[i - 14] ^ w[i - 16], 1);
            uint32_t a = s[0], b = s[1], c = s[2], d = s[3], e = s[4];
#define SHA1_STEP(f, k, a, b, c, d, e, i) e += rol(a, 5) + (f) + (k) + w[i], b = rol(b, 30)
#define SHA1_FIVE(F, k, i)                          \
    SHA1_STEP(F(b, c, d), k, a, b, c, d, e, i);     \
    SHA1_STEP(F(a, b, c), k, e, a, b, c, d, i + 1); \
    SHA1_STEP(F(e, a, b), k, d, e, a, b, c, i + 2); \
    SHA1_STEP(F(d, e, a), k, c, d, e, a, b, i + 3); \
    SHA1_STEP(F(c, d, e), k, b, c, d, e, a, i + 4)
#define SHA1_CH(x, y, z) (z ^ (x & (y ^ z)))
#define SHA1_PARITY(x, y, z) (x ^ y ^ z)
#define SHA1_MAJ(x, y, z) ((x & y) | (z & (x | y)))
            for (int i = 0; i < 20; i += 5)
            {
                SHA1_FIVE(SHA1_CH, 0x5a827999u, i);
            }
            for (int i = 20; i < 40; i += 5)
            {
                SHA1_FIVE(SHA1_PARITY, 0x6ed9eba1u, i);
            }
            for (int i = 40; i < 60; i += 5)
            {
                SHA1_FIVE(SHA1_MAJ, 0x8f1bbcdcu, i);
            }
            for (int i = 60; i < 80; i += 5)
            {
                SHA1_FIVE(SHA1_PARITY, 0xca62c1d6u, i);
            }
#undef SHA1_STEP
#undef SHA1_FIVE
#undef SHA1_CH
#undef SHA1_PARITY
#undef SHA1_MAJ
            s[0] += a;
            s[1] += b;
            s[2] += c;
            s[3] += d;
            s[4] += e;
        }

        /* ---- SHA-256 and SHA-512 (FIPS 180-4, 6.2 and 6.4): one shape, two word sizes ---- */

        struct Sha256
        {
            typedef uint32_t Word;
            static constexpr int kRounds = 64;
            static Word big0(Word x) { return ror(x, 2) ^ ror(x, 13) ^ ror(x, 22); }
            static Word big1(Word x) { return ror(x, 6) ^ ror(x, 11) ^ ror(x, 25); }
            static Word small0(Word x) { return ror(x, 7) ^ ror(x, 18) ^ (x >> 3); }
            static Word small1(Word x) { return ror(x, 17) ^ ror(x, 19) ^ (x >> 10); }
            static const Word K[kRounds];
        };
        const uint32_t Sha256::K[64] = {
            0x428a2f98, 0x71374491, 0xb5c0fbcf, 0xe9b5dba5, 0x3956c25b, 0x59f111f1, 0x923f82a4, 0xab1c5ed5,
            0xd807aa98, 0x12835b01, 0x243185be, 0x550c7dc3, 0x72be5d74, 0x80deb1fe, 0x9bdc06a7, 0xc19bf174,
            0xe49b69c1, 0xefbe4786, 0x0fc19dc6, 0x240ca1cc, 0x2de92c6f, 0x4a7484aa, 0x5cb0a9dc, 0x76f988da,
            0x983e5152, 0xa831c66d, 0xb00327c8, 0xbf597fc7, 0xc6e00bf3, 0xd5a79147, 0x06ca6351, 0x14292967,
            0x27b70a85, 0x2e1b2138, 0x4d2c6dfc, 0x53380d13, 0x650a7354, 0x766a0abb, 0x81c2c92e, 0x92722c85,
            0xa2bfe8a1, 0xa81a664b, 0xc24b8b70, 0xc76c51a3, 0xd192e819, 0xd6990624, 0xf40e3585, 0x106aa070,
            0x19a4c116, 0x1e376c08, 0x2748774c, 0x34b0bcb5, 0x391c0cb3, 0x4ed8aa4a, 0x5b9cca4f, 0x682e6ff3,
            0x748f82ee, 0x78a5636f, 0x84c87814, 0x8cc70208, 0x90befffa, 0xa4506ceb, 0xbef9a3f7, 0xc67178f2,
        };

        struct Sha512
        {
            typedef uint64_t Word;
            static constexpr int kRounds = 80;
            static Word big0(Word x) { return ror(x, 28) ^ ror(x, 34) ^ ror(x, 39); }
            static Word big1(Word x) { return ror(x, 14) ^ ror(x, 18) ^ ror(x, 41); }
            static Word small0(Word x) { return ror(x, 1) ^ ror(x, 8) ^ (x >> 7); }
            static Word small1(Word x) { return ror(x, 19) ^ ror(x, 61) ^ (x >> 6); }
            static const Word K[kRounds];
        };
        const uint64_t Sha512::K[80] = {
            0x428a2f98d728ae22ull, 0x7137449123ef65cdull, 0xb5c0fbcfec4d3b2full, 0xe9b5dba58189dbbcull,
            0x3956c25bf348b538ull, 0x59f111f1b605d019ull, 0x923f82a4af194f9bull, 0xab1c5ed5da6d8118ull,
            0xd807aa98a3030242ull, 0x12835b0145706fbeull, 0x243185be4ee4b28cull, 0x550c7dc3d5ffb4e2ull,
            0x72be5d74f27b896full, 0x80deb1fe3b1696b1ull, 0x9bdc06a725c71235ull, 0xc19bf174cf692694ull,
            0xe49b69c19ef14ad2ull, 0xefbe4786384f25e3ull, 0x0fc19dc68b8cd5b5ull, 0x240ca1cc77ac9c65ull,
            0x2de92c6f592b0275ull, 0x4a7484aa6ea6e483ull, 0x5cb0a9dcbd41fbd4ull, 0x76f988da831153b5ull,
            0x983e5152ee66dfabull, 0xa831c66d2db43210ull, 0xb00327c898fb213full, 0xbf597fc7beef0ee4ull,
            0xc6e00bf33da88fc2ull, 0xd5a79147930aa725ull, 0x06ca6351e003826full, 0x142929670a0e6e70ull,
            0x27b70a8546d22ffcull, 0x2e1b21385c26c926ull, 0x4d2c6dfc5ac42aedull, 0x53380d139d95b3dfull,
            0x650a73548baf63deull, 0x766a0abb3c77b2a8ull, 0x81c2c92e47edaee6ull, 0x92722c851482353bull,
            0xa2bfe8a14cf10364ull, 0xa81a664bbc423001ull, 0xc24b8b70d0f89791ull, 0xc76c51a30654be30ull,
            0xd192e819d6ef5218ull, 0xd69906245565a910ull, 0xf40e35855771202aull, 0x106aa07032bbd1b8ull,
            0x19a4c116b8d2d0c8ull, 0x1e376c085141ab53ull, 0x2748774cdf8eeb99ull, 0x34b0bcb5e19b48a8ull,
            0x391c0cb3c5c95a63ull, 0x4ed8aa4ae3418acbull, 0x5b9cca4f7763e373ull, 0x682e6ff3d6b2b8a3ull,
            0x748f82ee5defb2fcull, 0x78a5636f43172f60ull, 0x84c87814a1f0ab72ull, 0x8cc702081a6439ecull,
            0x90befffa23631e28ull, 0xa4506cebde82bde9ull, 0xbef9a3f7b2c67915ull, 0xc67178f2e372532bull,
            0xca273eceea26619cull, 0xd186b8c721c0c207ull, 0xeada7dd6cde0eb1eull, 0xf57d4f7fee6ed178ull,
            0x06f067aa72176fbaull, 0x0a637dc5a2c898a6ull, 0x113f9804bef90daeull, 0x1b710b35131c471bull,
            0x28db77f523047d84ull, 0x32caab7b40c72493ull, 0x3c9ebe0a15c9bebcull, 0x431d67c49c100d4cull,
            0x4cc5d4becb3e42b6ull, 0x597f299cfc657e2aull, 0x5fcb6fab3ad6faecull, 0x6c44198c4a475817ull,
        };

        template <class S>
        void sha2_block(typename S::Word s[8], const uint8_t *p)
        {
            typedef typename S::Word Word;
            Word w[S::kRounds];
            for (int i = 0; i < 16; i++)
                load_be(p + i * (int)sizeof(Word), &w[i]);
            for (int i = 16; i < S::kRounds; i++)
                w[i] = S::small1(w[i - 2]) + w[i - 7] + S::small0(w[i - 15]) + w[i - 16];
            Word a = s[0], b = s[1], c = s[2], d = s[3], e = s[4], f = s[5], g = s[6], h = s[7];
#define SHA2_STEP(a, b, c, d, e, f, g, h, i)                        \
    h += S::big1(e) + (g ^ (e & (f ^ g))) + S::K[i] + w[i], d += h, \
        h += S::big0(a) + ((a & b) | (c & (a | b)))
            for (int i = 0; i < S::kRounds; i += 8)
            {
                SHA2_STEP(a, b, c, d, e, f, g, h, i);
                SHA2_STEP(h, a, b, c, d, e, f, g, i + 1);
                SHA2_STEP(g, h, a, b, c, d, e, f, i + 2);
                SHA2_STEP(f, g, h, a, b, c, d, e, i + 3);
                SHA2_STEP(e, f, g, h, a, b, c, d, i + 4);
                SHA2_STEP(d, e, f, g, h, a, b, c, i + 5);
                SHA2_STEP(c, d, e, f, g, h, a, b, i + 6);
                SHA2_STEP(b, c, d, e, f, g, h, a, i + 7);
            }
#undef SHA2_STEP
            s[0] += a;
            s[1] += b;
            s[2] += c;
            s[3] += d;
            s[4] += e;
            s[5] += f;
            s[6] += g;
            s[7] += h;
        }

        ZEN_SMALL_BEGIN
        /* =========================================================
        ** data in pieces
        ** ========================================================= */

        enum Algorithm
        {
            A_MD5,
            A_SHA1,
            A_SHA256,
            A_SHA512,
            A_COUNT
        };
        const struct
        {
            const char *name;
            int digest;
            int block;
        } kAlgorithms[A_COUNT] = {{"md5", 16, 64}, {"sha1", 20, 64}, {"sha256", 32, 64}, {"sha512", 64, 128}};

        struct Hash
        {
            union
            {
                uint32_t w32[8];
                uint64_t w64[8];
            } state;
            uint64_t total; /* bytes so far */
            uint32_t algorithm;
            uint32_t held; /* bytes in tail */
            uint8_t tail[128];
        };

        void hash_start(Hash *h, int algorithm)
        {
            static const uint32_t k1[5] = {0x67452301, 0xefcdab89, 0x98badcfe, 0x10325476, 0xc3d2e1f0}; /* MD5: four */
            static const uint32_t k256[8] = {0x6a09e667, 0xbb67ae85, 0x3c6ef372, 0xa54ff53a,
                                             0x510e527f, 0x9b05688c, 0x1f83d9ab, 0x5be0cd19};
            static const uint64_t k512[8] = {
                0x6a09e667f3bcc908ull, 0xbb67ae8584caa73bull, 0x3c6ef372fe94f82bull, 0xa54ff53a5f1d36f1ull,
                0x510e527fade682d1ull, 0x9b05688c2b3e6c1full, 0x1f83d9abfb41bd6bull, 0x5be0cd19137e2179ull,
            };
            memset(h, 0, sizeof *h);
            h->algorithm = (uint32_t)algorithm;
            if (algorithm == A_SHA512)
                memcpy(h->state.w64, k512, sizeof k512);
            else if (algorithm == A_SHA256)
                memcpy(h->state.w32, k256, sizeof k256);
            else
                memcpy(h->state.w32, k1, sizeof k1);
        }

        void hash_blocks(Hash *h, const uint8_t *p, size_t blocks)
        {
            const int size = kAlgorithms[h->algorithm].block;
            for (; blocks; blocks--, p += size)
                switch (h->algorithm)
                {
                case A_MD5:
                    md5_block(h->state.w32, p);
                    break;
                case A_SHA1:
                    sha1_block(h->state.w32, p);
                    break;
                case A_SHA256:
                    sha2_block<Sha256>(h->state.w32, p);
                    break;
                default:
                    sha2_block<Sha512>(h->state.w64, p);
                    break;
                }
        }

        void hash_update(Hash *h, const uint8_t *p, size_t n)
        {
            if (n == 0)
                return;
            const size_t block = (size_t)kAlgorithms[h->algorithm].block;
            h->total += n;
            if (h->held)
            {
                const size_t room = block - h->held, take = n < room ? n : room;
                memcpy(h->tail + h->held, p, take);
                h->held += (uint32_t)take;
                p += take;
                n -= take;
                if (h->held < block)
                    return;
                hash_blocks(h, h->tail, 1);
                h->held = 0;
            }
            hash_blocks(h, p, n / block);
            p += n / block * block;
            n %= block;
            if (n)
                memcpy(h->tail, p, n);
            h->held = (uint32_t)n;
        }

        /* On a copy: the object goes on taking data after digest(). */
        void hash_finish(Hash h, uint8_t *out)
        {
            const size_t block = (size_t)kAlgorithms[h.algorithm].block;
            const size_t length = h.algorithm == A_SHA512 ? 16 : 8; /* the size of the bit count at the end */
            h.tail[h.held++] = 0x80;
            if (h.held > block - length)
            {
                memset(h.tail + h.held, 0, block - h.held);
                hash_blocks(&h, h.tail, 1);
                h.held = 0;
            }
            memset(h.tail + h.held, 0, block - h.held);
            const uint64_t bits = h.total << 3;
            for (int i = 0; i < 8; i++)
                h.tail[h.algorithm == A_MD5 ? block - 8 + (size_t)i : block - 1 - (size_t)i] = (uint8_t)(bits >> (8 * i));
            if (h.algorithm == A_SHA512)
                h.tail[block - 9] = (uint8_t)(h.total >> 61);
            hash_blocks(&h, h.tail, 1);
            for (int i = 0; i < kAlgorithms[h.algorithm].digest; i++)
            {
                if (h.algorithm == A_SHA512)
                    out[i] = (uint8_t)(h.state.w64[i / 8] >> (56 - i % 8 * 8));
                else if (h.algorithm == A_MD5)
                    out[i] = (uint8_t)(h.state.w32[i / 4] >> (i % 4 * 8));
                else
                    out[i] = (uint8_t)(h.state.w32[i / 4] >> (24 - i % 4 * 8));
            }
        }

        /* =========================================================
        ** the objects
        ** ========================================================= */

        const char kClassName[] = "HASH";
        const char kStateName[] = "__zen_hashlib_state";
        thread_local int state_hint = -1;

        void hash_dtor(VM *, void *data) { free(data); }

        /* The name is looked at too: a linker may give one address to equal destructors of two modules. */
        Hash *hash_self(VM *vm, Value v)
        {
            if (is_instance(v))
                for (const ObjClass *k = as_instance(v)->klass; k; k = k->parent)
                    if (k->native_dtor == hash_dtor && strcmp(k->name->chars, kClassName) == 0 && as_instance(v)->native_data)
                        return (Hash *)as_instance(v)->native_data;
            vm->runtime_error("TypeError: descriptor requires a '_hashlib.HASH' object but received '%s'", zen_type_name(v));
            return nullptr;
        }

        /* An object with a copy of `from`; None with the error set. Not rooted. */
        Value new_hash(VM *vm, const Hash &from)
        {
            ObjArray *state = native_state(vm, kStateName, 1, state_hint);
            if (!state || !is_class(state->data[0]))
            {
                vm->runtime_error("RuntimeError: the state of the hashlib module is gone");
                return val_nil();
            }
            Hash *data = (Hash *)malloc(sizeof(Hash));
            if (!data)
            {
                vm->runtime_error("MemoryError: out of memory");
                return val_nil();
            }
            *data = from;
            ObjInstance *inst = new_instance(&vm->get_gc(), as_class(state->data[0]));
            inst->native_data = data;
            return val_obj((Obj *)inst);
        }

        bool feed(VM *vm, Hash *h, Value v)
        {
            const uint8_t *data;
            size_t size;
            if (!native_bytes(v, &data, &size))
            {
                vm->runtime_error("TypeError: object supporting the buffer API required");
                return false;
            }
            hash_update(h, data, size);
            return true;
        }

        int make(VM *vm, Value *args, int algorithm, bool has_data, Value data)
        {
            Hash h;
            hash_start(&h, algorithm);
            if (has_data && !feed(vm, &h, data))
                return -1;
            args[0] = new_hash(vm, h);
            return is_nil(args[0]) ? -1 : 1;
        }

        int make_named(VM *vm, const char *shown, Value *args, int nargs, int algorithm)
        {
            const NativeSignature sig = {shown, {"string", "usedforsecurity"}, 2, 0, ARGS_C, 1};
            Value v[2];
            bool given[2];
            if (!native_bind(vm, sig, args, nargs, v, given))
                return -1;
            return make(vm, args, algorithm, given[0], v[0]);
        }
        int nat_md5(VM *vm, Value *args, int nargs) { return make_named(vm, "openssl_md5", args, nargs, A_MD5); }
        int nat_sha1(VM *vm, Value *args, int nargs) { return make_named(vm, "openssl_sha1", args, nargs, A_SHA1); }
        int nat_sha256(VM *vm, Value *args, int nargs) { return make_named(vm, "openssl_sha256", args, nargs, A_SHA256); }
        int nat_sha512(VM *vm, Value *args, int nargs) { return make_named(vm, "openssl_sha512", args, nargs, A_SHA512); }

        int nat_new(VM *vm, Value *args, int nargs)
        {
            static const NativeSignature sig = {"new", {"name", "data", "usedforsecurity"}, 3, 1, ARGS_DEF, 2};
            Value v[3];
            bool given[3];
            if (!native_bind(vm, sig, args, nargs, v, given))
                return -1;
            if (!is_string(v[0]))
            {
                vm->runtime_error("TypeError: name must be a string");
                return -1;
            }
            /* any case, and "SHA-256" for sha256, as OpenSSL takes them */
            const ObjString *name = as_string(v[0]);
            char low[12];
            int n = 0;
            for (int32_t i = 0; i < name->length && n < (int)sizeof low - 1; i++)
            {
                const char c = name->chars[i];
                if (c == '-' && i == 3 && low[0] == 's')
                    continue;
                low[n++] = c >= 'A' && c <= 'Z' ? (char)(c - 'A' + 'a') : c;
            }
            low[n] = '\0';
            for (int a = 0; a < A_COUNT; a++)
                if (strcmp(low, kAlgorithms[a].name) == 0 && (int)strlen(low) == n)
                    return make(vm, args, a, given[1], v[1]);
            vm->runtime_error("ValueError: unsupported hash type %s", name->chars);
            return -1;
        }

        int hash_update_method(VM *vm, Value *args, int nargs)
        {
            if (!native_count(vm, "HASH.update", nargs, 1, 1))
                return -1;
            Hash *h = hash_self(vm, args[-1]);
            return h && feed(vm, h, args[0]) ? 0 : -1;
        }

        int digest_text(VM *vm, const char *shown, Value *args, int nargs, bool hex)
        {
            const Hash *h = native_count(vm, shown, nargs, 0, 0) ? hash_self(vm, args[-1]) : nullptr;
            if (!h)
                return -1;
            uint8_t raw[64];
            char text[128];
            const int n = kAlgorithms[h->algorithm].digest;
            hash_finish(*h, raw);
            for (int i = 0; hex && i < n; i++)
            {
                text[i * 2] = "0123456789abcdef"[raw[i] >> 4];
                text[i * 2 + 1] = "0123456789abcdef"[raw[i] & 15];
            }
            args[0] = val_obj((Obj *)create_string(&vm->get_gc(), hex ? text : (const char *)raw, hex ? n * 2 : n));
            return 1;
        }
        int hash_digest(VM *vm, Value *args, int nargs) { return digest_text(vm, "HASH.digest", args, nargs, false); }
        int hash_hexdigest(VM *vm, Value *args, int nargs) { return digest_text(vm, "HASH.hexdigest", args, nargs, true); }

        int hash_copy(VM *vm, Value *args, int nargs)
        {
            const Hash *h = native_count(vm, "HASH.copy", nargs, 0, 0) ? hash_self(vm, args[-1]) : nullptr;
            if (!h)
                return -1;
            args[0] = new_hash(vm, *h);
            return is_nil(args[0]) ? -1 : 1;
        }

        int hash_name(VM *vm, Value *args, int)
        {
            const Hash *h = hash_self(vm, args[-1]);
            if (!h)
                return -1;
            args[0] = val_obj((Obj *)vm->make_string(kAlgorithms[h->algorithm].name));
            return 1;
        }
        int hash_digest_size(VM *vm, Value *args, int)
        {
            const Hash *h = hash_self(vm, args[-1]);
            if (!h)
                return -1;
            args[0] = val_int(kAlgorithms[h->algorithm].digest);
            return 1;
        }
        int hash_block_size(VM *vm, Value *args, int)
        {
            const Hash *h = hash_self(vm, args[-1]);
            if (!h)
                return -1;
            args[0] = val_int(kAlgorithms[h->algorithm].block);
            return 1;
        }

        int hash_repr(VM *vm, Value *args, int)
        {
            const Hash *h = hash_self(vm, args[-1]);
            if (!h)
                return -1;
            char text[80];
            const int n = snprintf(text, sizeof text, "<%s _hashlib.HASH object @ 0x%llx>", kAlgorithms[h->algorithm].name,
                                   (unsigned long long)(uintptr_t)args[-1].as.obj);
            args[0] = val_obj((Obj *)create_string(&vm->get_gc(), text, n));
            return 1;
        }

        void hashlib_init(VM *vm)
        {
            GC *gc = &vm->get_gc();
            gc_pause(gc);
            if (!native_state(vm, kStateName, 1, state_hint))
            {
                VM::ClassBuilder b = vm->def_class(kClassName);
                b.dtor(hash_dtor)
                    .constructable(false)
                    .method("update", hash_update_method, 2)
                    .method("digest", hash_digest, 1)
                    .method("hexdigest", hash_hexdigest, 1)
                    .method("copy", hash_copy, 1)
                    .method("__repr__", hash_repr, 1)
                    .property("name", hash_name)
                    .property("digest_size", hash_digest_size)
                    .property("block_size", hash_block_size);
                ObjArray *state = new_array_inline(gc, 1);
                array_push(gc, state, val_obj((Obj *)b.end(false)));
                vm->def_global(kStateName, val_obj((Obj *)state));
            }
            static const char *const kSets[] = {"algorithms_guaranteed", "algorithms_available"};
            for (const char *name : kSets)
            {
                ObjSet *names = new_set(gc);
                for (const auto &a : kAlgorithms)
                    set_add(gc, names, val_obj((Obj *)vm->make_string(a.name)));
                vm->module_define(name, val_obj((Obj *)names));
            }
            gc_resume(gc);
        }
        ZEN_SMALL_END

        const NativeReg hashlib_functions[] = {
            {"new", nat_new, -1, 0},       {"md5", nat_md5, -1, 0},       {"sha1", nat_sha1, -1, 0},
            {"sha256", nat_sha256, -1, 0}, {"sha512", nat_sha512, -1, 0},
        };
    } /* namespace */

    extern const NativeLib zen_lib_hashlib = {
        "hashlib",
        hashlib_functions,
        (int)(sizeof(hashlib_functions) / sizeof(hashlib_functions[0])),
        nullptr,
        0,
        hashlib_init,
    };

} /* namespace zen */
