/* =========================================================
** builtin_random.cpp — random module for Zen
**
**   import random
**   random.seed(7); random.random(); random.randint(1, 6)
**   rng = random.Random(7); rng.uniform(0.0, 1.0); rng.choice(items)
**
** The generator is the Mersenne Twister, seeded and consumed as Python's
** own random module does, so the same seed gives the same numbers. Every
** Random instance owns its state; the module-level functions use one
** instance made when the module is imported, so two VMs never share
** a generator.
** ========================================================= */

#include "module.h"
#include "vm.h"
#include "memory.h"
#include "text_internal.h"
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <ctime>

namespace zen
{
    namespace
    {
        const int MT_N = 624;
        const int MT_M = 397;

        ZEN_SMALL_BEGIN
        struct RandomState
        {
            uint32_t mt[MT_N];
            int index;
            bool has_gauss;
            double gauss_next;
        };

        void mt_init_genrand(RandomState *st, uint32_t s)
        {
            st->mt[0] = s;
            for (int i = 1; i < MT_N; i++)
                st->mt[i] = 1812433253U * (st->mt[i - 1] ^ (st->mt[i - 1] >> 30)) + (uint32_t)i;
            st->index = MT_N;
        }

        void mt_init_by_array(RandomState *st, const uint32_t *key, int key_len)
        {
            mt_init_genrand(st, 19650218U);
            int i = 1, j = 0;
            for (int k = (MT_N > key_len ? MT_N : key_len); k; k--)
            {
                st->mt[i] = (st->mt[i] ^ ((st->mt[i - 1] ^ (st->mt[i - 1] >> 30)) * 1664525U)) + key[j] + (uint32_t)j;
                i++;
                j++;
                if (i >= MT_N)
                {
                    st->mt[0] = st->mt[MT_N - 1];
                    i = 1;
                }
                if (j >= key_len)
                    j = 0;
            }
            for (int k = MT_N - 1; k; k--)
            {
                st->mt[i] = (st->mt[i] ^ ((st->mt[i - 1] ^ (st->mt[i - 1] >> 30)) * 1566083941U)) - (uint32_t)i;
                i++;
                if (i >= MT_N)
                {
                    st->mt[0] = st->mt[MT_N - 1];
                    i = 1;
                }
            }
            st->mt[0] = 0x80000000U;
        }

        ZEN_SMALL_END
        uint32_t mt_genrand_uint32(RandomState *st)
        {
            static const uint32_t mag01[2] = {0x0U, 0x9908b0dfU};
            uint32_t y;
            if (st->index >= MT_N)
            {
                int kk;
                for (kk = 0; kk < MT_N - MT_M; kk++)
                {
                    y = (st->mt[kk] & 0x80000000U) | (st->mt[kk + 1] & 0x7fffffffU);
                    st->mt[kk] = st->mt[kk + MT_M] ^ (y >> 1) ^ mag01[y & 0x1U];
                }
                for (; kk < MT_N - 1; kk++)
                {
                    y = (st->mt[kk] & 0x80000000U) | (st->mt[kk + 1] & 0x7fffffffU);
                    st->mt[kk] = st->mt[kk + (MT_M - MT_N)] ^ (y >> 1) ^ mag01[y & 0x1U];
                }
                y = (st->mt[MT_N - 1] & 0x80000000U) | (st->mt[0] & 0x7fffffffU);
                st->mt[MT_N - 1] = st->mt[MT_M - 1] ^ (y >> 1) ^ mag01[y & 0x1U];
                st->index = 0;
            }
            y = st->mt[st->index++];
            y ^= (y >> 11);
            y ^= (y << 7) & 0x9d2c5680U;
            y ^= (y << 15) & 0xefc60000U;
            y ^= (y >> 18);
            return y;
        }

        ZEN_SMALL_BEGIN
        double mt_random(RandomState *st)
        {
            const uint32_t a = mt_genrand_uint32(st) >> 5;
            const uint32_t b = mt_genrand_uint32(st) >> 6;
            return (a * 67108864.0 + b) * (1.0 / 9007199254740992.0);
        }

        /* k bits, 0 < k <= 64, built as getrandbits builds them. */
        uint64_t mt_getrandbits(RandomState *st, int k)
        {
            if (k <= 32)
                return mt_genrand_uint32(st) >> (32 - k);
            const uint64_t lo = mt_genrand_uint32(st);
            uint64_t hi = mt_genrand_uint32(st);
            hi >>= (64 - k);
            return lo | (hi << 32);
        }

        /* --- SHA-512, for string seeds (a string seed is hashed into the integer the generator is keyed with) --- */
        struct Sha512
        {
            uint64_t h[8];
            uint8_t block[128];
            uint64_t total;
            int fill;
        };

