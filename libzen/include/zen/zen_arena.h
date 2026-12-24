#ifndef ZEN_ARENA_H
#define ZEN_ARENA_H

#include <stddef.h>
#include <stdint.h>
#include "common.h"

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

/* Object pages: aligned pages that hold only GC objects of one size class, with bitmaps in a header at the start
** (Zenc's runtime/include/zc/alloc.hpp: Page, Bin, allocFixed). A block is known by the bit of its first 32 bytes, so
** no division finds it; every size class an object can have is a multiple of 32. The sweep compares words and reads
** only the dead blocks whose `owns` bit is set. */
static const int kObjPageSize = kArenaChunkSize;
static const int kObjGranuleShift = 5;
static const int kObjPageWords = kObjPageSize >> (kObjGranuleShift + 6);
static const int kObjWordSpanShift = kObjGranuleShift + 6; /* bytes of a page one word covers */
static const int kObjPageHeader = 256;
static const int kObjRegionPages = 16;

struct ObjRegion;

struct ObjPage
{
    ObjPage *next; /* in ObjBin::partial */
    ObjRegion *region;
    int block_size;
    int bucket;
    uint64_t alloc[kObjPageWords]; /* in use, or in the word its ObjBin is giving out */
    uint64_t mark[kObjPageWords];  /* reached by the collection that runs; zero outside one */
    uint64_t owns[kObjPageWords];  /* may own memory, a destructor or an intern table entry: the sweep must visit it */
};
static_assert(sizeof(ObjPage) <= (size_t)kObjPageHeader, "the header must fit before the first block");

/* Pages come from the system in regions, and go back when a whole region is free (arena_obj_trim). */
struct ObjRegion
{
    char *mem;
    uint32_t free_pages; /* one bit per page */
    int pages;
};

/* Where the next object of a size class comes from: the free blocks of one word of one page. */
struct ObjBin
{
    uint64_t free;
    char *at; /* the address of bit 0 of `free` */
    ObjPage *page;
    int word;
    ObjPage *partial; /* the pages after this one that have free blocks */
};

inline ObjPage *obj_page_of(const void *p) { return (ObjPage *)((uintptr_t)p & ~(uintptr_t)(kObjPageSize - 1)); }
inline void obj_page_set(uint64_t *bits, const void *p)
{
    const unsigned g = (unsigned)((uintptr_t)p & (uintptr_t)(kObjPageSize - 1)) >> kObjGranuleShift;
    bits[g >> 6] |= 1ull << (g & 63);
}

/* An object over kArenaMaxBlockSize: malloc'd with this header in front, kept in Arena::big. */
struct BigObj
{
    BigObj *next;
    size_t size;
};

/* The only write to a free block of a data chunk. */
ZEN_READS_FREE_BLOCKS inline void arena_set_link(void **at, void *to) { *at = to; }

struct Arena
{
    ArenaChunk *chunks;
    int chunk_count;
    int chunk_capacity;

    ArenaBlock *free_lists[kArenaNumBuckets];

    ObjPage **pages;
    int page_count;
    int page_capacity;
    ObjBin bins[kArenaNumBuckets];
    ObjRegion **regions;
    int region_count;
    int region_capacity;
    int region_hint; /* no region before this one has a free page */
    size_t region_bytes;
    BigObj *big;

    size_t bytes_allocated;
    size_t bytes_reserved;

    static int s_block_sizes[kArenaNumBuckets];
    static uint8_t s_size_to_bucket[kArenaMaxBlockSize + 1];
    static bool s_lookup_initialized;
    static uint64_t s_block_starts[kArenaNumBuckets][kObjPageWords]; /* the bits that are the start of a block */
};

void arena_init(Arena *a);
void arena_destroy(Arena *a);

void *arena_alloc(Arena *a, size_t size);
/* A failed allocation the VM cannot come back from: writes MemoryError and ends the process (exit 1). */
void out_of_memory(size_t size);
/* p, or out_of_memory(size) when it is null. */
void *checked(void *p, size_t size);
void  arena_free(Arena *a, void *p, size_t size);
void *arena_alloc_big_obj(Arena *a, size_t size);
/* Moves the bin to the next word of its size class with a free block. */
void arena_obj_refill(Arena *a, int index);
/* GC objects; *taken is the block size used (what the collector counts). Never collects. */
inline void *arena_alloc_obj(Arena *a, size_t size, size_t *taken)
{
    if (__builtin_expect(size > (size_t)kArenaMaxBlockSize, 0))
    {
        *taken = size;
        return arena_alloc_big_obj(a, size);
    }
    int index = Arena::s_size_to_bucket[size];
    index += index == 0; /* 16 bytes is not a multiple of the granule */
    const int block_size = Arena::s_block_sizes[index];
    a->bytes_allocated += block_size;
    *taken = (size_t)block_size;
    ObjBin &b = a->bins[index];
    if (__builtin_expect(b.free == 0, 0))
        arena_obj_refill(a, index);
    char *p = b.at + ((size_t)ctz64(b.free) << kObjGranuleShift);
    b.free &= b.free - 1;
    ZEN_UNPOISON(p, size);
    return p;
}
/* Before a collection: gives back the blocks the bins hold and empties them, so that what is allocated until the sweep
** ends goes to new pages, which are not swept. */
void arena_obj_close_bins(Arena *a);
/* Takes a page with no object in it out of use. The caller takes it out of a->pages. */
void arena_obj_page_release(Arena *a, ObjPage *pg);
/* Gives regions with no page in use back to the system while more than `keep` bytes of pages stay. */
void arena_obj_trim(Arena *a, size_t keep);
/* Frees every page, whatever is in it. */
void arena_obj_free_pages(Arena *a);
/* The blocks of word w of pg that hold an object. */
inline uint64_t arena_obj_word(const Arena *a, const ObjPage *pg, int w)
{
    const ObjBin &b = a->bins[pg->bucket];
    return b.page == pg && b.word == w ? pg->alloc[w] & ~b.free : pg->alloc[w];
}
/* The block size an object of this size takes (the size itself above kArenaMaxBlockSize). */
size_t arena_obj_block_size(size_t size);
void *arena_realloc(Arena *a, void *p, size_t old_size, size_t new_size);

} /* namespace zen */

#endif /* ZEN_ARENA_H */
