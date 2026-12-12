#ifndef ZEN_MODULE_H
#define ZEN_MODULE_H

#include "value.h"

namespace zen
{
    class VM; /* forward */

    typedef int (*NativeFn)(VM *vm, Value *args, int nargs);

    /* Native flags. GC_SAFE promises the function roots every allocation it
    ** must keep (vm->root(v), or storing into an already-reachable object)
    ** before the next allocation. The VM then leaves the GC running while the
    ** function executes, instead of pausing it for the whole call — see
    ** call_native in vm_dispatch.cpp. Applies to script-made calls, whose
    ** argument window lives on the marked fiber stack; C++-side invoke()
    ** paths keep the pause (their arg window is a C array the GC never sees). */
    enum NativeFlags
    {
        ZEN_NATIVE_GC_SAFE = 1,
    };

    /* The flags above the low byte hold the most positional arguments a native takes, plus one; zero means it is not
    ** checked. A call with more is a TypeError. Registered by the builtin functions (module "base") only: a fixed arity
    ** is its own maximum, a variadic one says its own with ZEN_NATIVE_MAX(n). */
    #define ZEN_NATIVE_MAX(n) (((n) + 1) << 8)

    struct NativeReg
    {
        const char *name;
        NativeFn fn;
        int arity; /* -1 = variadic */
        int flags; /* NativeFlags; brace-inits without it read as 0 */
    };

    struct NativeConst
    {
        const char *name;
        Value value;
    };

    /* Called once when a lib is opened — use to register native structs/classes.
    ** Called before functions/constants are put in globals, so types are available
    ** when init_fn returns. VM is fully alive at this point. */
    typedef void (*NativeLibInitFn)(VM *vm);

    struct NativeLib
    {
        const char *name;            /* "math", "os" */
        const NativeReg *functions;  /* num_functions entries: not null-terminated */
        int num_functions;
        const NativeConst *constants; /* num_constants entries, not null-terminated (can be nullptr) */
        int num_constants;
        NativeLibInitFn init_fn;     /* optional — register structs/classes here */
    };

    /* Builtin library openers */
    extern const NativeLib zen_lib_base;  /* always open — no import needed */
    extern const NativeLib zen_lib_math;  /* import math */
    extern const NativeLib zen_lib_random; /* import random */
    extern const NativeLib zen_lib_time;  /* import time */
    extern const NativeLib zen_lib_heapq; /* import heapq */
    extern const NativeLib zen_lib_struct; /* import struct */
    extern const NativeLib zen_lib_numpy;  /* import numpy */
    extern const NativeLib zen_lib_io;     /* import io */
    extern const NativeLib zen_lib_os;     /* import os */
    extern const NativeLib zen_lib_path;   /* import path */
    extern const NativeLib zen_lib_sys;    /* import sys: the CLI registers it, a host only if it wants it */
    /* sys.argv of the VMs that import sys from now on (argv[0] is the script). The strings are not copied. */
    void set_sys_argv(int argc, const char *const *argv);
    extern const NativeLib zen_lib_json;   /* import json */
    extern const NativeLib zen_lib_xml;    /* import xml (ct::Xml) */
    extern const NativeLib zen_lib_net;    /* import net */
    extern const NativeLib zen_lib_http;   /* import http */
    extern const NativeLib zen_lib_image;  /* import image (only with -DZEN_MODULE_IMAGE=ON) */
    /* import subprocess: not registered by the VM or the CLI's defaults; a host that wants a script to start
    ** programs calls register_lib(&zen_lib_subprocess). Only the CLI does it. */
    extern const NativeLib zen_lib_subprocess;

} /* namespace zen */

#endif /* ZEN_MODULE_H */
