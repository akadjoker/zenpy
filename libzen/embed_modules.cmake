# Writes the C++ file with the text of the script modules (stdlib/<name>.py). Run by the build:
#   cmake -DOUT=<file.cpp> -DDIR=<stdlib folder> -DLISTS=<file with two lines: modules on, modules off> -DPACKED=ON|OFF -P embed_modules.cmake
# CMake alone, so that a cross build (wasm, Android, mingw) needs nothing that runs on the target. The text and not
# bytecode: a .zbc is up to twice as big, and only a zen built for this machine could write it.
cmake_minimum_required(VERSION 3.16)

file(STRINGS "${LISTS}" lists)
string(REGEX MATCH "on=([^;]*)" _ "${lists}")
string(REPLACE "," ";" on "${CMAKE_MATCH_1}")
string(REGEX MATCH "off=([^;]*)" _ "${lists}")
string(REPLACE "," ";" off "${CMAKE_MATCH_1}")

set(arrays "")
set(rows "")
# The number at a byte of a file read as hex: `size` bytes, the low one first.
function(number_at hex at size out)
    set(digits "")
    math(EXPR last "${at} + ${size} - 1")
    foreach(i RANGE ${at} ${last})
        math(EXPR pos "${i} * 2")
        string(SUBSTRING "${hex}" ${pos} 2 byte)
        string(PREPEND digits "${byte}")
    endforeach()
    math(EXPR value "0x${digits}")
    set(${out} ${value} PARENT_SCOPE)
endfunction()

# The raw deflate of a file and the size of what it unpacks to, through a zip archive of one file; "" when it cannot be had.
function(deflate folder file out_hex out_size)
    set(${out_hex} "" PARENT_SCOPE)
    set(archive "${OUT}.zip")
    execute_process(COMMAND ${CMAKE_COMMAND} -E tar cf "${archive}" --format=zip "--mtime=1980-01-01" "${file}"
                    WORKING_DIRECTORY "${folder}" RESULT_VARIABLE failed)
    if(failed)
        return()
    endif()
    file(READ "${archive}" zip HEX)
    file(REMOVE "${archive}")
    # The end record is the last 22 bytes and says where the directory is; the directory has the sizes.
    string(LENGTH "${zip}" length)
    math(EXPR end "${length} / 2 - 22")
    number_at("${zip}" ${end} 4 magic)
    if(NOT magic EQUAL 0x06054b50)
        return()
    endif()
    math(EXPR at "${end} + 16")
    number_at("${zip}" ${at} 4 entry)
    foreach(field IN ITEMS "10 2 method" "20 4 packed" "24 4 size" "42 4 start")
        separate_arguments(field)
        list(GET field 0 at)
        list(GET field 1 bytes)
        list(GET field 2 name)
        math(EXPR at "${entry} + ${at}")
        number_at("${zip}" ${at} ${bytes} ${name})
    endforeach()
    if(NOT method EQUAL 8)
        return()
    endif()
    math(EXPR at "${start} + 26")
    number_at("${zip}" ${at} 2 name_length)
    math(EXPR at "${start} + 28")
    number_at("${zip}" ${at} 2 extra_length)
    math(EXPR at "(${start} + 30 + ${name_length} + ${extra_length}) * 2")
    math(EXPR length "${packed} * 2")
    string(SUBSTRING "${zip}" ${at} ${length} data)
    set(${out_hex} "${data}" PARENT_SCOPE)
    set(${out_size} ${size} PARENT_SCOPE)
endfunction()

# One space for each four in front of a line, and no comment at the end of one that has no quotes, no spaces around
# operators: 5 KB less in the packed modules. Through tabs, or 32 spaces turned into 8 would be taken for a margin of 8.
function(shorter file code out)
    if(code MATCHES "\t")
        message(FATAL_ERROR "${file}: write \\t and not the character, embed_modules.cmake uses it")
    endif()
    foreach(i RANGE 31)
        math(EXPR level "32 - ${i}")
        string(REPEAT "    " ${level} margin)
        string(REPEAT "\t" ${level} short)
        string(REPLACE "\n${margin}" "\n${short}" code "${code}")
    endforeach()
    string(REPLACE "\t" " " code "${code}")
    string(REGEX REPLACE "(\n[^\n#\"']*[^\n#\"' ]) *#[^\n]*" "\\1" code "${code}")
    set(before "")
    while(NOT before STREQUAL code) # each turn takes the last ones of the lines: no quote before them, so not in a string
        set(before "${code}")
        string(REGEX REPLACE "(\n[^\n#\"']*[^\n#\"' ]) ([-+*<>=]|[-+*<>=!]=) " "\\1\\2" code "${code}")
    endwhile()
    set(${out} "${code}" PARENT_SCOPE)
