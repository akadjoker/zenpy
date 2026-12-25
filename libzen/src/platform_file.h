#ifndef ZEN_PLATFORM_FILE_H
#define ZEN_PLATFORM_FILE_H

#include <cstdint>
#include <cstdio>

/* Files by name. A path of a script is UTF-8 everywhere; Windows' narrow functions read it in the machine's code page,
** so there the wide ones are used. A path that is not UTF-8 goes to the narrow ones as it is. */
namespace zen
{
    FILE *platform_fopen(const char *path, const char *mode);
    int64_t platform_fseek(FILE *file, int64_t offset, int whence); /* the new position, also past 2 GB; -1: it failed */
    bool platform_remove(const char *path);                         /* a file or an empty folder */
    bool platform_rename(const char *from, const char *to);  /* Windows: fails when `to` is there */
    bool platform_replace(const char *from, const char *to); /* takes the place of `to` */
    bool platform_mkdir(const char *path, int mode = 0777); /* mode: less the umask; Windows has none */
    bool platform_chdir(const char *path);
    bool platform_getcwd(char *buf, size_t cap);

    int64_t platform_process_id();
    int platform_cpu_count(); /* 0: the system does not say */
    bool platform_isatty(int descriptor); /* 0, 1, 2 */
    bool platform_executable(char *buf, size_t cap); /* the path of the running program; false: not known */

    enum PathKind { PATH_NONE, PATH_FILE, PATH_DIR, PATH_OTHER };
    PathKind platform_path_kind(const char *path);

    struct PathInfo
    {
        int64_t size;
        double modified, accessed, changed; /* seconds since 1970 */
        int mode;                           /* st_mode, as POSIX has it */
        bool is_link;                       /* only when links are not followed */
    };
    bool platform_path_info(const char *path, bool follow_links, PathInfo *out); /* false: errno says why */
    int platform_same_file(const char *a, const char *b); /* one file under two names? -1: errno says why */
#if defined(_WIN32)
    bool platform_final_path(const char *path, char *buf, size_t cap); /* the links followed; false: it is not there */
#else
    bool platform_read_link(const char *path, char *buf, size_t cap); /* where a link goes; false: it is not one */
#endif

    /* The names in a folder, without "." and "..". */
    class PlatformDir
    {
    public:
        explicit PlatformDir(const char *path);
        ~PlatformDir();
        PlatformDir(const PlatformDir &) = delete;
        PlatformDir &operator=(const PlatformDir &) = delete;
        bool is_open() const { return handle_ != nullptr; }
        const char *next(); /* the next name, good until the next call; nullptr at the end */

    private:
        void *handle_;
#if defined(_WIN32)
        void *found_; /* WIN32_FIND_DATAW */
        bool first_;
        char name_[1024];
#endif
    };
}

#endif
