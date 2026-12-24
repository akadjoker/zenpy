#ifndef ZEN_DATACLASS_SOURCE_H
#define ZEN_DATACLASS_SOURCE_H

#include "lexer.h"
#include <ct/string.hpp>

namespace zen
{
    /* A source with `@dataclass` written out: the methods the decorator would make are added at the end of each class as
    ** source, so that they run as any hand-written method does. A comment `#\x01<line>` sets the number of the line after
    ** it (Lexer::skip_line_comment), and every line of the script keeps its own. Empty out: there was nothing to do.
    ** Returns nullptr, or the message of an error at *where. */
    const char *expand_dataclasses(const char *source, const char *filename, ct::String &out, Token *where);
}

#endif
