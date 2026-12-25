cmake_minimum_required(VERSION 3.16)
project(libzen LANGUAGES CXX)
 

# --- Vendor libraries (conditional) ---
set(CMAKE_POSITION_INDEPENDENT_CODE ON)
set(ZEN_VENDOR_LIBS "")
set(ZEN_VENDOR_INCLUDES "")
set(ZEN_DEFINITIONS "")
 
 
# Route print() and runtime errors through a host-supplied writer instead of
# stdout — see include/zen/zen_host_output.h. Off by default: no indirection,
# no behaviour change for the CLI.
# ON for the Release zen of this repository, OFF inside a host: what only a program that has all its code here can decide.
set(ZEN_OWN_RELEASE OFF)
if(CMAKE_BUILD_TYPE STREQUAL "Release" AND EXISTS "${CMAKE_SOURCE_DIR}/libzen/modules.cmake")
    set(ZEN_OWN_RELEASE ON)
endif()

option(ZEN_HOST_OUTPUT "Route script output through a host writer hook" OFF)
if(ZEN_HOST_OUTPUT)
    list(APPEND ZEN_DEFINITIONS ZEN_HOST_OUTPUT)
endif()

# The ct containers. A host that has its own copy passes its include directory, and libzen is built
# against it: two different ct copies in one program share the same inline symbols (ct::HeapAlloc,
# ct::String), the linker keeps one of each, and a block allocated by one copy is freed by the other.
set(ZEN_CT_INCLUDE_DIR "" CACHE PATH "Include directory of the host's ct; empty uses third_party/ct")
if(ZEN_CT_INCLUDE_DIR)
    set(ZEN_CT_INCLUDES ${ZEN_CT_INCLUDE_DIR})
else()
    set(ZEN_CT_INCLUDES ${CMAKE_CURRENT_SOURCE_DIR}/third_party)
endif()

# File positions of 64 bits on 32-bit systems too (platform_file.cpp).
if(NOT WIN32 AND CMAKE_SIZEOF_VOID_P EQUAL 4)
    add_compile_definitions(_FILE_OFFSET_BITS=64)
endif()

