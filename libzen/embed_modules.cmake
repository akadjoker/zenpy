# Writes the C++ file with the text of the script modules (stdlib/<name>.py). Run by the build:
#   cmake -DOUT=<file.cpp> -DDIR=<stdlib folder> -DLISTS=<file with two lines: modules on, modules off> -P embed_modules.cmake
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
foreach(name IN LISTS on)
    file(READ "${DIR}/${name}.py" bytes HEX)
    string(REGEX REPLACE "(..)" "0x\\1," bytes "${bytes}")
    string(REPLACE "0x0d,0x0a," "0x0a," bytes "${bytes}") # a Windows checkout
    string(REPLACE "0x0a," "0x0a,\n" bytes "${bytes}")    # one line of the module, one line here
    string(APPEND arrays "static const unsigned char text_${name}[] = {\n${bytes}0};\n\n")
    string(APPEND rows "        {\"${name}\", (const char *)text_${name}, sizeof text_${name} - 1},\n")
endforeach()
foreach(name IN LISTS off)
    string(APPEND rows "        {\"${name}\", nullptr, 0},\n")
endforeach()

file(WRITE "${OUT}" "/* Made by embed_modules.cmake from libzen/stdlib. Do not edit. */
#include \"module.h\"

${arrays}namespace zen
{
    extern const ScriptLib zen_script_libs[] = {
${rows}        {nullptr, nullptr, 0},
    };
}
")
