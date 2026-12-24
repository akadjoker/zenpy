#include "zen_arena.h"
#include <cstdlib>
#include <cstring>
#include <cassert>
#include <cstdio>
#ifdef _WIN32
#include <malloc.h>
#endif

namespace zen
{

/* The VM has no way back from a failed allocation: say so and stop, rather than write through a null pointer. */
#if defined(__GNUC__) || defined(__clang__)
__attribute__((noinline, cold, noreturn))
#endif
void out_of_memory(size_t size)
{
    fprintf(stderr, "[zen runtime error] MemoryError: out of memory (%zu bytes)\n", size);
    fflush(stderr);
    _Exit(1);
}

void *checked(void *p, size_t size)
{
    if (p == nullptr && size != 0)
        out_of_memory(size);
    return p;
}

/* Block sizes: 14 buckets covering 16..640 bytes */
int Arena::s_block_sizes[kArenaNumBuckets] = {
    16, 32, 64, 96, 128, 160, 192, 224, 256, 320, 384, 448, 512, 640
};
uint8_t Arena::s_size_to_bucket[kArenaMaxBlockSize + 1];
bool Arena::s_lookup_initialized = false;
uint64_t Arena::s_block_starts[kArenaNumBuckets][kObjPageWords];

/* Memory aligned to kObjPageSize (Zenc's alignedBlock). */
static char *aligned_pages(size_t bytes)
{
    void *p = nullptr;
#ifdef _WIN32
    p = _aligned_malloc(bytes, kObjPageSize);
#else
    if (posix_memalign(&p, kObjPageSize, bytes) != 0)
        p = nullptr;
#endif
    return (char *)checked(p, bytes);
}

static void aligned_pages_free(char *p)
{
#ifdef _WIN32
    _aligned_free(p);
#else
    free(p);
#endif
}

void arena_init(Arena *a)
{
    a->chunk_count = 0;
    a->chunk_capacity = kArenaChunkArrayIncrement;
    a->chunks = (ArenaChunk *)malloc(sizeof(ArenaChunk) * a->chunk_capacity);
    memset(a->chunks, 0, sizeof(ArenaChunk) * a->chunk_capacity);

    for (int i = 0; i < kArenaNumBuckets; i++)
        a->free_lists[i] = nullptr;

    a->bytes_allocated = 0;
    a->bytes_reserved = 0;

    a->pages = nullptr;
    a->page_count = 0;
    a->page_capacity = 0;
    memset(a->bins, 0, sizeof(a->bins));
    a->regions = nullptr;
    a->region_count = 0;
    a->region_capacity = 0;
    a->region_hint = 0;
    a->region_bytes = 0;
    a->big = nullptr;

    /* One table for every Arena in the process: built once, thread-safely, on the first one. */
    static const bool lookup_ready = []()
    {
        int j = 0;
        for (int i = 1; i <= kArenaMaxBlockSize; i++)
        {
            assert(j < kArenaNumBuckets);
            if (i <= Arena::s_block_sizes[j])
                Arena::s_size_to_bucket[i] = (uint8_t)j;
            else
            {
                ++j;
                Arena::s_size_to_bucket[i] = (uint8_t)j;
            }
        }
        for (int b = 1; b < kArenaNumBuckets; b++)
        {
            const int size = Arena::s_block_sizes[b];
            assert(size % (1 << kObjGranuleShift) == 0);
            for (int at = kObjPageHeader; at + size <= kObjPageSize; at += size)
                Arena::s_block_starts[b][at >> kObjWordSpanShift] |= 1ull << ((at >> kObjGranuleShift) & 63);
        }
        Arena::s_lookup_initialized = true;
        return true;
    }();
    (void)lookup_ready;
}

void arena_destroy(Arena *a)
{
    for (int i = 0; i < a->chunk_count; i++)
        free(a->chunks[i].blocks);
    free(a->chunks);
    a->chunks = nullptr;
    a->chunk_count = 0;
    a->chunk_capacity = 0;
    arena_obj_free_pages(a);
    free(a->regions);
    a->regions = nullptr;
    a->region_capacity = 0;
    free(a->pages);
    a->pages = nullptr;
    a->page_capacity = 0;
    while (a->big)
    {
        BigObj *next = a->big->next;
        free(a->big);
        a->big = next;
    }
}

size_t arena_obj_block_size(size_t size)
{
    if (size > (size_t)kArenaMaxBlockSize)
        return size;
    const int index = Arena::s_size_to_bucket[size];
    return (size_t)Arena::s_block_sizes[index + (index == 0)];
}

/* The first regions are small, so that a small heap stays small (Zenc's takePageMemory). */
static ObjRegion *obj_region_new(Arena *a)
{
    int n = a->page_count / 4;
    n = n < 4 ? 4 : n > kObjRegionPages ? kObjRegionPages : n;
    if (a->region_count == a->region_capacity)
    {
        const int cap = a->region_capacity ? a->region_capacity * 2 : 16;
        a->regions = (ObjRegion **)checked(realloc(a->regions, sizeof(ObjRegion *) * cap), sizeof(ObjRegion *) * cap);
        a->region_capacity = cap;
    }
    ObjRegion *r = (ObjRegion *)checked(malloc(sizeof(ObjRegion)), sizeof(ObjRegion));
    r->mem = aligned_pages((size_t)n * kObjPageSize);
    r->pages = n;
    r->free_pages = (1u << n) - 1;
    a->regions[a->region_count++] = r;
    a->region_bytes += (size_t)n * kObjPageSize;
    a->bytes_reserved += (size_t)n * kObjPageSize;
    return r;
}

static void obj_region_free(Arena *a, ObjRegion *r)
{
    const size_t bytes = (size_t)r->pages * kObjPageSize;
    a->region_bytes -= bytes;
    a->bytes_reserved -= bytes;
    ZEN_UNPOISON(r->mem, bytes);
    aligned_pages_free(r->mem);
    free(r);
}

void arena_obj_free_pages(Arena *a)
{
    for (int i = 0; i < a->region_count; i++)
        obj_region_free(a, a->regions[i]);
    a->region_count = 0;
    a->region_hint = 0;
    a->page_count = 0;
    memset(a->bins, 0, sizeof(a->bins));
}

static ObjPage *obj_page_new(Arena *a, int index)
{
    while (a->region_hint < a->region_count && a->regions[a->region_hint]->free_pages == 0)
        a->region_hint++;
    ObjRegion *r = a->region_hint < a->region_count ? a->regions[a->region_hint] : obj_region_new(a);
    if (a->page_count == a->page_capacity)
    {
        const int cap = a->page_capacity ? a->page_capacity * 2 : 64;
        a->pages = (ObjPage **)checked(realloc(a->pages, sizeof(ObjPage *) * cap), sizeof(ObjPage *) * cap);
        a->page_capacity = cap;
    }
    ObjPage *pg = (ObjPage *)(r->mem + (size_t)ctz64(r->free_pages) * kObjPageSize);
    r->free_pages &= r->free_pages - 1;
    a->pages[a->page_count++] = pg;
    memset(pg, 0, sizeof(ObjPage));
    pg->region = r;
    pg->block_size = Arena::s_block_sizes[index];
    pg->bucket = index;
    ZEN_POISON((char *)pg + kObjPageHeader, kObjPageSize - kObjPageHeader);
    return pg;
}

void arena_obj_page_release(Arena *a, ObjPage *pg)
{
    pg->region->free_pages |= 1u << (((char *)pg - pg->region->mem) / kObjPageSize);
    a->region_hint = 0;
}

void arena_obj_trim(Arena *a, size_t keep)
{
    for (int i = a->region_count - 1; i >= 0 && a->region_bytes > keep; i--)
    {
        ObjRegion *r = a->regions[i];
        if (r->free_pages != (1u << r->pages) - 1 || a->region_bytes - (size_t)r->pages * kObjPageSize < keep)
            continue;
        obj_region_free(a, r);
        a->regions[i] = a->regions[--a->region_count];
        a->region_hint = 0;
    }
}

#if defined(__GNUC__) || defined(__clang__)
__attribute__((noinline))
#endif
void arena_obj_refill(Arena *a, int index)
{
    ObjBin &b = a->bins[index];
    const uint64_t *starts = Arena::s_block_starts[index];
    for (;;)
    {
        ObjPage *pg = b.page;
        if (pg)
            while (++b.word < kObjPageWords)
            {
                const uint64_t bits = starts[b.word] & ~pg->alloc[b.word];
                if (bits)
                {
                    pg->alloc[b.word] |= bits;
                    b.at = (char *)pg + ((size_t)b.word << kObjWordSpanShift);
                    b.free = bits;
                    return;
                }
            }
        pg = b.partial;
        if (pg)
            b.partial = pg->next;
        else
            pg = obj_page_new(a, index);
        b.page = pg;
        b.word = -1;
    }
}

void arena_obj_close_bins(Arena *a)
{
    for (int i = 0; i < kArenaNumBuckets; i++)
    {
        ObjBin &b = a->bins[i];
        if (b.free)
            b.page->alloc[b.word] &= ~b.free;
        b.free = 0;
        b.page = nullptr;
        b.partial = nullptr;
    }
}

void *arena_alloc_big_obj(Arena *a, size_t size)
{
    BigObj *h = (BigObj *)checked(malloc(sizeof(BigObj) + size), sizeof(BigObj) + size);
    h->next = a->big;
    h->size = size;
    a->big = h;
    a->bytes_allocated += size;
    return h + 1;
}

void *arena_alloc(Arena *a, size_t size)
{
    if (size == 0) return nullptr;

    /* Large allocation — fallback to malloc */
    if (size > (size_t)kArenaMaxBlockSize)
    {
        a->bytes_allocated += size;
        return checked(malloc(size), size);
    }

    int index = Arena::s_size_to_bucket[size];
    int block_size = Arena::s_block_sizes[index];

    /* Fast path: pop from free-list */
    if (a->free_lists[index])
    {
        ArenaBlock *block = a->free_lists[index];
        ZEN_UNPOISON(block, size < sizeof(ArenaBlock) ? sizeof(ArenaBlock) : size);
        a->free_lists[index] = block->next;
#if defined(__GNUC__) || defined(__clang__)
        /* The next pop reads it and swept lists are scattered. Never a null address: it would walk the page tables. */
        __builtin_prefetch(block->next ? block->next : block, 1, 3);
#endif
        a->bytes_allocated += block_size;
        return block;
    }

    /* Grow chunk array if needed */
    if (a->chunk_count == a->chunk_capacity)
    {
        ArenaChunk *old = a->chunks;
        a->chunk_capacity += kArenaChunkArrayIncrement;
        a->chunks = (ArenaChunk *)checked(malloc(sizeof(ArenaChunk) * a->chunk_capacity), sizeof(ArenaChunk) * a->chunk_capacity);
        memcpy(a->chunks, old, sizeof(ArenaChunk) * a->chunk_count);
        memset(a->chunks + a->chunk_count, 0,
               sizeof(ArenaChunk) * kArenaChunkArrayIncrement);
        free(old);
    }

    /* Allocate a new chunk and carve it into blocks */
    ArenaChunk *chunk = &a->chunks[a->chunk_count++];
    chunk->blocks = (ArenaBlock *)checked(malloc(kArenaChunkSize), kArenaChunkSize);
    chunk->block_size = block_size;
    a->bytes_reserved += kArenaChunkSize;

    int block_count = kArenaChunkSize / block_size;
    char *base = (char *)chunk->blocks;

    /* Build free-list from blocks [1..n-1] */
    for (int i = 0; i < block_count - 1; i++)
    {
        ArenaBlock *b = (ArenaBlock *)(base + block_size * i);
        ArenaBlock *next = (ArenaBlock *)(base + block_size * (i + 1));
        b->next = next;
    }
    ArenaBlock *last = (ArenaBlock *)(base + block_size * (block_count - 1));
    last->next = nullptr;

    /* Return first block, rest goes to free-list */
    a->free_lists[index] = chunk->blocks->next;
    ZEN_POISON(base, kArenaChunkSize);
    ZEN_UNPOISON(base, size);
    a->bytes_allocated += block_size;
    return chunk->blocks;
}

void arena_free(Arena *a, void *p, size_t size)
{
    if (!p || size == 0) return;

    /* Large allocation — fallback to free */
    if (size > (size_t)kArenaMaxBlockSize)
    {
        a->bytes_allocated -= size;
        free(p);
        return;
    }

    int index = Arena::s_size_to_bucket[size];
    int block_size = Arena::s_block_sizes[index];
    a->bytes_allocated -= block_size;

    /* Push onto free-list */
    ArenaBlock *block = (ArenaBlock *)p;
    arena_set_link((void **)&block->next, a->free_lists[index]);
    a->free_lists[index] = block;
    ZEN_POISON(block, block_size);
}

void *arena_realloc(Arena *a, void *p, size_t old_size, size_t new_size)
{
    if (new_size == 0)
    {
        arena_free(a, p, old_size);
        return nullptr;
    }
    if (!p || old_size == 0)
        return arena_alloc(a, new_size);

    /* Both fit in arena — check if same bucket */
    if (old_size <= (size_t)kArenaMaxBlockSize && new_size <= (size_t)kArenaMaxBlockSize)
    {
        int old_idx = Arena::s_size_to_bucket[old_size];
        int new_idx = Arena::s_size_to_bucket[new_size];
        if (old_idx == new_idx) /* Same bucket — no work needed! */
        {
            ZEN_POISON(p, Arena::s_block_sizes[new_idx]);
            ZEN_UNPOISON(p, new_size);
            return p;
        }

        /* Different bucket: alloc new, copy, free old */
        void *np = arena_alloc(a, new_size);
        memcpy(np, p, old_size < new_size ? old_size : new_size);
        arena_free(a, p, old_size);
        return np;
    }

    /* Transitioning between arena and malloc, or both large */
    if (old_size > (size_t)kArenaMaxBlockSize && new_size > (size_t)kArenaMaxBlockSize)
    {
        /* Both large — use realloc directly */
        a->bytes_allocated += new_size - old_size;
        return checked(realloc(p, new_size), new_size);
    }

    /* Mixed: one in arena, one in malloc */
    void *np = arena_alloc(a, new_size);
    memcpy(np, p, old_size < new_size ? old_size : new_size);
    arena_free(a, p, old_size);
    return np;
}

} /* namespace zen */
