/* =========================================================
** platform_file.cpp — files and folders by name, with UTF-8 paths on Windows too
** ========================================================= */

#include "platform_file.h"
#include <cstdlib>
#include <cstring>

#if defined(_WIN32)
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
#include <direct.h>
#include <stdio.h> /* _wfopen, _wremove, _wrename */
#include <wchar.h>

namespace zen
{
    /* A path in UTF-16, for the wide functions. */
    struct WidePath
    {
        wchar_t small[MAX_PATH + 1];
        wchar_t *text;

        explicit WidePath(const char *path) : text(small)
        {
            int n = convert(CP_UTF8, MB_ERR_INVALID_CHARS, path);
            if (n == 0)
                n = convert(CP_ACP, 0, path);
            if (n == 0)
                text[0] = L'\0';
        }
        ~WidePath()
        {
            if (text != small)
                free(text);
        }
        WidePath(const WidePath &) = delete;
        WidePath &operator=(const WidePath &) = delete;

    private:
        int convert(UINT code_page, DWORD flags, const char *path)
        {
            const int n = MultiByteToWideChar(code_page, flags, path, -1, nullptr, 0);
            if (n > (int)(sizeof small / sizeof small[0]))
            {
                wchar_t *grown = (wchar_t *)malloc((size_t)n * sizeof(wchar_t));
                if (!grown)
                    return 0;
                text = grown;
            }
            return n > 0 ? MultiByteToWideChar(code_page, flags, path, -1, text, n) : 0;
        }
    };

    FILE *platform_fopen(const char *path, const char *mode)
    {
        wchar_t wide_mode[16];
        size_t n = 0;
        for (; mode[n] && n < 15; n++)
            wide_mode[n] = (wchar_t)(unsigned char)mode[n];
        wide_mode[n] = L'\0';
        return _wfopen(WidePath(path).text, wide_mode);
    }

    int64_t platform_fseek(FILE *file, int64_t offset, int whence)
    {
        return _fseeki64(file, offset, whence) == 0 ? _ftelli64(file) : -1;
    }

    /* glibc's remove() takes files and empty folders; the CRT's refuses folders. */
    bool platform_remove(const char *path)
    {
        const WidePath wide(path);
        const DWORD attributes = GetFileAttributesW(wide.text);
        if (attributes != INVALID_FILE_ATTRIBUTES && (attributes & FILE_ATTRIBUTE_DIRECTORY) != 0)
            return RemoveDirectoryW(wide.text) != 0;
        return _wremove(wide.text) == 0;
    }

    bool platform_rename(const char *from, const char *to)
    {
        return _wrename(WidePath(from).text, WidePath(to).text) == 0;
    }

    bool platform_mkdir(const char *path) { return _wmkdir(WidePath(path).text) == 0; }
    bool platform_chdir(const char *path) { return _wchdir(WidePath(path).text) == 0; }

    bool platform_getcwd(char *buf, size_t cap)
    {
        wchar_t *wide = _wgetcwd(nullptr, 0);
        if (!wide)
            return false;
        const int n = WideCharToMultiByte(CP_UTF8, 0, wide, -1, buf, (int)cap, nullptr, nullptr);
        free(wide);
        return n > 0;
    }

    PathKind platform_path_kind(const char *path)
    {
        const DWORD attributes = GetFileAttributesW(WidePath(path).text);
        if (attributes == INVALID_FILE_ATTRIBUTES)
            return PATH_NONE;
        return (attributes & FILE_ATTRIBUTE_DIRECTORY) != 0 ? PATH_DIR : PATH_FILE;
    }

    PlatformDir::PlatformDir(const char *path) : handle_(nullptr), found_(nullptr), first_(true)
    {
        const size_t n = strlen(path);
        char *pattern = (char *)malloc(n + 3);
        found_ = malloc(sizeof(WIN32_FIND_DATAW));
        if (pattern && found_)
        {
            memcpy(pattern, path, n);
            memcpy(pattern + n, "\\*", 3);
            HANDLE h = FindFirstFileW(WidePath(pattern).text, (WIN32_FIND_DATAW *)found_);
            handle_ = h == INVALID_HANDLE_VALUE ? nullptr : h;
        }
        free(pattern);
    }

    PlatformDir::~PlatformDir()
    {
        if (handle_)
            FindClose((HANDLE)handle_);
        free(found_);
    }

    const char *PlatformDir::next()
    {
        WIN32_FIND_DATAW *found = (WIN32_FIND_DATAW *)found_;
        while (handle_)
        {
            if (!first_ && !FindNextFileW((HANDLE)handle_, found))
                return nullptr;
            first_ = false;
            if (wcscmp(found->cFileName, L".") == 0 || wcscmp(found->cFileName, L"..") == 0)
                continue;
            if (WideCharToMultiByte(CP_UTF8, 0, found->cFileName, -1, name_, (int)sizeof name_, nullptr, nullptr) > 0)
                return name_;
        }
        return nullptr;
    }
}

#else /* POSIX, Android, wasm */

#include <dirent.h>
#include <sys/stat.h>
#include <sys/types.h>
#include <unistd.h>

namespace zen
{
    FILE *platform_fopen(const char *path, const char *mode) { return fopen(path, mode); }

    int64_t platform_fseek(FILE *file, int64_t offset, int whence)
    {
        if ((int64_t)(off_t)offset != offset)
            return -1; /* a system with 32-bit file positions */
        return fseeko(file, (off_t)offset, whence) == 0 ? (int64_t)ftello(file) : -1;
    }

    bool platform_remove(const char *path) { return remove(path) == 0; }
    bool platform_rename(const char *from, const char *to) { return rename(from, to) == 0; }
    bool platform_mkdir(const char *path) { return mkdir(path, 0755) == 0; }
    bool platform_chdir(const char *path) { return chdir(path) == 0; }
    bool platform_getcwd(char *buf, size_t cap) { return getcwd(buf, cap) != nullptr; }

    PathKind platform_path_kind(const char *path)
    {
        struct stat st;
        if (stat(path, &st) != 0)
            return PATH_NONE;
        return S_ISDIR(st.st_mode) ? PATH_DIR : S_ISREG(st.st_mode) ? PATH_FILE : PATH_OTHER;
    }

    PlatformDir::PlatformDir(const char *path) : handle_(opendir(path)) {}

    PlatformDir::~PlatformDir()
    {
        if (handle_)
            closedir((DIR *)handle_);
    }

    const char *PlatformDir::next()
    {
        while (struct dirent *entry = readdir((DIR *)handle_))
            if (strcmp(entry->d_name, ".") != 0 && strcmp(entry->d_name, "..") != 0)
                return entry->d_name;
        return nullptr;
    }
}

#endif
