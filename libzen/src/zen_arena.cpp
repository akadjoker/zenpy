#include "zen_arena.h"
#include <cstdlib>
#include <cstring>
#include <cassert>
#include <cstdio>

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
    for (int i = 0; i < kArenaNumBuckets; i++)
        a->obj_free[i] = nullptr;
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
    for (int i = 0; i < a->page_count; i++)
        free(a->pages[i].base);
    free(a->pages);
    a->pages = nullptr;
    a->page_count = 0;
    a->page_capacity = 0;
    for (int i = 0; i < kArenaNumBuckets; i++)
        a->obj_free[i] = nullptr;
    while (a->big)
    {
        BigObj *next = a->big->next;
        free(a->big);
        a->big = next;
    }
}

size_t arena_obj_block_size(size_t size)
{
    return size > (size_t)kArenaMaxBlockSize ? size : (size_t)Arena::s_block_sizes[Arena::s_size_to_bucket[size]];
}

#if defined(__GNUC__) || defined(__clang__)
__attribute__((noinline))
#endif
static void *obj_page_new(Arena *a, int index, size_t size)
{
    if (a->page_count == a->page_capacity)
    {
        const int cap = a->page_capacity ? a->page_capacity * 2 : 64;
        a->pages = (ObjPage *)checked(realloc(a->pages, sizeof(ObjPage) * cap), sizeof(ObjPage) * cap);
        a->page_capacity = cap;
    }
    const int block_size = Arena::s_block_sizes[index];
    char *base = (char *)checked(malloc(kArenaChunkSize), kArenaChunkSize);
    ObjPage *pg = &a->pages[a->page_count++];
    pg->base = base;
    pg->block_size = block_size;
    pg->bucket = index;
    a->bytes_reserved += kArenaChunkSize;

    const int n = kArenaChunkSize / block_size;
    for (int i = 0; i < n; i++)
    {
        char *b = base + block_size * i;
        b[1] = (char)kArenaFreeColor;
        arena_set_link(obj_block_link(b), i + 1 < n ? (void *)(base + block_size * (i + 1)) : a->obj_free[index]);
    }
    a->obj_free[index] = arena_link(obj_block_link(base));
    ZEN_POISON(base, kArenaChunkSize);
    ZEN_UNPOISON(base, size);
    (void)size;
    return base;
}

void *arena_alloc_obj(Arena *a, size_t size, size_t *taken)
{
    if (size > (size_t)kArenaMaxBlockSize)
    {
        BigObj *h = (BigObj *)checked(malloc(sizeof(BigObj) + size), sizeof(BigObj) + size);
        h->next = a->big;
        h->size = size;
        a->big = h;
        a->bytes_allocated += size;
        *taken = size;
        return h + 1;
    }
    const int index = Arena::s_size_to_bucket[size];
    const int block_size = Arena::s_block_sizes[index];
    a->bytes_allocated += block_size;
    *taken = (size_t)block_size;
    void *b = a->obj_free[index];
    if (b)
    {
        a->obj_free[index] = arena_link(obj_block_link(b));
        ZEN_UNPOISON(b, size);
        return b;
    }
    return obj_page_new(a, index, size);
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
