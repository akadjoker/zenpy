# Every module a script can import, in one list. A build chooses with
#   -DZEN_MODULES_PROFILE=small|standard|full     which of them are on
#   -DZEN_MODULE_<NAME>=ON|OFF                    one of them, whatever the profile says
#
# native: src/builtin_<name>.cpp, which exports zen_lib_<name>. Nothing in the VM refers to it: a host registers what
#         it wants, and a module that is off gives ZEN_NO_MODULE_<NAME> to the code that would.
# script: stdlib/<name>.py, kept in the library as text (zen_script_libs) and compiled by the first import.
#
# `base` is not here: it is opened as globals, not imported.

set(ZEN_MODULE_NAMES "")
set(ZEN_NATIVE_MODULES "")
set(ZEN_SCRIPT_MODULES "")

# zen_module(<name> native|script <smallest profile that has it> [the modules it imports...])
macro(zen_module name kind profile)
    list(APPEND ZEN_MODULE_NAMES ${name})
    if("${kind}" STREQUAL "native")
        list(APPEND ZEN_NATIVE_MODULES ${name})
    else()
        list(APPEND ZEN_SCRIPT_MODULES ${name})
    endif()
    set(ZEN_MODULE_PROFILE_${name} ${profile})
    set(ZEN_MODULE_NEEDS_${name} ${ARGN})
endmacro()

zen_module(math        native standard)
zen_module(random      native standard)
zen_module(time        native standard)
zen_module(heapq       native standard)
zen_module(struct      native standard)
zen_module(numpy       native standard)
zen_module(io          native standard)
zen_module(path        native standard)
zen_module(os          native standard path)
zen_module(sys         native standard)
zen_module(json        native standard)
zen_module(xml         native standard)
zen_module(net         native standard)
zen_module(http        native standard)
zen_module(subprocess  native standard)
zen_module(image       native full)
zen_module(copy        native standard)
zen_module(deque       native standard) # import _collections: the deque of collections
zen_module(base64      native standard)
zen_module(hashlib     native standard)
zen_module(zlib        native standard) # only the checksums

zen_module(bisect      script standard)
zen_module(collections script standard deque)
zen_module(csv         script standard)
zen_module(datetime    script standard math time)
zen_module(fnmatch     script standard)
zen_module(functools   script standard)
zen_module(glob        script standard os fnmatch)
zen_module(itertools   script standard)
zen_module(logging     script standard time)
zen_module(operator    script standard)
zen_module(statistics  script standard math)
zen_module(string      script standard)
zen_module(textwrap    script standard)

# --- What this build has ---
# small: only the language and its builtin functions. standard: all that needs nothing from outside. full: image too.
set(ZEN_MODULES_PROFILE standard CACHE STRING "Modules of the build: small, standard or full")
set_property(CACHE ZEN_MODULES_PROFILE PROPERTY STRINGS small standard full)
set(ZEN_PROFILE_ORDER small standard full)
list(FIND ZEN_PROFILE_ORDER "${ZEN_MODULES_PROFILE}" profile_rank)
if(profile_rank EQUAL -1)
    message(FATAL_ERROR "ZEN_MODULES_PROFILE is '${ZEN_MODULES_PROFILE}': it must be small, standard or full")
endif()
# An option keeps its first value: when an existing build folder changes profile, all of them start again.
set(profile_changed OFF)
if(DEFINED ZEN_MODULES_PROFILE_USED AND NOT ZEN_MODULES_PROFILE_USED STREQUAL ZEN_MODULES_PROFILE)
    set(profile_changed ON)
    message(STATUS "zen modules: profile ${ZEN_MODULES_PROFILE}, every ZEN_MODULE_<NAME> starts again from it")
endif()
set(ZEN_MODULES_PROFILE_USED ${ZEN_MODULES_PROFILE} CACHE INTERNAL "The profile the ZEN_MODULE_<NAME> come from")

foreach(name IN LISTS ZEN_MODULE_NAMES)
    string(TOUPPER ${name} NAME)
    list(FIND ZEN_PROFILE_ORDER ${ZEN_MODULE_PROFILE_${name}} rank)
    if(rank GREATER profile_rank)
        set(on OFF)
    else()
        set(on ON)
    endif()
    if(profile_changed)
        set(ZEN_MODULE_${NAME} ${on} CACHE BOOL "Build the ${name} module" FORCE)
    else()
        option(ZEN_MODULE_${NAME} "Build the ${name} module" ${on})
    endif()
endforeach()

set(ZEN_MODULES_OFF "")
set(ZEN_SCRIPT_MODULES_ON "")
foreach(name IN LISTS ZEN_MODULE_NAMES)
    string(TOUPPER ${name} NAME)
    if(NOT ZEN_MODULE_${NAME})
        list(APPEND ZEN_MODULES_OFF ${name})
        continue()
    endif()
    list(FIND ZEN_SCRIPT_MODULES ${name} is_script)
    if(NOT is_script EQUAL -1)
        list(APPEND ZEN_SCRIPT_MODULES_ON ${name})
    endif()
    foreach(needed IN LISTS ZEN_MODULE_NEEDS_${name})
        string(TOUPPER ${needed} NEEDED)
        if(NOT ZEN_MODULE_${NEEDED})
            message(FATAL_ERROR "zen modules: ${name} imports ${needed}, which is off: "
                                "-DZEN_MODULE_${NEEDED}=ON or -DZEN_MODULE_${NAME}=OFF")
        endif()
    endforeach()
endforeach()
