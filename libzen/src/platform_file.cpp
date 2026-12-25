/* =========================================================
** platform_file.cpp — files and folders by name, with UTF-8 paths on Windows too
** ========================================================= */

#include "platform_file.h"
#include <cerrno>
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
#include <fcntl.h>
#include <io.h>
#include <stdio.h> /* _wfdopen, _wremove, _wrename */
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

    /* errno for what a Windows function has just refused; false, to return at once */
    static bool failed()
    {
        switch (GetLastError())
        {
        case ERROR_FILE_NOT_FOUND: case ERROR_PATH_NOT_FOUND: case ERROR_INVALID_DRIVE: case ERROR_BAD_NETPATH:
        case ERROR_BAD_NET_NAME: case ERROR_BAD_PATHNAME: case ERROR_FILENAME_EXCED_RANGE:
            errno = ENOENT; break;
        case ERROR_ACCESS_DENIED: case ERROR_SHARING_VIOLATION: case ERROR_LOCK_VIOLATION: case ERROR_CURRENT_DIRECTORY:
        case ERROR_DELETE_PENDING: case ERROR_WRITE_PROTECT:
            errno = EACCES; break;
        case ERROR_FILE_EXISTS: case ERROR_ALREADY_EXISTS: errno = EEXIST; break;
        case ERROR_DIR_NOT_EMPTY: errno = ENOTEMPTY; break;
        case ERROR_DIRECTORY: errno = ENOTDIR; break;
        case ERROR_NOT_SAME_DEVICE: errno = EXDEV; break;
        case ERROR_TOO_MANY_OPEN_FILES: errno = EMFILE; break;
        case ERROR_DISK_FULL: errno = ENOSPC; break;
        default: errno = EINVAL; break;
        }
        return false;
    }

    /* Not _wfopen: a file it opens cannot be removed or renamed until it is closed, and a File the script dropped is closed
    ** only when it is collected. FILE_SHARE_DELETE is what allows it. */
    FILE *platform_fopen(const char *path, const char *mode)
    {
        const bool create_new = strchr(mode, 'x') != nullptr;
        const bool append = mode[0] == 'a', read_only = mode[0] == 'r', both = strchr(mode, '+') != nullptr;
        if (!append && !read_only && mode[0] != 'w' && mode[0] != 'x')
        {
            errno = EINVAL;
            return nullptr;
        }
        const DWORD access = both ? GENERIC_READ | GENERIC_WRITE : read_only ? GENERIC_READ : GENERIC_WRITE;
        const DWORD how = create_new ? CREATE_NEW : read_only ? OPEN_EXISTING : append ? OPEN_ALWAYS : CREATE_ALWAYS;
        HANDLE h = CreateFileW(WidePath(path).text, access, FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE, nullptr, how,
                               FILE_ATTRIBUTE_NORMAL, nullptr);
        if (h == INVALID_HANDLE_VALUE)
        {
            failed();
            return nullptr;
        }
        const bool binary = strchr(mode, 'b') != nullptr;
        const int fd = _open_osfhandle((intptr_t)h, (append ? _O_APPEND : 0) | (read_only && !both ? _O_RDONLY : 0) |
                                                        (binary ? 0 : _O_TEXT));
        if (fd < 0) /* errno is EMFILE */
        {
            CloseHandle(h);
            return nullptr;
        }
        wchar_t stream_mode[4] = {read_only ? L'r' : append ? L'a' : L'w'};
        int n = 1;
        if (both)
            stream_mode[n++] = L'+';
        if (binary)
            stream_mode[n++] = L'b';
        FILE *file = _wfdopen(fd, stream_mode);
        if (!file)
        {
            const int why = errno;
            _close(fd);
            errno = why;
        }
        return file;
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
            return RemoveDirectoryW(wide.text) != 0 || failed();
        return _wremove(wide.text) == 0;
    }

    bool platform_rename(const char *from, const char *to)
    {
        return _wrename(WidePath(from).text, WidePath(to).text) == 0;
    }

    bool platform_replace(const char *from, const char *to)
    {
        return MoveFileExW(WidePath(from).text, WidePath(to).text, MOVEFILE_REPLACE_EXISTING) != 0 || failed();
    }

    bool platform_mkdir(const char *path, int) { return _wmkdir(WidePath(path).text) == 0; }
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

    int64_t platform_process_id() { return (int64_t)GetCurrentProcessId(); }
    int platform_cpu_count()
    {
        SYSTEM_INFO info;
        GetSystemInfo(&info);
        return (int)info.dwNumberOfProcessors;
    }
    bool platform_isatty(int descriptor) { return _isatty(descriptor) != 0; }

    bool platform_executable(char *buf, size_t cap)
    {
        wchar_t wide[1024];
        const DWORD n = GetModuleFileNameW(nullptr, wide, 1024);
        return n > 0 && n < 1024 && WideCharToMultiByte(CP_UTF8, 0, wide, -1, buf, (int)cap, nullptr, nullptr) > 0;
    }

    PathKind platform_path_kind(const char *path)
    {
        const DWORD attributes = GetFileAttributesW(WidePath(path).text);
        if (attributes == INVALID_FILE_ATTRIBUTES)
            return PATH_NONE;
        return (attributes & FILE_ATTRIBUTE_DIRECTORY) != 0 ? PATH_DIR : PATH_FILE;
    }

    static double unix_seconds(const FILETIME &t)
    {
        const uint64_t ticks = ((uint64_t)t.dwHighDateTime << 32) | t.dwLowDateTime; /* 100 ns since 1601 */
        return (double)((int64_t)ticks - 116444736000000000LL) / 1e7;
    }

    bool platform_path_info(const char *path, bool, PathInfo *out)
    {
        WIN32_FILE_ATTRIBUTE_DATA found;
        if (!GetFileAttributesExW(WidePath(path).text, GetFileExInfoStandard, &found))
            return failed();
        const bool folder = (found.dwFileAttributes & FILE_ATTRIBUTE_DIRECTORY) != 0;
        out->size = folder ? 0 : (int64_t)(((uint64_t)found.nFileSizeHigh << 32) | found.nFileSizeLow);
        out->modified = unix_seconds(found.ftLastWriteTime);
        out->accessed = unix_seconds(found.ftLastAccessTime);
        out->changed = unix_seconds(found.ftCreationTime);
        out->mode = folder ? 0040777 : (found.dwFileAttributes & FILE_ATTRIBUTE_READONLY) != 0 ? 0100444 : 0100666;
        out->is_link = false;
        return true;
    }

    /* A handle to ask about a file or a folder, never to read it. */
    static HANDLE open_to_ask(const char *path)
    {
        return CreateFileW(WidePath(path).text, 0, FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE, nullptr, OPEN_EXISTING,
                           FILE_FLAG_BACKUP_SEMANTICS, nullptr);
    }

    int platform_same_file(const char *a, const char *b)
    {
        /* Both open at once: the index of a closed file may be given to another. */
        const HANDLE files[2] = {open_to_ask(a), open_to_ask(b)};
        BY_HANDLE_FILE_INFORMATION info[2];
        int result = -1;
        if (files[0] != INVALID_HANDLE_VALUE && files[1] != INVALID_HANDLE_VALUE &&
            GetFileInformationByHandle(files[0], &info[0]) && GetFileInformationByHandle(files[1], &info[1]))
            result = info[0].dwVolumeSerialNumber == info[1].dwVolumeSerialNumber &&
                     info[0].nFileIndexHigh == info[1].nFileIndexHigh && info[0].nFileIndexLow == info[1].nFileIndexLow;
        else
            failed();
        for (HANDLE file : files)
            if (file != INVALID_HANDLE_VALUE)
                CloseHandle(file);
        return result;
    }

    bool platform_final_path(const char *path, char *buf, size_t cap)
    {
        const HANDLE file = open_to_ask(path);
        if (file == INVALID_HANDLE_VALUE)
            return false;
        wchar_t wide[4096];
        const DWORD n = GetFinalPathNameByHandleW(file, wide, 4096, FILE_NAME_NORMALIZED | VOLUME_NAME_DOS);
        CloseHandle(file);
        if (n == 0 || n >= 4096)
            return false;
        wchar_t *text = wide; /* \\?\C:\x is C:\x and \\?\UNC\host\x is \\host\x */
        if (wcsncmp(text, L"\\\\?\\UNC\\", 8) == 0)
        {
            text += 6;
            text[0] = L'\\';
        }
        else if (wcsncmp(text, L"\\\\?\\", 4) == 0)
            text += 4;
        return WideCharToMultiByte(CP_UTF8, 0, text, -1, buf, (int)cap, nullptr, nullptr) > 0;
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
#if defined(__APPLE__)
#include <mach-o/dyld.h>
#endif
#include <sys/stat.h>
#include <sys/types.h>
#include <unistd.h>

namespace zen
{
    FILE *platform_fopen(const char *path, const char *mode)
    {
        if (mode[0] != 'x')
            return fopen(path, mode);
        char exclusive[8]; /* Python's "xb" is C's "wbx" */
        snprintf(exclusive, sizeof exclusive, "w%.4sx", mode + 1);
        return fopen(path, exclusive);
    }

    int64_t platform_fseek(FILE *file, int64_t offset, int whence)
    {
        if ((int64_t)(off_t)offset != offset)
            return -1; /* a system with 32-bit file positions */
        return fseeko(file, (off_t)offset, whence) == 0 ? (int64_t)ftello(file) : -1;
    }

    bool platform_remove(const char *path) { return remove(path) == 0; }
    bool platform_rename(const char *from, const char *to) { return rename(from, to) == 0; }
    bool platform_replace(const char *from, const char *to) { return rename(from, to) == 0; }
    bool platform_mkdir(const char *path, int mode) { return mkdir(path, (mode_t)mode) == 0; }
    bool platform_chdir(const char *path) { return chdir(path) == 0; }
    bool platform_getcwd(char *buf, size_t cap) { return getcwd(buf, cap) != nullptr; }

    int64_t platform_process_id() { return (int64_t)getpid(); }
    int platform_cpu_count()
    {
        const long n = sysconf(_SC_NPROCESSORS_ONLN);
        return n > 0 ? (int)n : 0;
    }
    bool platform_isatty(int descriptor) { return isatty(descriptor) != 0; }

    bool platform_executable(char *buf, size_t cap)
    {
#if defined(__APPLE__)
        uint32_t size = (uint32_t)cap;
        return _NSGetExecutablePath(buf, &size) == 0;
#else
        const ssize_t n = readlink("/proc/self/exe", buf, cap - 1);
        if (n <= 0)
            return false;
        buf[n] = '\0';
        return true;
#endif
    }

    PathKind platform_path_kind(const char *path)
    {
        struct stat st;
        if (stat(path, &st) != 0)
            return PATH_NONE;
        return S_ISDIR(st.st_mode) ? PATH_DIR : S_ISREG(st.st_mode) ? PATH_FILE : PATH_OTHER;
    }

    static double unix_seconds(const struct timespec &t) { return (double)t.tv_sec + 1e-9 * (double)t.tv_nsec; }

    bool platform_path_info(const char *path, bool follow_links, PathInfo *out)
    {
        struct stat st;
        if ((follow_links ? stat(path, &st) : lstat(path, &st)) != 0)
            return false;
        out->size = (int64_t)st.st_size;
#if defined(__APPLE__)
        out->modified = unix_seconds(st.st_mtimespec);
        out->accessed = unix_seconds(st.st_atimespec);
        out->changed = unix_seconds(st.st_ctimespec);
#else
        out->modified = unix_seconds(st.st_mtim);
        out->accessed = unix_seconds(st.st_atim);
        out->changed = unix_seconds(st.st_ctim);
#endif
        out->mode = (int)st.st_mode;
        out->is_link = S_ISLNK(st.st_mode);
        return true;
    }

    int platform_same_file(const char *a, const char *b)
    {
        struct stat x, y;
        if (stat(a, &x) != 0 || stat(b, &y) != 0)
            return -1;
        return x.st_dev == y.st_dev && x.st_ino == y.st_ino;
    }

    bool platform_read_link(const char *path, char *buf, size_t cap)
    {
        const ssize_t n = readlink(path, buf, cap - 1);
        if (n <= 0)
            return false;
        buf[n] = '\0';
        return true;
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