        const uint64_t SHA_K[80] = {
            0x428a2f98d728ae22ULL, 0x7137449123ef65cdULL, 0xb5c0fbcfec4d3b2fULL, 0xe9b5dba58189dbbcULL, 0x3956c25bf348b538ULL,
            0x59f111f1b605d019ULL, 0x923f82a4af194f9bULL, 0xab1c5ed5da6d8118ULL, 0xd807aa98a3030242ULL, 0x12835b0145706fbeULL,
            0x243185be4ee4b28cULL, 0x550c7dc3d5ffb4e2ULL, 0x72be5d74f27b896fULL, 0x80deb1fe3b1696b1ULL, 0x9bdc06a725c71235ULL,
            0xc19bf174cf692694ULL, 0xe49b69c19ef14ad2ULL, 0xefbe4786384f25e3ULL, 0x0fc19dc68b8cd5b5ULL, 0x240ca1cc77ac9c65ULL,
            0x2de92c6f592b0275ULL, 0x4a7484aa6ea6e483ULL, 0x5cb0a9dcbd41fbd4ULL, 0x76f988da831153b5ULL, 0x983e5152ee66dfabULL,
            0xa831c66d2db43210ULL, 0xb00327c898fb213fULL, 0xbf597fc7beef0ee4ULL, 0xc6e00bf33da88fc2ULL, 0xd5a79147930aa725ULL,
            0x06ca6351e003826fULL, 0x142929670a0e6e70ULL, 0x27b70a8546d22ffcULL, 0x2e1b21385c26c926ULL, 0x4d2c6dfc5ac42aedULL,
            0x53380d139d95b3dfULL, 0x650a73548baf63deULL, 0x766a0abb3c77b2a8ULL, 0x81c2c92e47edaee6ULL, 0x92722c851482353bULL,
            0xa2bfe8a14cf10364ULL, 0xa81a664bbc423001ULL, 0xc24b8b70d0f89791ULL, 0xc76c51a30654be30ULL, 0xd192e819d6ef5218ULL,
            0xd69906245565a910ULL, 0xf40e35855771202aULL, 0x106aa07032bbd1b8ULL, 0x19a4c116b8d2d0c8ULL, 0x1e376c085141ab53ULL,
            0x2748774cdf8eeb99ULL, 0x34b0bcb5e19b48a8ULL, 0x391c0cb3c5c95a63ULL, 0x4ed8aa4ae3418acbULL, 0x5b9cca4f7763e373ULL,
            0x682e6ff3d6b2b8a3ULL, 0x748f82ee5defb2fcULL, 0x78a5636f43172f60ULL, 0x84c87814a1f0ab72ULL, 0x8cc702081a6439ecULL,
            0x90befffa23631e28ULL, 0xa4506cebde82bde9ULL, 0xbef9a3f7b2c67915ULL, 0xc67178f2e372532bULL, 0xca273eceea26619cULL,
            0xd186b8c721c0c207ULL, 0xeada7dd6cde0eb1eULL, 0xf57d4f7fee6ed178ULL, 0x06f067aa72176fbaULL, 0x0a637dc5a2c898a6ULL,
            0x113f9804bef90daeULL, 0x1b710b35131c471bULL, 0x28db77f523047d84ULL, 0x32caab7b40c72493ULL, 0x3c9ebe0a15c9bebcULL,
            0x431d67c49c100d4cULL, 0x4cc5d4becb3e42b6ULL, 0x597f299cfc657e2aULL, 0x5fcb6fab3ad6faecULL, 0x6c44198c4a475817ULL};

        inline uint64_t rotr64(uint64_t x, int n) { return (x >> n) | (x << (64 - n)); }

        void sha512_block(Sha512 *s, const uint8_t *p)
        {
            uint64_t w[80];
            for (int i = 0; i < 16; i++)
            {
                uint64_t v = 0;
                for (int b = 0; b < 8; b++)
                    v = (v << 8) | p[i * 8 + b];
                w[i] = v;
            }
            for (int i = 16; i < 80; i++)
            {
                const uint64_t s0 = rotr64(w[i - 15], 1) ^ rotr64(w[i - 15], 8) ^ (w[i - 15] >> 7);
                const uint64_t s1 = rotr64(w[i - 2], 19) ^ rotr64(w[i - 2], 61) ^ (w[i - 2] >> 6);
                w[i] = w[i - 16] + s0 + w[i - 7] + s1;
            }
            uint64_t a = s->h[0], b = s->h[1], c = s->h[2], d = s->h[3], e = s->h[4], f = s->h[5], g = s->h[6], h = s->h[7];
            for (int i = 0; i < 80; i++)
            {
                const uint64_t S1 = rotr64(e, 14) ^ rotr64(e, 18) ^ rotr64(e, 41);
                const uint64_t ch = (e & f) ^ (~e & g);
                const uint64_t t1 = h + S1 + ch + SHA_K[i] + w[i];
                const uint64_t S0 = rotr64(a, 28) ^ rotr64(a, 34) ^ rotr64(a, 39);
                const uint64_t mj = (a & b) ^ (a & c) ^ (b & c);
                const uint64_t t2 = S0 + mj;
                h = g;
                g = f;
                f = e;
                e = d + t1;
                d = c;
                c = b;
                b = a;
                a = t1 + t2;
            }
            s->h[0] += a; s->h[1] += b; s->h[2] += c; s->h[3] += d;
            s->h[4] += e; s->h[5] += f; s->h[6] += g; s->h[7] += h;
        }

