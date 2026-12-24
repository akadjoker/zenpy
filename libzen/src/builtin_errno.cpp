/*
** builtin_errno.cpp — import errno: the numbers of this platform, for `if e.errno == errno.ENOENT`.
*/

#include "module.h"
#include <cerrno>

namespace zen
{
    static const NativeConst errno_constants[] = {
#ifdef E2BIG
        {"E2BIG", val_int(E2BIG)},
#endif
#ifdef EACCES
        {"EACCES", val_int(EACCES)},
#endif
#ifdef EADDRINUSE
        {"EADDRINUSE", val_int(EADDRINUSE)},
#endif
#ifdef EADDRNOTAVAIL
        {"EADDRNOTAVAIL", val_int(EADDRNOTAVAIL)},
#endif
#ifdef EAFNOSUPPORT
        {"EAFNOSUPPORT", val_int(EAFNOSUPPORT)},
#endif
#ifdef EAGAIN
        {"EAGAIN", val_int(EAGAIN)},
#endif
#ifdef EALREADY
        {"EALREADY", val_int(EALREADY)},
#endif
#ifdef EBADF
        {"EBADF", val_int(EBADF)},
#endif
#ifdef EBUSY
        {"EBUSY", val_int(EBUSY)},
#endif
#ifdef ECANCELED
        {"ECANCELED", val_int(ECANCELED)},
#endif
#ifdef ECHILD
        {"ECHILD", val_int(ECHILD)},
#endif
#ifdef ECONNABORTED
        {"ECONNABORTED", val_int(ECONNABORTED)},
#endif
#ifdef ECONNREFUSED
        {"ECONNREFUSED", val_int(ECONNREFUSED)},
#endif
#ifdef ECONNRESET
        {"ECONNRESET", val_int(ECONNRESET)},
#endif
#ifdef EDEADLK
        {"EDEADLK", val_int(EDEADLK)},
#endif
#ifdef EDESTADDRREQ
        {"EDESTADDRREQ", val_int(EDESTADDRREQ)},
#endif
#ifdef EDOM
        {"EDOM", val_int(EDOM)},
#endif
#ifdef EEXIST
        {"EEXIST", val_int(EEXIST)},
#endif
#ifdef EFAULT
        {"EFAULT", val_int(EFAULT)},
#endif
#ifdef EFBIG
        {"EFBIG", val_int(EFBIG)},
#endif
#ifdef EHOSTUNREACH
        {"EHOSTUNREACH", val_int(EHOSTUNREACH)},
#endif
#ifdef EILSEQ
        {"EILSEQ", val_int(EILSEQ)},
#endif
#ifdef EINPROGRESS
        {"EINPROGRESS", val_int(EINPROGRESS)},
#endif
#ifdef EINTR
        {"EINTR", val_int(EINTR)},
#endif
#ifdef EINVAL
        {"EINVAL", val_int(EINVAL)},
#endif
#ifdef EIO
        {"EIO", val_int(EIO)},
#endif
#ifdef EISCONN
        {"EISCONN", val_int(EISCONN)},
#endif
#ifdef EISDIR
        {"EISDIR", val_int(EISDIR)},
#endif
#ifdef ELOOP
        {"ELOOP", val_int(ELOOP)},
#endif
#ifdef EMFILE
        {"EMFILE", val_int(EMFILE)},
#endif
#ifdef EMLINK
        {"EMLINK", val_int(EMLINK)},
#endif
#ifdef EMSGSIZE
        {"EMSGSIZE", val_int(EMSGSIZE)},
#endif
#ifdef ENAMETOOLONG
        {"ENAMETOOLONG", val_int(ENAMETOOLONG)},
#endif
#ifdef ENETDOWN
        {"ENETDOWN", val_int(ENETDOWN)},
#endif
#ifdef ENETRESET
        {"ENETRESET", val_int(ENETRESET)},
#endif
#ifdef ENETUNREACH
        {"ENETUNREACH", val_int(ENETUNREACH)},
#endif
#ifdef ENFILE
        {"ENFILE", val_int(ENFILE)},
#endif
#ifdef ENOBUFS
        {"ENOBUFS", val_int(ENOBUFS)},
#endif
#ifdef ENODEV
        {"ENODEV", val_int(ENODEV)},
#endif
#ifdef ENOENT
        {"ENOENT", val_int(ENOENT)},
#endif
#ifdef ENOEXEC
        {"ENOEXEC", val_int(ENOEXEC)},
#endif
#ifdef ENOLCK
        {"ENOLCK", val_int(ENOLCK)},
#endif
#ifdef ENOMEM
        {"ENOMEM", val_int(ENOMEM)},
#endif
#ifdef ENOPROTOOPT
        {"ENOPROTOOPT", val_int(ENOPROTOOPT)},
#endif
#ifdef ENOSPC
        {"ENOSPC", val_int(ENOSPC)},
#endif
#ifdef ENOSYS
        {"ENOSYS", val_int(ENOSYS)},
#endif
#ifdef ENOTCONN
        {"ENOTCONN", val_int(ENOTCONN)},
#endif
#ifdef ENOTDIR
        {"ENOTDIR", val_int(ENOTDIR)},
#endif
#ifdef ENOTEMPTY
        {"ENOTEMPTY", val_int(ENOTEMPTY)},
#endif
#ifdef ENOTSOCK
        {"ENOTSOCK", val_int(ENOTSOCK)},
#endif
#ifdef ENOTSUP
        {"ENOTSUP", val_int(ENOTSUP)},
#endif
#ifdef ENOTTY
        {"ENOTTY", val_int(ENOTTY)},
#endif
#ifdef ENXIO
        {"ENXIO", val_int(ENXIO)},
#endif
#ifdef EOPNOTSUPP
        {"EOPNOTSUPP", val_int(EOPNOTSUPP)},
#endif
#ifdef EOVERFLOW
        {"EOVERFLOW", val_int(EOVERFLOW)},
#endif
#ifdef EPERM
        {"EPERM", val_int(EPERM)},
#endif
#ifdef EPIPE
        {"EPIPE", val_int(EPIPE)},
#endif
#ifdef EPROTO
        {"EPROTO", val_int(EPROTO)},
#endif
#ifdef EPROTONOSUPPORT
        {"EPROTONOSUPPORT", val_int(EPROTONOSUPPORT)},
#endif
#ifdef EPROTOTYPE
        {"EPROTOTYPE", val_int(EPROTOTYPE)},
#endif
#ifdef ERANGE
        {"ERANGE", val_int(ERANGE)},
#endif
#ifdef EROFS
        {"EROFS", val_int(EROFS)},
#endif
#ifdef ESPIPE
        {"ESPIPE", val_int(ESPIPE)},
#endif
#ifdef ESRCH
        {"ESRCH", val_int(ESRCH)},
#endif
#ifdef ETIMEDOUT
        {"ETIMEDOUT", val_int(ETIMEDOUT)},
#endif
#ifdef EWOULDBLOCK
        {"EWOULDBLOCK", val_int(EWOULDBLOCK)},
#endif
#ifdef EXDEV
        {"EXDEV", val_int(EXDEV)},
#endif
    };

    extern const NativeLib zen_lib_errno = {
        "errno",
        nullptr, 0,
        errno_constants,
        (int)(sizeof(errno_constants) / sizeof(errno_constants[0])),
        nullptr
    };

} /* namespace zen */
