/* What the compiler and <new> ask of a C++ runtime, for -DZEN_NO_LIBSTDCXX=ON: zen then needs only the C library.
** The VM throws nothing and has no virtual functions, so this is all of it. */

#include <cstddef>
#include <cstdio>
#include <cstdlib>
#include <new>

static void *take(std::size_t size)
{
    void *p = malloc(size ? size : 1);
    if (!p)
    {
        fputs("zen: out of memory\n", stderr);
        abort();
    }
    return p;
}

void *operator new(std::size_t size) { return take(size); }
void *operator new[](std::size_t size) { return take(size); }
void *operator new(std::size_t size, const std::nothrow_t &) noexcept { return malloc(size ? size : 1); }
void *operator new[](std::size_t size, const std::nothrow_t &) noexcept { return malloc(size ? size : 1); }
void operator delete(void *p) noexcept { free(p); }
void operator delete[](void *p) noexcept { free(p); }
void operator delete(void *p, std::size_t) noexcept { free(p); }
void operator delete[](void *p, std::size_t) noexcept { free(p); }
void operator delete(void *p, const std::nothrow_t &) noexcept { free(p); }
void operator delete[](void *p, const std::nothrow_t &) noexcept { free(p); }

namespace std
{
    const nothrow_t nothrow{};
    void terminate() noexcept { abort(); }
}

/* The first use of a `static` inside a function. By the C++ ABI the first byte of the guard says it is ready; the second
** is ours: some thread is making it. Hidden, so a plugin that brings libstdc++ keeps the guards of its own. */
extern "C" __attribute__((visibility("hidden"))) int __cxa_guard_acquire(char *guard)
{
    char idle = 0;
    if (__atomic_compare_exchange_n(guard + 1, &idle, (char)1, false, __ATOMIC_ACQ_REL, __ATOMIC_ACQUIRE))
        return 1;
    while (!__atomic_load_n(guard, __ATOMIC_ACQUIRE))
    {
    }
    return 0;
}

extern "C" __attribute__((visibility("hidden"))) void __cxa_guard_release(char *guard)
{
    __atomic_store_n(guard, (char)1, __ATOMIC_RELEASE);
}