endfunction()

# The lines that are only a comment go in empty: a tenth of the packed text, and the line numbers stay. The text between
# triple quotes stays as it is. Where one opens must be plain: no # and no other quote before it on its line, or the build stops.
function(without_comments file text out)
    set(done "")
    set(rest "\n${text}")
    string(REPLACE "\r" "" rest "${rest}") # a Windows checkout
    while(TRUE)
        string(FIND "${rest}" "\"\"\"" at)
        string(FIND "${rest}" "'''" other)
        set(quote "\"\"\"")
        if(at EQUAL -1 OR (other GREATER -1 AND other LESS at))
            set(at ${other})
            set(quote "'''")
        endif()
        if(at EQUAL -1)
            break()
        endif()
        string(SUBSTRING "${rest}" 0 ${at} code)
        string(FIND "${code}" "\n" line REVERSE)
        string(SUBSTRING "${code}" ${line} -1 line)
        math(EXPR at "${at} + 3")
        string(SUBSTRING "${rest}" ${at} -1 rest)
        string(FIND "${rest}" "${quote}" end)
        if(line MATCHES "[#\"']" OR end EQUAL -1)
            string(REGEX REPLACE "[^\n]" "" lines "${done}${code}")
            string(LENGTH "${lines}" lines)
            message(FATAL_ERROR "${file}:${lines}: triple quotes after a # or another quote on the line, or never closed: "
                                "embed_modules.cmake could take a part of the text for a comment")
        endif()
        math(EXPR end "${end} + 3")
        string(SUBSTRING "${rest}" 0 ${end} inside)
        string(SUBSTRING "${rest}" ${end} -1 rest)
        string(REGEX REPLACE "\n *#[^\n]*" "\n" code "${code}")
        shorter("${file}" "${code}" code)
        string(APPEND done "${code}${quote}${inside}")
    endwhile()
    string(REGEX REPLACE "\n *#[^\n]*" "\n" rest "${rest}")
    shorter("${file}" "${rest}" rest)
    string(APPEND done "${rest}")
    string(SUBSTRING "${done}" 1 -1 done)
    set(${out} "${done}" PARENT_SCOPE)
endfunction()

set(plain "${OUT}.texts")
foreach(name IN LISTS on)
    file(READ "${DIR}/${name}.py" text)
    without_comments("${DIR}/${name}.py" "${text}" text)
    string(MAKE_C_IDENTIFIER "${name}" id) # urllib.parse
    file(WRITE "${plain}/${name}.py" "${text}")
    if(PACKED AND WIN32) # WRITE ends the lines with \r\n there, and the packed text goes in as it is
        configure_file("${plain}/${name}.py" "${plain}/${name}.lf" @ONLY NEWLINE_STYLE UNIX)
        file(RENAME "${plain}/${name}.lf" "${plain}/${name}.py")
    endif()
    set(bytes "")
    if(PACKED)
        deflate("${plain}" "${name}.py" bytes size)
        if(NOT bytes)
            message("embed_modules: this CMake did not pack ${name}.py, the plain text goes in")
        endif()
    endif()
    if(bytes)
        string(REGEX REPLACE "(................................)" "\\1\n" bytes "${bytes}") # lines of 16 bytes
        string(REGEX REPLACE "([0-9a-f][0-9a-f])" "0x\\1," bytes "${bytes}")
        set(sizes "${size}, sizeof text_${id}")
    else()
        file(READ "${plain}/${name}.py" bytes HEX)
        string(REGEX REPLACE "(..)" "0x\\1," bytes "${bytes}")
        string(REPLACE "0x0d,0x0a," "0x0a," bytes "${bytes}") # a Windows checkout
        string(REPLACE "0x0a," "0x0a,\n" bytes "${bytes}")    # one line of the module, one line here
        set(sizes "sizeof text_${id}")
    endif()
    string(APPEND arrays "static const unsigned char text_${id}[] = {\n${bytes}};\n\n")
    string(APPEND rows "        {\"${name}\", (const char *)text_${id}, ${sizes}},\n")
endforeach()
foreach(name IN LISTS off)
    string(APPEND rows "        {\"${name}\", nullptr, 0},\n")
endforeach()

file(REMOVE_RECURSE "${plain}")
file(WRITE "${OUT}" "/* Made by embed_modules.cmake from libzen/stdlib. Do not edit. */
#include \"module.h\"

${arrays}namespace zen
{
    extern const ScriptLib zen_script_libs[] = {
${rows}        {nullptr, nullptr, 0},
    };
}
")
