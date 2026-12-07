cmake_minimum_required(VERSION 3.10)

# Fuzzer requires clang with libFuzzer support
if(ZEN_BUILD_FUZZ AND CMAKE_CXX_COMPILER_ID MATCHES "Clang")
    add_executable(fuzz_zen fuzz_compile_run.cpp)
    target_link_libraries(fuzz_zen zen_static)
    target_compile_options(fuzz_zen PRIVATE -fsanitize=fuzzer,address,undefined -g -O1)
    target_link_options(fuzz_zen PRIVATE -fsanitize=fuzzer,address,undefined)
    target_compile_definitions(fuzz_zen PRIVATE ZEN_DEBUG_STRESS_GC)
    set_target_properties(fuzz_zen PROPERTIES
        RUNTIME_OUTPUT_DIRECTORY ${ZEN_BIN_DIR})

    # Exercises public C++ embedding APIs and native re-entrancy rather than
    # source parsing. Keep it independent from fuzz_zen so either corpus can
    # minimize a crash on its own.
    add_executable(fuzz_embedding fuzz_embedding.cpp)
    target_link_libraries(fuzz_embedding zen_static)
    target_compile_options(fuzz_embedding PRIVATE -fsanitize=fuzzer,address,undefined -g -O1)
    target_link_options(fuzz_embedding PRIVATE -fsanitize=fuzzer,address,undefined)
    target_compile_definitions(fuzz_embedding PRIVATE ZEN_DEBUG_STRESS_GC)
    set_target_properties(fuzz_embedding PROPERTIES
        RUNTIME_OUTPUT_DIRECTORY ${ZEN_BIN_DIR})
    # The .zbc loader on its own: any input gives an error, never a crash.
    add_executable(fuzz_zbc fuzz_zbc.cpp)
    target_link_libraries(fuzz_zbc zen_static)
    target_compile_options(fuzz_zbc PRIVATE -fsanitize=fuzzer,address,undefined -g -O1)
    target_link_options(fuzz_zbc PRIVATE -fsanitize=fuzzer,address,undefined)
    target_compile_definitions(fuzz_zbc PRIVATE ZEN_DEBUG_STRESS_GC)
    set_target_properties(fuzz_zbc PROPERTIES
        RUNTIME_OUTPUT_DIRECTORY ${ZEN_BIN_DIR})
    message(STATUS "Fuzzer targets 'fuzz_zen', 'fuzz_embedding' and 'fuzz_zbc' enabled")
else()
    if(ZEN_BUILD_FUZZ)
        message(WARNING "Fuzzer requires Clang — skipping fuzz_zen target")
    endif()
endif()