        void sha512(const uint8_t *data, size_t len, uint8_t out[64])
        {
            Sha512 s;
            static const uint64_t init[8] = {0x6a09e667f3bcc908ULL, 0xbb67ae8584caa73bULL, 0x3c6ef372fe94f82bULL, 0xa54ff53a5f1d36f1ULL,
                                             0x510e527fade682d1ULL, 0x9b05688c2b3e6c1fULL, 0x1f83d9abfb41bd6bULL, 0x5be0cd19137e2179ULL};
            memcpy(s.h, init, sizeof init);
            size_t i = 0;
            for (; i + 128 <= len; i += 128)
                sha512_block(&s, data + i);
            uint8_t tail[256];
            const size_t rem = len - i;
            memset(tail, 0, sizeof tail);
            memcpy(tail, data + i, rem);
            tail[rem] = 0x80;
            const size_t tail_len = rem + 1 + 16 <= 128 ? 128 : 256;
            const uint64_t bits = (uint64_t)len * 8;
            for (int b = 0; b < 8; b++)
                tail[tail_len - 1 - b] = (uint8_t)(bits >> (8 * b));
            sha512_block(&s, tail);
            if (tail_len == 256)
                sha512_block(&s, tail + 128);
            for (int k = 0; k < 8; k++)
                for (int b = 0; b < 8; b++)
                    out[k * 8 + b] = (uint8_t)(s.h[k] >> (56 - 8 * b));
        }

        /* hash(float), used when a float is a seed. */
        uint64_t hash_double(double v)
        {
            const uint64_t MOD = ((uint64_t)1 << 61) - 1;
            if (!zen_isfinite(v))
            {
                if (zen_isinf(v))
                    return v > 0 ? (uint64_t)314159 : (uint64_t)(int64_t)-314159;
                return 0;
            }
            int e;
            double m = frexp(v, &e);
            int sign = 1;
            if (m < 0)
            {
                sign = -1;
                m = -m;
            }
            uint64_t x = 0;
            while (m != 0.0)
            {
                x = ((x << 28) & MOD) | (x >> (61 - 28));
                m *= 268435456.0;
                e -= 28;
                const uint64_t y = (uint64_t)m;
                m -= (double)y;
                x += y;
                if (x >= MOD)
                    x -= MOD;
            }
            e = e >= 0 ? e % 61 : 61 - 1 - ((-1 - e) % 61);
            x = ((x << e) & MOD) | (x >> (61 - e));
            if (sign < 0)
                x = (uint64_t)(0 - x);
            if (x == (uint64_t)-1)
                x = (uint64_t)-2;
            return x;
        }

        void seed_from_words(RandomState *st, const uint32_t *words, int n)
        {
            mt_init_by_array(st, words, n > 0 ? n : 1);
            st->has_gauss = false;
        }

        void seed_from_u64(RandomState *st, uint64_t n)
        {
            uint32_t key[2];
            key[0] = (uint32_t)n;
            key[1] = (uint32_t)(n >> 32);
            seed_from_words(st, key, key[1] ? 2 : 1);
        }

        void seed_from_os(RandomState *st)
        {
            uint32_t key[8];
            bool ok = false;
            if (FILE *f = fopen("/dev/urandom", "rb"))
            {
                ok = fread(key, sizeof key, 1, f) == 1;
                fclose(f);
            }
            if (!ok)
            {
                const uint64_t t = (uint64_t)time(nullptr) * 1000003ULL + (uint64_t)clock();
                key[0] = (uint32_t)t;
                key[1] = (uint32_t)(t >> 32);
                key[2] = (uint32_t)(uintptr_t)st;
                key[3] = (uint32_t)((uint64_t)(uintptr_t)st >> 32);
                for (int i = 4; i < 8; i++)
                    key[i] = key[i - 4] * 2654435761U + (uint32_t)i;
            }
            seed_from_words(st, key, 8);
        }

        /* seed(a) for any value a script may pass. False with the error set. */
        bool seed_from_value(VM *vm, RandomState *st, Value a)
        {
            if (is_nil(a))
            {
                seed_from_os(st);
                return true;
            }
            if (is_int(a) || is_bool(a))
            {
                const int64_t v = to_integer(a);
                seed_from_u64(st, v < 0 ? 0 - (uint64_t)v : (uint64_t)v);
                return true;
            }
            if (is_float(a))
            {
                seed_from_u64(st, hash_double(a.as.number));
                return true;
            }
            if (is_string(a))
            {
                ObjString *s = as_string(a);
                const int len = s->length;
                uint8_t digest[64];
                sha512((const uint8_t *)s->chars, (size_t)len, digest);
                /* int.from_bytes(text + digest, 'big'), then 32-bit words, least significant first */
                const int total = len + 64;
                const int nwords = (total + 3) / 4;
                uint32_t *words = new uint32_t[(size_t)nwords];
                for (int w = 0; w < nwords; w++)
                {
                    uint32_t word = 0;
                    for (int b = 0; b < 4; b++)
                    {
                        const int pos = total - 1 - (w * 4 + b);
                        if (pos < 0)
                            break;
                        const uint8_t byte = pos < len ? (uint8_t)s->chars[pos] : digest[pos - len];
                        word |= (uint32_t)byte << (8 * b);
                    }
                    words[w] = word;
                }
                int used = nwords;
                while (used > 1 && words[used - 1] == 0)
                    used--;
                seed_from_words(st, words, used);
                delete[] words;
                return true;
            }
            vm->runtime_error("TypeError: The only supported seed types are: None, int, float, str.");
            return false;
        }

        /* ---- argument helpers ---- */

