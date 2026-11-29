#ifndef ZEN_TEXT_INTERNAL_H
#define ZEN_TEXT_INTERNAL_H

#include <ct/string.hpp>
#include "vm.h"

namespace zen
{
    /* builtin_base.cpp: the text print() shows for a value (repr: strings quoted) */
    void zen_append_value(VM *vm, ct::String &out, Value v, bool repr);
}

#endif