# Core library sources
file(GLOB CORE_SRCS CONFIGURE_DEPENDS src/*.cpp)

# --- Optional modules ---
# modules.cmake has the list, the profiles and the ZEN_MODULE_<NAME> options.
# Turning one off is how a host trims what it does not ship, without
# maintaining its own copy of this source list:
#
#   cmake -DZEN_MODULE_NUMPY=OFF ...
include(modules.cmake)
foreach(mod IN LISTS ZEN_NATIVE_MODULES)
    string(TOUPPER ${mod} MOD)
    if(NOT ZEN_MODULE_${MOD})
        list(REMOVE_ITEM CORE_SRCS ${CMAKE_CURRENT_SOURCE_DIR}/src/builtin_${mod}.cpp)
        list(APPEND ZEN_DEFINITIONS ZEN_NO_MODULE_${MOD})
    endif()
endforeach()

# --- Modules written in zenpy, as text inside the library ---
string(REPLACE ";" "," modules_on "${ZEN_SCRIPT_MODULES_ON}")
string(REPLACE ";" "," modules_off "${ZEN_MODULES_OFF}")
set(ZEN_MODULE_LISTS ${CMAKE_CURRENT_BINARY_DIR}/script_modules.txt)
file(GENERATE OUTPUT ${ZEN_MODULE_LISTS} CONTENT "on=${modules_on}\noff=${modules_off}\n") # written only when it changes
set(ZEN_MODULE_TEXTS ${ZEN_SCRIPT_MODULES_ON})
list(TRANSFORM ZEN_MODULE_TEXTS PREPEND ${CMAKE_CURRENT_SOURCE_DIR}/stdlib/)
list(TRANSFORM ZEN_MODULE_TEXTS APPEND .py)
option(ZEN_PACK_MODULES "Keep them packed: 41 KB and not 166; an import unpacks its module" ON)
set(ZEN_SCRIPT_MODULES_CPP ${CMAKE_CURRENT_BINARY_DIR}/script_modules.cpp)
add_custom_command(OUTPUT ${ZEN_SCRIPT_MODULES_CPP}
    COMMAND ${CMAKE_COMMAND} -DOUT=${ZEN_SCRIPT_MODULES_CPP} -DDIR=${CMAKE_CURRENT_SOURCE_DIR}/stdlib
            -DLISTS=${ZEN_MODULE_LISTS} -DPACKED=${ZEN_PACK_MODULES} -P ${CMAKE_CURRENT_SOURCE_DIR}/embed_modules.cmake
    DEPENDS ${ZEN_MODULE_TEXTS} ${ZEN_MODULE_LISTS} embed_modules.cmake
    COMMENT "Script modules into script_modules.cpp"
    VERBATIM)
add_custom_target(zen_script_modules DEPENDS ${ZEN_SCRIPT_MODULES_CPP}) # one writer for zen_static and zen_debug
list(APPEND CORE_SRCS ${ZEN_SCRIPT_MODULES_CPP})

# --- image: only in the full profile, it needs zen_plataform ---
# builtin_image.cpp draws, loads, edits and saves PNG/BMP images over the
# Framebuffer of zen_plataform (platform.h), with no window: libzen links its
# platform_image library. A host that has added zen_plataform already has the
# target (the static `platform` links the same one); otherwise it is configured
# from ZEN_PLATFORM_DIR with PLATFORM_IMAGE_ONLY (no X11, Wayland or GL).
set(ZEN_PLATFORM_DIR "${CMAKE_CURRENT_SOURCE_DIR}/../../zen_plataform" CACHE PATH "zen_plataform source directory, for the image module")
if(ZEN_MODULE_IMAGE)
    if(NOT TARGET platform_image)
        if(NOT EXISTS ${ZEN_PLATFORM_DIR}/CMakeLists.txt)
            message(FATAL_ERROR "ZEN_MODULE_IMAGE: no zen_plataform at ZEN_PLATFORM_DIR (${ZEN_PLATFORM_DIR})")
        endif()
        set(PLATFORM_IMAGE_ONLY ON CACHE BOOL "" FORCE)
        add_subdirectory(${ZEN_PLATFORM_DIR} ${CMAKE_CURRENT_BINARY_DIR}/zen_plataform EXCLUDE_FROM_ALL)
    endif()
    list(APPEND ZEN_VENDOR_LIBS platform_image)
    list(APPEND ZEN_DEFINITIONS ZEN_MODULE_IMAGE)
endif()

# The subprocess module is two backends behind process.h: without it neither is built.
if(NOT ZEN_MODULE_SUBPROCESS)
    list(REMOVE_ITEM CORE_SRCS ${CMAKE_CURRENT_SOURCE_DIR}/src/process_posix.cpp
                               ${CMAKE_CURRENT_SOURCE_DIR}/src/process_win32.cpp)
endif()

# --- libzen (static library) ---
add_library(zen_static STATIC ${CORE_SRCS})
add_dependencies(zen_static zen_script_modules)
target_include_directories(zen_static PUBLIC include include/zen PRIVATE src ${ZEN_CT_INCLUDES} ${ZEN_VENDOR_INCLUDES})
target_link_libraries(zen_static PUBLIC ${ZEN_VENDOR_LIBS} ${CMAKE_DL_LIBS})
if(WIN32)
    target_link_libraries(zen_static PUBLIC ws2_32)
endif()
if(ANDROID)
    # zenconf.h routes output through __android_log_write
    target_link_libraries(zen_static PUBLIC log)
endif()
target_compile_definitions(zen_static PUBLIC ${ZEN_DEFINITIONS})
if(NOT MSVC)
    target_compile_options(zen_static PRIVATE $<$<CONFIG:Release>:-O3>)
    # Computed goto: without these GCC merges the dispatch jumps and an unrelated
    # change can move a benchmark by 20%.
    if(CMAKE_CXX_COMPILER_ID STREQUAL "GNU")
        set_source_files_properties(src/vm_dispatch.cpp PROPERTIES COMPILE_OPTIONS "-fno-gcse;-fno-crossjumping")
    elseif(CMAKE_CXX_COMPILER_ID MATCHES "Clang")
        # Each handler jumps to every other one, so ip, R and the rest are one long interval with a copy per handler.
        # LLVM gives up joining such an interval after 256 copies: past that, one more opcode puts a register move in
        # front of handlers that have nothing to do with it.
        set_source_files_properties(src/vm_dispatch.cpp PROPERTIES COMPILE_OPTIONS "-mllvm;-large-interval-freq-threshold=1000000")
    endif()
endif()
target_compile_definitions(zen_static PRIVATE $<$<CONFIG:Release>:NDEBUG>)
set_target_properties(zen_static PROPERTIES OUTPUT_NAME zen POSITION_INDEPENDENT_CODE ON)

# Nothing in the VM throws and it has no virtual functions. A host whose native throws through a script call needs the
# tables and keeps this OFF. Windows walks its stacks with them, so there they stay.
option(ZEN_NO_UNWIND "Build the VM and zen without exceptions, RTTI and unwind tables" ${ZEN_OWN_RELEASE})
set(ZEN_UNWIND_FLAGS "" CACHE INTERNAL "What ZEN_NO_UNWIND adds, for the cli too")
if(ZEN_NO_UNWIND AND NOT MSVC)
    set(flags -fno-exceptions -fno-rtti)
    if(NOT WIN32)
        list(APPEND flags -fno-unwind-tables -fno-asynchronous-unwind-tables)
    endif()
    set(ZEN_UNWIND_FLAGS ${flags} CACHE INTERNAL "What ZEN_NO_UNWIND adds, for the cli too")
    target_compile_options(zen_static PRIVATE ${ZEN_UNWIND_FLAGS})
endif()

option(ZEN_EXPORT_LIST "zen exports only cli/exports.txt to plugins, and drops the code nothing uses (Linux, BSD, Android)" ${ZEN_OWN_RELEASE})
if(ZEN_EXPORT_LIST AND UNIX AND NOT APPLE AND NOT EMSCRIPTEN)
    target_compile_options(zen_static PRIVATE -ffunction-sections -fdata-sections)
endif()

# --- Size of the code that runs once ---
# The compiler and the bytecode files (-Os takes a third of them) and what waits for the system (-Oz, a tenth more; the compiler
# would be a sixth slower with it): no loop of a script is there. ZEN_SMALL_BEGIN (common.h) does it for parts of the other files.
option(ZEN_COLD_SMALL "Release: the files that no script loops in are built for size" ON)
if(ZEN_COLD_SMALL AND NOT MSVC AND CMAKE_BUILD_TYPE STREQUAL "Release")
    set(cold ${CORE_SRCS})
    list(FILTER cold INCLUDE REGEX "/(compiler|compiler_expressions|compiler_statements|dataclass_source|emitter|lexer|bytecode|inflate)\\.cpp$")
    set_property(SOURCE ${cold} APPEND PROPERTY COMPILE_OPTIONS -Os)
    set(cold ${CORE_SRCS})
    list(FILTER cold INCLUDE REGEX "/(debug|zen_script_info|platform_file|native_args|process_posix|process_win32|builtin_(errno|http|net|os|path|subprocess|sys|time|xml|zlib))\\.cpp$")
    if(CMAKE_CXX_COMPILER_ID MATCHES "Clang")
        set_property(SOURCE ${cold} APPEND PROPERTY COMPILE_OPTIONS -Oz)
    else()
        set_property(SOURCE ${cold} APPEND PROPERTY COMPILE_OPTIONS -Os)
    endif()
endif()

# tests/fuzz forces a GC cycle on every allocation via ZEN_DEBUG_STRESS_GC —
# but that macro is checked inside memory.cpp, which is compiled here, not in
# fuzz_zen's own translation unit. Propagate it so stress mode actually takes
# effect while fuzzing.
if(ZEN_BUILD_FUZZ)
    target_compile_definitions(zen_static PRIVATE ZEN_DEBUG_STRESS_GC)
endif()

# --- libzen with the debug hook ---
# VM::set_debug_hook only works where the dispatch carries the hook, and only
# zen_debug does: zen_static dispatches exactly as with no debugger, so the
# programs that ship never pay for one. A host builds this second library for
# its debugger alone (-DZEN_BUILD_DEBUG_LIBRARY=ON).
option(ZEN_BUILD_DEBUG_LIBRARY "Also build zen_debug, libzen with the debug hook" OFF)
if(ZEN_BUILD_DEBUG_LIBRARY)
    add_library(zen_debug STATIC ${CORE_SRCS})
    add_dependencies(zen_debug zen_script_modules)
    target_include_directories(zen_debug PUBLIC include include/zen PRIVATE src ${ZEN_CT_INCLUDES} ${ZEN_VENDOR_INCLUDES})
    target_link_libraries(zen_debug PUBLIC ${ZEN_VENDOR_LIBS} ${CMAKE_DL_LIBS})
    if(WIN32)
        target_link_libraries(zen_debug PUBLIC ws2_32)
    endif()
    if(ANDROID)
        target_link_libraries(zen_debug PUBLIC log)
    endif()
    target_compile_definitions(zen_debug PUBLIC ${ZEN_DEFINITIONS} ZEN_DEBUG_HOOK=1)
    if(NOT MSVC)
        target_compile_options(zen_debug PRIVATE $<$<CONFIG:Release>:-O3>)
    endif()
    target_compile_definitions(zen_debug PRIVATE $<$<CONFIG:Release>:NDEBUG>)
    set_target_properties(zen_debug PROPERTIES POSITION_INDEPENDENT_CODE ON)
endif()

# --- Memory options, for both libraries ---
option(ZEN_GC_SKIP_MAIN_FIBER "The collector paces itself by the heap without the main fiber (625 KB, above the first threshold)" OFF)
option(ZEN_SMALL_FIBERS "A coroutine or an imported module takes as many call frames as its stack can hold, not 2000 (112 KB)" OFF)
foreach(lib zen_static zen_debug)
    if(TARGET ${lib} AND ZEN_SMALL_FIBERS)
        target_compile_definitions(${lib} PRIVATE ZEN_SMALL_FIBERS)
    endif()
    if(TARGET ${lib} AND ZEN_GC_SKIP_MAIN_FIBER)
        target_compile_definitions(${lib} PRIVATE ZEN_GC_SKIP_MAIN_FIBER)
    endif()
endforeach()

# --- libzen (shared library) ---
# add_library(zen_shared SHARED ${CORE_SRCS})
# target_include_directories(zen_shared PUBLIC include include/zen PRIVATE src ${ZEN_VENDOR_INCLUDES})
# target_link_libraries(zen_shared PUBLIC ${ZEN_VENDOR_LIBS} ${CMAKE_DL_LIBS})
# target_compile_definitions(zen_shared PUBLIC ${ZEN_DEFINITIONS})
# target_compile_options(zen_shared PRIVATE $<$<CONFIG:Release>:-O3>)
# target_compile_definitions(zen_shared PRIVATE $<$<CONFIG:Release>:NDEBUG>)
# set_target_properties(zen_shared PROPERTIES OUTPUT_NAME zen)