        bool arg_at(VM *vm, Value *args, int nargs, int pos, const char *name, Value *out)
        {
            if (pos < nargs)
            {
                *out = args[pos];
                return true;
            }
            if (ObjMap *kw = vm->kwargs())
            {
                bool found = false;
                Value v = map_get(kw, val_obj((Obj *)vm->make_string(name)), &found);
                if (found)
                {
                    *out = v;
                    return true;
                }
            }
            return false;
        }

        /* More positional arguments than the method takes: the TypeError CPython gives. */
        bool too_many_args(VM *vm, int nargs, int max, const char *name)
        {
            if (nargs <= max)
                return false;
            vm->runtime_error("TypeError: Random.%s() takes at most %d positional arguments (%d given)", name, max, nargs);
            return true;
        }

        bool as_index(VM *vm, Value v, int64_t *out)
        {
            if (is_int(v) || is_bool(v))
            {
                *out = to_integer(v);
                return true;
            }
            vm->runtime_error("TypeError: '%s' object cannot be interpreted as an integer", zen_type_name(v));
            return false;
        }

        bool as_real(VM *vm, Value v, double *out)
        {
            if (is_int(v) || is_float(v) || is_bool(v))
            {
                *out = to_number(v);
                return true;
            }
            vm->runtime_error("TypeError: must be real number, not %s", zen_type_name(v));
            return false;
        }

        ZEN_SMALL_END
        RandomState *state_of(VM *vm, Value *args)
        {
            Value self = args[-1];
            if (!is_instance(self) || !as_instance(self)->native_data)
            {
                vm->runtime_error("TypeError: descriptor requires a 'Random' object");
                return nullptr;
            }
            return (RandomState *)as_instance(self)->native_data;
        }

        ZEN_SMALL_BEGIN
        int64_t floor_div(int64_t a, int64_t b)
        {
            int64_t q = a / b;
            if ((a % b != 0) && ((a < 0) != (b < 0)))
                q--;
            return q;
        }

        int bit_length(uint64_t n)
        {
            int k = 0;
            while (n)
            {
                k++;
                n >>= 1;
            }
            return k;
        }

        ZEN_SMALL_END
        int64_t randbelow(RandomState *st, int64_t n)
        {
            const int k = bit_length((uint64_t)n);
            uint64_t r = mt_getrandbits(st, k);
            while (r >= (uint64_t)n)
                r = mt_getrandbits(st, k);
            return (int64_t)r;
        }

        /* ---- the Random class ---- */

        ZEN_SMALL_BEGIN
        void *random_ctor(VM *vm, int argc, Value *args)
        {
            RandomState *st = new RandomState();
            st->has_gauss = false;
            st->gauss_next = 0.0;
            Value seed = val_nil();
            if (argc >= 1)
                seed = args[0];
            else
                arg_at(vm, args, 0, 0, "x", &seed);
            if (!seed_from_value(vm, st, seed))
            {
                delete st;
                return nullptr;
            }
            return st;
        }

        void random_dtor(VM *, void *data) { delete (RandomState *)data; }

        int rnd_seed(VM *vm, Value *args, int nargs)
        {
            RandomState *st = state_of(vm, args);
            if (!st)
                return -1;
            if (too_many_args(vm, nargs, 2, "seed"))
                return -1;
            Value a = val_nil();
            arg_at(vm, args, nargs, 0, "a", &a);
            if (!seed_from_value(vm, st, a))
                return -1;
            return 0;
        }

        ZEN_SMALL_END
        int rnd_random(VM *vm, Value *args, int nargs)
        {
            RandomState *st = state_of(vm, args);
            if (!st)
                return -1;
            if (nargs != 0)
            {
                vm->runtime_error("TypeError: random() takes no arguments (%d given)", nargs);
                return -1;
            }
            args[0] = val_float(mt_random(st));
            return 1;
        }

        int rnd_getrandbits(VM *vm, Value *args, int nargs)
        {
            RandomState *st = state_of(vm, args);
            if (!st)
                return -1;
            int64_t k;
            if (nargs != 1 || !as_index(vm, args[0], &k))
            {
                if (!vm->had_error())
                    vm->runtime_error("TypeError: getrandbits() takes exactly one argument (%d given)", nargs);
                return -1;
            }
            if (k < 0)
            {
                vm->runtime_error("ValueError: number of bits must be non-negative");
                return -1;
            }
            if (k > 64)
            {
                vm->runtime_error("OverflowError: getrandbits() supports at most 64 bits");
                return -1;
            }
            args[0] = k == 0 ? val_int(0) : val_int((int64_t)mt_getrandbits(st, (int)k));
            return 1;
        }

