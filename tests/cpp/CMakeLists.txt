cmake_minimum_required(VERSION 3.16)
project(zen_tests LANGUAGES CXX)

# A test program, linked with `lib`, that lands in ZEN_BIN_DIR.
function(zen_test_program name source lib)
    add_executable(${name} ${source})
    set_target_properties(${name} PROPERTIES RUNTIME_OUTPUT_DIRECTORY ${ZEN_BIN_DIR})
    # Multi-config generators (Visual Studio) append the config name to the output
    # directory — pin each config so the binary always lands in ZEN_BIN_DIR.
    foreach(cfg DEBUG RELEASE RELWITHDEBINFO MINSIZEREL)
        set_target_properties(${name} PROPERTIES RUNTIME_OUTPUT_DIRECTORY_${cfg} ${ZEN_BIN_DIR})
    endforeach()
    target_link_libraries(${name} ${lib})
    if(EMSCRIPTEN)
        set_target_properties(${name} PROPERTIES SUFFIX ".js")
        target_link_options(${name} PRIVATE
            -sNODERAWFS=1
            -sALLOW_MEMORY_GROWTH=1
            -sEXIT_RUNTIME=1
            -sSTACK_SIZE=8388608)
    endif()
endfunction()

zen_test_program(test_embedding test_embedding.cpp zen_static)
# Several VMs in one process, one after the other
zen_test_program(test_multi_vm test_multi_vm.cpp zen_static)
# Load-time script introspection
zen_test_program(test_script_info test_script_info.cpp zen_static)
# GC-safe natives
zen_test_program(test_gc_native test_gc_native.cpp zen_static)
# C++ binding layer (zen_bind.hpp)
zen_test_program(test_bind test_bind.cpp zen_static)
# Godot-style node engine mock bound with zen_bind.hpp
zen_test_program(test_node_engine test_node_engine.cpp zen_static)
# Windowless game engine for the game apps (tests/manual/gamehost)
zen_test_program(gamehost ../manual/gamehost/gamehost.cpp zen_static)

# Debug hook (zen_debug only)
if(TARGET zen_debug)
    zen_test_program(test_debug_hook test_debug_hook.cpp zen_debug)
endif()

# Host output hook (only meaningful with the option on)
if(ZEN_HOST_OUTPUT)
    zen_test_program(test_host_output test_host_output.cpp zen_static)
endif()
