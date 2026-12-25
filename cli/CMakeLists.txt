cmake_minimum_required(VERSION 3.16)
project(zen_cli LANGUAGES CXX)

add_executable(zen main.cpp)
set_target_properties(zen PROPERTIES RUNTIME_OUTPUT_DIRECTORY ${ZEN_BIN_DIR})

# Multi-config generators (Visual Studio) append the config name to the output
# directory — pin each config so the binary always lands in ZEN_BIN_DIR.
foreach(cfg DEBUG RELEASE RELWITHDEBINFO MINSIZEREL)
    set_target_properties(zen PROPERTIES RUNTIME_OUTPUT_DIRECTORY_${cfg} ${ZEN_BIN_DIR})
endforeach()
if(NOT MSVC)
    target_compile_options(zen PRIVATE $<$<CONFIG:Release>:-Os>) # the command line runs once
endif()
target_compile_definitions(zen PRIVATE $<$<CONFIG:Release>:NDEBUG>)
target_link_libraries(zen zen_static)
if(ZEN_EXPORT_LIST AND UNIX AND NOT APPLE AND NOT EMSCRIPTEN)
    target_link_options(zen PRIVATE -Wl,--dynamic-list=${CMAKE_CURRENT_SOURCE_DIR}/exports.txt -Wl,--gc-sections)
    set_property(TARGET zen APPEND PROPERTY LINK_DEPENDS ${CMAKE_CURRENT_SOURCE_DIR}/exports.txt)
elseif(NOT WIN32 AND NOT EMSCRIPTEN AND NOT ANDROID)
    target_link_options(zen PRIVATE -rdynamic)
endif()

target_compile_options(zen PRIVATE ${ZEN_UNWIND_FLAGS})

option(ZEN_NO_LIBSTDCXX "zen without the C++ runtime library: cxx_runtime.cpp has what it uses (needs ZEN_NO_UNWIND)" OFF)
if(ZEN_NO_LIBSTDCXX)
    if(NOT ZEN_UNWIND_FLAGS OR WIN32 OR EMSCRIPTEN OR ZEN_MODULE_IMAGE OR CMAKE_BUILD_TYPE STREQUAL "Debug")
        message(FATAL_ERROR "ZEN_NO_LIBSTDCXX is for a Release build of Linux, macOS or Android with ZEN_NO_UNWIND=ON and no image module")
    endif()
    include(CheckCXXSourceCompiles)
    set(CMAKE_REQUIRED_LINK_OPTIONS -nostdlib++)
    check_cxx_source_compiles("int main() { return 0; }" ZEN_HAS_NOSTDLIBXX)
    unset(CMAKE_REQUIRED_LINK_OPTIONS)
    if(NOT ZEN_HAS_NOSTDLIBXX)
        message(FATAL_ERROR "ZEN_NO_LIBSTDCXX: this compiler does not take -nostdlib++ (gcc 13, any clang)")
    endif()
    target_sources(zen PRIVATE cxx_runtime.cpp)
    target_link_options(zen PRIVATE -nostdlib++ -static-libgcc)
    target_link_libraries(zen m) # the C++ driver added it with libstdc++
endif()

option(ZEN_STRIP "Release: zen without its symbol table" OFF)
if(ZEN_STRIP AND NOT MSVC AND NOT APPLE AND NOT EMSCRIPTEN)
    target_link_options(zen PRIVATE $<$<CONFIG:Release>:-s>)
endif()

if(WIN32)
    # Windows defaults to a 1 MiB thread stack; Linux/macOS default to 8 MiB.
    # VM::execute() recurses into itself on each nested fiber resume (see
    # vm.cpp), so deep fiber/async chains overflow the smaller Windows stack
    # — same root cause as the wasm STACK_SIZE fix below, just a different
    # platform default. Match the 8 MiB Linux/macOS gets for free.
    if(MSVC)
        target_link_options(zen PRIVATE /STACK:8388608)
    else()
        target_link_options(zen PRIVATE -Wl,--stack,8388608)
    endif()
    # Windows 10 1903 and later: argv, getenv and the narrow file functions
    # are UTF-8 for a program whose manifest asks for it.
    if(MSVC)
        target_sources(zen PRIVATE zen.manifest)
    else()
        enable_language(RC)
        target_sources(zen PRIVATE zen.rc)
        set_source_files_properties(zen.rc PROPERTIES OBJECT_DEPENDS ${CMAKE_CURRENT_SOURCE_DIR}/zen.manifest)
    endif()
endif()

if(EMSCRIPTEN)
    # A CLI on the web means node: NODERAWFS gives it the real filesystem so
    # `node zen.js script.py` behaves like the native binary. The default 64KB
    # wasm stack overflows in the recursive-descent compiler, which surfaces as
    # an unrelated "divide by zero" trap — hence the explicit STACK_SIZE.
    set_target_properties(zen PROPERTIES SUFFIX ".js")
    target_link_options(zen PRIVATE
        -sNODERAWFS=1
        -sALLOW_MEMORY_GROWTH=1
        -sEXIT_RUNTIME=1
        -sSTACK_SIZE=8388608)
endif()