        int rnd_randrange(VM *vm, Value *args, int nargs)
        {
            RandomState *st = state_of(vm, args);
            if (!st)
                return -1;
            if (too_many_args(vm, nargs, 3, "randrange"))
                return -1;
            Value vstart, vstop = val_nil(), vstep = val_int(1);
            const bool has_stop = arg_at(vm, args, nargs, 1, "stop", &vstop) && !is_nil(vstop);
            const bool has_step = arg_at(vm, args, nargs, 2, "step", &vstep);
            if (!arg_at(vm, args, nargs, 0, "start", &vstart))
            {
                vm->runtime_error("TypeError: Random.randrange() missing 1 required positional argument: 'start'");
                return -1;
            }
            int64_t istart;
            if (!as_index(vm, vstart, &istart))
                return -1;
            if (!has_stop)
            {
                if (has_step)
                {
                    vm->runtime_error("TypeError: Missing a non-None stop argument");
                    return -1;
                }
                if (istart > 0)
                {
                    args[0] = val_int(randbelow(st, istart));
                    return 1;
                }
                vm->runtime_error("ValueError: empty range for randrange()");
                return -1;
            }
            int64_t istop, istep = 1;
            if (!as_index(vm, vstop, &istop) || !as_index(vm, vstep, &istep))
                return -1;
            const int64_t width = istop - istart;
            if (istep == 1)
            {
                if (width > 0)
                {
                    args[0] = val_int(istart + randbelow(st, width));
                    return 1;
                }
                vm->runtime_error("ValueError: empty range in randrange(%lld, %lld)", (long long)istart, (long long)istop);
                return -1;
            }
            int64_t n;
            if (istep > 0)
                n = floor_div(width + istep - 1, istep);
            else if (istep < 0)
                n = floor_div(width + istep + 1, istep);
            else
            {
                vm->runtime_error("ValueError: zero step for randrange()");
                return -1;
            }
            if (n <= 0)
            {
                vm->runtime_error("ValueError: empty range in randrange(%lld, %lld, %lld)", (long long)istart, (long long)istop, (long long)istep);
                return -1;
            }
            args[0] = val_int(istart + istep * randbelow(st, n));
            return 1;
        }

        int rnd_randint(VM *vm, Value *args, int nargs)
        {
            RandomState *st = state_of(vm, args);
            if (!st)
                return -1;
            if (too_many_args(vm, nargs, 2, "randint"))
                return -1;
            Value va, vb;
            if (!arg_at(vm, args, nargs, 0, "a", &va) || !arg_at(vm, args, nargs, 1, "b", &vb))
            {
                vm->runtime_error("TypeError: Random.randint() missing required positional arguments: 'a' and 'b'");
                return -1;
            }
            int64_t a, b;
            if (!as_index(vm, va, &a) || !as_index(vm, vb, &b))
                return -1;
            const int64_t width = b + 1 - a;
            if (width <= 0)
            {
                vm->runtime_error("ValueError: empty range in randrange(%lld, %lld)", (long long)a, (long long)(b + 1));
                return -1;
            }
            args[0] = val_int(a + randbelow(st, width));
            return 1;
        }

        int rnd_uniform(VM *vm, Value *args, int nargs)
        {
            RandomState *st = state_of(vm, args);
            if (!st)
                return -1;
            if (too_many_args(vm, nargs, 2, "uniform"))
                return -1;
            Value va, vb;
            if (!arg_at(vm, args, nargs, 0, "a", &va) || !arg_at(vm, args, nargs, 1, "b", &vb))
            {
                vm->runtime_error("TypeError: Random.uniform() missing required positional arguments: 'a' and 'b'");
                return -1;
            }
            double a, b;
            if (!as_real(vm, va, &a) || !as_real(vm, vb, &b))
                return -1;
            args[0] = val_float(a + (b - a) * mt_random(st));
            return 1;
        }

        /* Number of items and a way to read them, for lists, strings and ranges; an instance that can be walked (a
        ** deque, a class with __getitem__) becomes the list of its items first. */
        bool sequence_length(VM *vm, Value &seq, int64_t *n)
        {
            if (is_instance(seq) && vm->instance_iterable(seq) && !zen_spread_to_array(vm, seq, &seq))
                return false;
            if (is_range(seq))
            {
                const uint64_t count = range_count(as_range(seq));
                if (count > (uint64_t)INT64_MAX)
                {
                    vm->runtime_error("OverflowError: Python int too large to convert to C ssize_t");
                    return false;
                }
                *n = (int64_t)count;
                return true;
            }
            if (is_array(seq))
            {
                *n = arr_count(as_array(seq));
                return true;
            }
            if (is_string(seq))
            {
                int64_t count = 0;
                ObjString *s = as_string(seq);
                for (int i = 0; i < s->length; i++)
                    if (((unsigned char)s->chars[i] & 0xC0) != 0x80)
                        count++;
                *n = count;
                return true;
            }
            vm->runtime_error("TypeError: object of type '%s' has no len()", zen_type_name(seq));
            return false;
        }

        Value sequence_item(VM *vm, Value seq, int64_t index)
        {
            if (is_array(seq))
                return as_array(seq)->data[index];
            if (is_range(seq))
            {
                int64_t item = 0;
                range_item(as_range(seq), (uint64_t)index, &item);
                return val_int(item);
            }
            ObjString *s = as_string(seq);
            int64_t chars = 0;
            int i = 0;
            while (i < s->length)
            {
                int len = 1;
                const unsigned char lead = (unsigned char)s->chars[i];
                if (lead >= 0xF0) len = 4;
                else if (lead >= 0xE0) len = 3;
                else if (lead >= 0xC0) len = 2;
                if (chars == index)
                    return val_obj((Obj *)vm->make_string(s->chars + i, len));
                i += len;
                chars++;
            }
            return val_nil();
        }

