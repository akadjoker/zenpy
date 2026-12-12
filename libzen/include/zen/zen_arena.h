#ifndef ZEN_ARENA_H
#define ZEN_ARENA_H

#include <stddef.h>
#include <stdint.h>

/* ASAN does not see the arena reuse its own memory: under it, every free block and the unused end of a block in use
** are poisoned, so a use after free or past the end of an object is reported. */
#if defined(__SANITIZE_ADDRESS__)
#define ZEN_ASAN 1
#elif defined(__has_feature)
#if __has_feature(address_sanitizer)
#define ZEN_ASAN 1
#endif
#endif
#ifdef ZEN_ASAN
#include <sanitizer/asan_interface.h>
#define ZEN_POISON(p, n) __asan_poison_memory_region((p), (n))
#define ZEN_UNPOISON(p, n) __asan_unpoison_memory_region((p), (n))
/* noipa: at -O1 GCC would move the load of these functions into their callers, which ASAN does check. */
#if defined(__GNUC__) && !defined(__clang__)
#define ZEN_READS_FREE_BLOCKS __attribute__((no_sanitize_address, noipa))
#else
#define ZEN_READS_FREE_BLOCKS __attribute__((no_sanitize_address, noinline))
#endif
#else
#define ZEN_POISON(p, n) ((void)0)
#define ZEN_UNPOISON(p, n) ((void)0)
#define ZEN_READS_FREE_BLOCKS
#endif

/*
** zen_arena.h — Pool allocator (inspired by Box2D's b2BlockAllocator).
**
** Manages 14 size buckets (16..640 bytes). Allocs <= 640 are O(1)
** free-list pops; frees are O(1) pushes. Larger allocs fall through
** to malloc/free.
**
** Provides Reallocate() that avoids copy when old/new fit same bucket.
*/

namespace zen
{

static const int kArenaChunkSize = 16 * 1024;       /* 16 KB per chunk */
static const int kArenaMaxBlockSize = 640;
static const int kArenaNumBuckets = 14;
static const int kArenaChunkArrayIncrement = 128;

struct ArenaBlock
{
    ArenaBlock *next;
};

struct ArenaChunk
{
    int block_size;
    ArenaBlock *blocks;
};

/* Object pages: chunks that hold only GC objects, so the collector sweeps them in address order. A free block has
** kArenaFreeColor in byte 1 (where Obj keeps its colour) and the free-list link at offset 8. */
static const uint8_t kArenaFreeColor = 0xFF;

struct ObjPage
{
    char *base;
    int block_size;
    int bucket;
};

/* An object over kArenaMaxBlockSize: malloc'd with this header in front, kept in Arena::big. */
struct BigObj
{
    BigObj *next;
    size_t size;
};

inline void **obj_block_link(void *block) { return (void **)((char *)block + 8); }
/* The only accesses to a free block: its colour and its link. */
ZEN_READS_FREE_BLOCKS inline uint8_t obj_block_color(const void *block) { return ((const uint8_t *)block)[1]; }
ZEN_READS_FREE_BLOCKS inline void *arena_link(void *const *at) { return *at; }
ZEN_READS_FREE_BLOCKS inline void arena_set_link(void **at, void *to) { *at = to; }

struct Arena
{
    ArenaChunk *chunks;
    int chunk_count;
    int chunk_capacity;

    ArenaBlock *free_lists[kArenaNumBuckets];

    ObjPage *pages;
    int page_count;
    int page_capacity;
    void *obj_free[kArenaNumBuckets];
    BigObj *big;

    size_t bytes_allocated;
    size_t bytes_reserved;

    static int s_block_sizes[kArenaNumBuckets];
    static uint8_t s_size_to_bucket[kArenaMaxBlockSize + 1];
    static bool s_lookup_initialized;
};

void arena_init(Arena *a);
void arena_destroy(Arena *a);

void *arena_alloc(Arena *a, size_t size);
/* A failed allocation the VM cannot come back from: writes MemoryError and ends the process (exit 1). */
void out_of_memory(size_t size);
/* p, or out_of_memory(size) when it is null. */
void *checked(void *p, size_t size);
void  arena_free(Arena *a, void *p, size_t size);
/* GC objects; *taken is the block size used (what the collector counts). Never collects. */
void *arena_alloc_obj(Arena *a, size_t size, size_t *taken);
/* The block size an object of this size takes (the size itself above kArenaMaxBlockSize). */
size_t arena_obj_block_size(size_t size);
void *arena_realloc(Arena *a, void *p, size_t old_size, size_t new_size);

} /* namespace zen */

#endif /* ZEN_ARENA_H */
