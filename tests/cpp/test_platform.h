/* What the tests need from the system and each system spells its own way: a new folder, and a second name for a
** file descriptor. */
#ifndef ZEN_TEST_PLATFORM_H
#define ZEN_TEST_PLATFORM_H

#include <cstdio>
#include <cstdlib>
#include <ctime>
#include <string>

#if defined(_WIN32)
#include <direct.h>
#include <io.h>
#define test_dup _dup
#define test_dup2 _dup2
#define test_close _close
#define test_fileno _fileno
#else
#include <unistd.h>
#define test_dup dup
#define test_dup2 dup2
#define test_close close
#define test_fileno fileno
#endif

/* Makes a folder no one else has, in the system's place for temporary files; "" on failure. */
inline std::string test_make_dir(const char *prefix)
{
#if defined(_WIN32)
    const char *base = getenv("TEMP");
    for (int i = 0; i < 1000; i++)
    {
        const std::string dir = std::string(base ? base : ".") + "/" + prefix + "_" + std::to_string((long long)time(nullptr)) + "_" +
                                std::to_string(i);
        if (_mkdir(dir.c_str()) == 0)
            return dir;
    }
    return "";
#else
    std::string dir = std::string("/tmp/") + prefix + "_XXXXXX";
    return mkdtemp(&dir[0]) ? dir : "";
#endif
}

inline void test_remove_dir(const std::string &dir)
{
#if defined(_WIN32)
    _rmdir(dir.c_str());
#else
    rmdir(dir.c_str());
#endif
}

#endif