        int rnd_choice(VM *vm, Value *args, int nargs)
        {
            RandomState *st = state_of(vm, args);
            if (!st)
                return -1;
            if (too_many_args(vm, nargs, 1, "choice"))
                return -1;
            Value seq;
            if (!arg_at(vm, args, nargs, 0, "seq", &seq))
            {
                vm->runtime_error("TypeError: Random.choice() missing 1 required positional argument: 'seq'");
                return -1;
            }
            int64_t n;
            if (!sequence_length(vm, seq, &n))
                return -1;
            if (n == 0)
            {
                vm->runtime_error("IndexError: Cannot choose from an empty sequence");
                return -1;
            }
            args[0] = sequence_item(vm, seq, randbelow(st, n));
            return 1;
        }

        int rnd_shuffle(VM *vm, Value *args, int nargs)
        {
            RandomState *st = state_of(vm, args);
            if (!st)
                return -1;
            if (too_many_args(vm, nargs, 1, "shuffle"))
                return -1;
            Value seq;
            if (!arg_at(vm, args, nargs, 0, "x", &seq))
            {
                vm->runtime_error("TypeError: Random.shuffle() missing 1 required positional argument: 'x'");
                return -1;
            }
            if (!is_array(seq))
            {
                vm->runtime_error("TypeError: '%s' object does not support item assignment", zen_type_name(seq));
                return -1;
            }
            ObjArray *arr = as_array(seq);
            for (int64_t i = arr_count(arr) - 1; i >= 1; i--)
            {
                const int64_t j = randbelow(st, i + 1);
                const Value t = arr->data[i];
                arr->data[i] = arr->data[j];
                arr->data[j] = t;
            }
            return 0;
        }

        ZEN_SMALL_BEGIN
        int rnd_sample(VM *vm, Value *args, int nargs)
        {
            RandomState *st = state_of(vm, args);
            if (!st)
                return -1;
            if (too_many_args(vm, nargs, 2, "sample"))
                return -1;
            Value pop, vk;
            if (!arg_at(vm, args, nargs, 0, "population", &pop) || !arg_at(vm, args, nargs, 1, "k", &vk))
            {
                vm->runtime_error("TypeError: Random.sample() missing required arguments: 'population' and 'k'");
                return -1;
            }
            int64_t n, k;
            if (is_map(pop) || is_set(pop))
            {
                vm->runtime_error("TypeError: Population must be a sequence.  For dicts or sets, use sorted(d).");
                return -1;
            }
            if (!sequence_length(vm, pop, &n) || !as_index(vm, vk, &k))
                return -1;
            if (k < 0 || k > n)
            {
                vm->runtime_error("ValueError: Sample larger than population or is negative");
                return -1;
            }
            GC *gc = &vm->get_gc();
            ObjArray *result = new_array(gc);
            Value result_val = val_obj((Obj *)result);
            int64_t setsize = 21;
            if (k > 5)
                setsize += (int64_t)pow(4.0, ceil(log((double)k * 3.0) / log(4.0)));
            if (n <= setsize)
            {
                ObjArray *pool = new_array(gc);
                for (int64_t i = 0; i < n; i++)
                    array_push(gc, pool, sequence_item(vm, pop, i));
                for (int64_t i = 0; i < k; i++)
                {
                    const int64_t j = randbelow(st, n - i);
                    array_push(gc, result, pool->data[j]);
                    pool->data[j] = pool->data[n - i - 1];
                }
            }
            else
            {
                ObjMap *selected = new_map(gc);
                for (int64_t i = 0; i < k; i++)
                {
                    int64_t j = randbelow(st, n);
                    while (map_contains(selected, val_int(j)))
                        j = randbelow(st, n);
                    map_set(gc, selected, val_int(j), val_bool(true));
                    array_push(gc, result, sequence_item(vm, pop, j));
                }
            }
            args[0] = result_val;
            return 1;
        }

