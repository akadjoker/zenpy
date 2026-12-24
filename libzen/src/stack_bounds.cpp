/* =========================================================
** stack_bounds.cpp — how far down this thread's C stack goes
**
** A generator resumed inside a generator nests VM::execute() on the C stack (about 3 KB a level in release, 27 KB
** under ASAN; Windows threads have 1 MB) and no frame limit counts it: past kMaxFiberDepth nested resumes the VM asks
** c_stack_low() before each one. Kept apart from the VM so the system headers stay out of it.
** ========================================================= */

#if defined(_WIN32)
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
#elif defined(__EMSCRIPTEN__)
#include <emscripten/stack.h>
#elif defined(__APPLE__) || defined(__linux__) || defined(__ANDROID__)
#include <pthread.h>
#endif
#include <cstddef>
#include <cstdint>
#if defined(_MSC_VER) && !defined(__clang__)
#include <intrin.h>
#endif

namespace zen
{
    static uintptr_t thread_stack_floor()
    {
        uintptr_t lo = 0, hi = 0;
#if defined(_WIN32)
        MEMORY_BASIC_INFORMATION mbi;
        if (VirtualQuery(&mbi, &mbi, sizeof mbi))
        {
            lo = (uintptr_t)mbi.AllocationBase;
            hi = (uintptr_t)&mbi;
        }
#elif defined(__EMSCRIPTEN__)
        /* only the part of the stack that is in the module's memory: the engine keeps return addresses and locals
        ** in a stack of its own that a program cannot measure */
        lo = emscripten_stack_get_end();
        hi = emscripten_stack_get_base();
#elif defined(__APPLE__)
        hi = (uintptr_t)pthread_get_stackaddr_np(pthread_self());
        lo = hi - (uintptr_t)pthread_get_stacksize_np(pthread_self());
#elif defined(__linux__) || defined(__ANDROID__)
        pthread_attr_t attr;
        if (pthread_getattr_np(pthread_self(), &attr) == 0)
        {
            void *addr = nullptr;
            size_t size = 0;
            if (pthread_attr_getstack(&attr, &addr, &size) == 0)
            {
                lo = (uintptr_t)addr;
                hi = lo + size;
            }
            pthread_attr_destroy(&attr);
        }
#endif
        uintptr_t floor = 0;
        if (hi > lo)
        {
            const uintptr_t size = hi - lo;
            floor = lo + (size / 4 < 512 * 1024 ? size / 4 : 512 * 1024);
        }
        return floor;
    }

    static inline uintptr_t stack_position()
    {
#if defined(__EMSCRIPTEN__)
        return emscripten_stack_get_current();
#elif defined(_MSC_VER) && !defined(__clang__)
        return (uintptr_t)_AddressOfReturnAddress();
#else
        return (uintptr_t)__builtin_frame_address(0);
#endif
    }

    bool c_stack_low()
    {
        static thread_local uintptr_t floor = UINTPTR_MAX;
        if (floor == UINTPTR_MAX)
            floor = thread_stack_floor();
        return floor != 0 && stack_position() < floor;
    }
}