        int rnd_choices(VM *vm, Value *args, int nargs)
        {
            RandomState *st = state_of(vm, args);
            if (!st)
                return -1;
            Value pop, weights = val_nil(), cum = val_nil(), vk = val_int(1);
            if (!arg_at(vm, args, nargs, 0, "population", &pop))
            {
                vm->runtime_error("TypeError: Random.choices() missing 1 required positional argument: 'population'");
                return -1;
            }
            arg_at(vm, args, nargs, 1, "weights", &weights);
            arg_at(vm, args, nargs, 99, "cum_weights", &cum);
            arg_at(vm, args, nargs, 99, "k", &vk);
            int64_t n, k;
            if (!sequence_length(vm, pop, &n) || !as_index(vm, vk, &k))
                return -1;
            GC *gc = &vm->get_gc();
            ObjArray *result = new_array(gc);
            Value result_val = val_obj((Obj *)result);
            const bool has_w = !is_nil(weights), has_c = !is_nil(cum);
            if (!has_w && !has_c)
            {
                if (n == 0 && k > 0)
                {
                    vm->runtime_error("IndexError: Cannot choose from an empty sequence");
                    return -1;
                }
                for (int64_t i = 0; i < k; i++)
                    array_push(gc, result, sequence_item(vm, pop, (int64_t)floor(mt_random(st) * (double)n)));
                args[0] = result_val;
                return 1;
            }
            if (has_w && has_c)
            {
                vm->runtime_error("TypeError: Cannot specify both weights and cumulative weights");
                return -1;
            }
            double *cw = new double[(size_t)(n > 0 ? n : 1)];
            if (has_w)
            {
                if (!is_array(weights) || arr_count(as_array(weights)) != n)
                {
                    delete[] cw;
                    vm->runtime_error("ValueError: The number of weights does not match the population");
                    return -1;
                }
                double acc = 0.0;
                for (int64_t i = 0; i < n; i++)
                {
                    acc += to_number(as_array(weights)->data[i]);
                    cw[i] = acc;
                }
            }
            else
            {
                if (!is_array(cum) || arr_count(as_array(cum)) != n)
                {
                    delete[] cw;
                    vm->runtime_error("ValueError: The number of weights does not match the population");
                    return -1;
                }
                for (int64_t i = 0; i < n; i++)
                    cw[i] = to_number(as_array(cum)->data[i]);
            }
            const double total = (n > 0 ? cw[n - 1] : 0.0) + 0.0;
            if (total <= 0.0)
            {
                delete[] cw;
                vm->runtime_error("ValueError: Total of weights must be greater than zero");
                return -1;
            }
            if (!zen_isfinite(total))
            {
                delete[] cw;
                vm->runtime_error("ValueError: Total of weights must be finite");
                return -1;
            }
            const int64_t hi = n - 1;
            for (int64_t i = 0; i < k; i++)
            {
                const double x = mt_random(st) * total;
                int64_t lo = 0, h = hi;
                while (lo < h)
                {
                    const int64_t mid = (lo + h) / 2;
                    if (x < cw[mid])
                        h = mid;
                    else
                        lo = mid + 1;
                }
                array_push(gc, result, sequence_item(vm, pop, lo));
            }
            delete[] cw;
            args[0] = result_val;
            return 1;
        }

        ZEN_SMALL_END
        int rnd_gauss(VM *vm, Value *args, int nargs)
        {
            RandomState *st = state_of(vm, args);
            if (!st)
                return -1;
            double mu = 0.0, sigma = 1.0;
            Value v;
            if (arg_at(vm, args, nargs, 0, "mu", &v) && !as_real(vm, v, &mu))
                return -1;
            if (arg_at(vm, args, nargs, 1, "sigma", &v) && !as_real(vm, v, &sigma))
                return -1;
            double z;
            if (st->has_gauss)
            {
                z = st->gauss_next;
                st->has_gauss = false;
            }
            else
            {
                const double x2pi = mt_random(st) * (2.0 * 3.14159265358979323846);
                const double g2rad = sqrt(-2.0 * log(1.0 - mt_random(st)));
                z = cos(x2pi) * g2rad;
                st->gauss_next = sin(x2pi) * g2rad;
                st->has_gauss = true;
            }
            args[0] = val_float(mu + z * sigma);
            return 1;
        }

        ZEN_SMALL_BEGIN
        int rnd_normalvariate(VM *vm, Value *args, int nargs)
        {
            RandomState *st = state_of(vm, args);
            if (!st)
                return -1;
            double mu = 0.0, sigma = 1.0;
            Value v;
            if (arg_at(vm, args, nargs, 0, "mu", &v) && !as_real(vm, v, &mu))
                return -1;
            if (arg_at(vm, args, nargs, 1, "sigma", &v) && !as_real(vm, v, &sigma))
                return -1;
            const double magic = 4.0 * exp(-0.5) / sqrt(2.0);
            double z;
            while (true)
            {
                const double u1 = mt_random(st);
                const double u2 = 1.0 - mt_random(st);
                z = magic * (u1 - 0.5) / u2;
                const double zz = z * z / 4.0;
                if (zz <= -log(u2))
                    break;
            }
            args[0] = val_float(mu + z * sigma);
            return 1;
        }

        int rnd_triangular(VM *vm, Value *args, int nargs)
        {
            RandomState *st = state_of(vm, args);
            if (!st)
                return -1;
            double low = 0.0, high = 1.0;
            Value v;
            if (arg_at(vm, args, nargs, 0, "low", &v) && !as_real(vm, v, &low))
                return -1;
            if (arg_at(vm, args, nargs, 1, "high", &v) && !as_real(vm, v, &high))
                return -1;
            double u = mt_random(st);
            double c = 0.5;
            if (arg_at(vm, args, nargs, 2, "mode", &v) && !is_nil(v))
            {
                double mode;
                if (!as_real(vm, v, &mode))
                    return -1;
                if (high == low)
                {
                    args[0] = val_float(low);
                    return 1;
                }
                c = (mode - low) / (high - low);
            }
            else if (high == low)
            {
                args[0] = val_float(low);
                return 1;
            }
            if (u > c)
            {
                u = 1.0 - u;
                c = 1.0 - c;
                const double t = low;
                low = high;
                high = t;
            }
            args[0] = val_float(low + (high - low) * sqrt(u * c));
            return 1;
        }

        int rnd_expovariate(VM *vm, Value *args, int nargs)
        {
            RandomState *st = state_of(vm, args);
            if (!st)
                return -1;
            double lambd = 1.0;
            Value v;
            if (arg_at(vm, args, nargs, 0, "lambd", &v) && !as_real(vm, v, &lambd))
                return -1;
            if (lambd == 0.0)
            {
                vm->runtime_error("ZeroDivisionError: float division by zero");
                return -1;
            }
            args[0] = val_float(-log(1.0 - mt_random(st)) / lambd);
            return 1;
        }

        /* getstate(): CPython's layout, (3, mt[0..623] + (index,), gauss_next or None), with lists for the tuples.
        ** The generator is the same MT19937, so a state saved by one runs the same numbers in the other. */
        int rnd_getstate(VM *vm, Value *args, int nargs)
        {
            RandomState *st = state_of(vm, args);
            if (!st)
                return -1;
            if (nargs != 0)
            {
                vm->runtime_error("TypeError: getstate() takes no arguments (%d given)", nargs);
                return -1;
            }
            GC *gc = &vm->get_gc();
            ObjArray *internal = new_tuple(gc, MT_N + 1);
            for (int i = 0; i < MT_N; i++)
                array_push(gc, internal, val_int((int64_t)st->mt[i]));
            array_push(gc, internal, val_int(st->index));
            ObjArray *state = new_tuple(gc, 3);
            array_push(gc, state, val_int(3));
            array_push(gc, state, val_obj((Obj *)internal));
            array_push(gc, state, st->has_gauss ? val_float(st->gauss_next) : val_nil());
            args[0] = val_obj((Obj *)state);
            return 1;
        }

        /* setstate(state): what getstate() gave (here or in CPython, after a JSON round trip of lists). */
        int rnd_setstate(VM *vm, Value *args, int nargs)
        {
            RandomState *st = state_of(vm, args);
            if (!st)
                return -1;
            if (nargs != 1 || !is_array(args[0]) || arr_count(as_array(args[0])) != 3)
            {
                vm->runtime_error("TypeError: setstate() takes a state from getstate()");
                return -1;
            }
            ObjArray *state = as_array(args[0]);
            if (!is_int(state->data[0]) || to_integer(state->data[0]) != 3)
            {
                vm->runtime_error("ValueError: state with version %s passed to Random.setstate() of version 3",
                                  is_int(state->data[0]) ? "other" : "?");
                return -1;
            }
            const Value internal = state->data[1];
            const Value gauss = state->data[2];
            if (!is_array(internal) || !(is_nil(gauss) || is_float(gauss) || is_int(gauss)))
            {
                vm->runtime_error("TypeError: state vector must be a tuple");
                return -1;
            }
            if (arr_count(as_array(internal)) != MT_N + 1)
            {
                vm->runtime_error("ValueError: state vector is the wrong size");
                return -1;
            }
            ObjArray *words = as_array(internal);
            for (int i = 0; i <= MT_N; i++)
            {
                const Value w = words->data[i];
                const int64_t v = is_int(w) ? to_integer(w) : -1;
                if (v < 0 || v > (i < MT_N ? 0xFFFFFFFFLL : (int64_t)MT_N))
                {
                    vm->runtime_error("ValueError: invalid state");
                    return -1;
                }
            }
            for (int i = 0; i < MT_N; i++)
                st->mt[i] = (uint32_t)to_integer(words->data[i]);
            st->index = (int)to_integer(words->data[MT_N]);
            st->has_gauss = !is_nil(gauss);
            st->gauss_next = st->has_gauss ? to_number(gauss) : 0.0;
            return 0;
        }

        struct RandomMethod
        {
            const char *name;
            NativeFn fn;
        };

        const RandomMethod random_methods[] = {
            {"seed", rnd_seed},
            {"random", rnd_random},
            {"getrandbits", rnd_getrandbits},
            {"randrange", rnd_randrange},
            {"randint", rnd_randint},
            {"uniform", rnd_uniform},
            {"choice", rnd_choice},
            {"shuffle", rnd_shuffle},
            {"sample", rnd_sample},
            {"choices", rnd_choices},
            {"gauss", rnd_gauss},
            {"normalvariate", rnd_normalvariate},
            {"triangular", rnd_triangular},
            {"expovariate", rnd_expovariate},
            {"getstate", rnd_getstate},
            {"setstate", rnd_setstate},
        };

        void random_lib_init(VM *vm)
        {
            VM::ClassBuilder builder = vm->def_class("Random");
            builder.ctor(random_ctor).dtor(random_dtor);
            for (const RandomMethod &m : random_methods)
                builder.method(m.name, m.fn, -1);
            ObjClass *klass = builder.end(false);
            vm->module_define("Random", val_obj((Obj *)klass));

            /* The module-level functions are methods of one hidden generator. */
            Value shared = vm->make_instance(klass);
            if (vm->had_error() || is_nil(shared))
                return;
            RandomState *st = (RandomState *)as_instance(shared)->native_data;
            seed_from_os(st);
            GC *gc = &vm->get_gc();
            for (const RandomMethod &m : random_methods)
            {
                const int len = (int)strlen(m.name);
                ObjString *name = intern_string(gc, m.name, len, hash_string(m.name, len));
                Value fn = val_obj((Obj *)new_native(gc, m.fn, -1, name, 0));
                vm->module_define(m.name, val_obj((Obj *)new_bound_method(gc, shared, fn)));
            }
        }
        ZEN_SMALL_END
    } /* namespace */

    extern const NativeLib zen_lib_random = {
        "random",
        nullptr, 0,
        nullptr, 0,
        random_lib_init,
    };

} /* namespace zen */
