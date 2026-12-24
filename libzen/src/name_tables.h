#ifndef ZEN_NAME_TABLES_H
#define ZEN_NAME_TABLES_H

#include "vm.h"
#include <cstring>

/* Writing through its class (`Enemy.speed = 2`) a class variable that is only the starting value of a field, because the
** file of the class nowhere writes it so (Compiler::written_through_class). Arguments: class name and field name, each as
** (int length, const char *chars). */
#define ZEN_CLASS_VAR_WRITE_MSG                                                                                    \
    "AttributeError: cannot assign '%.*s.%.*s': a class variable is the starting value of that field in each new " \
    "instance, so instances that already exist would not see the change; it is shared when the file of the class " \
    "itself writes it through the class name, cls or type(self)"

namespace zen
{
    struct OperatorName
    {
        const char *name;
        uint8_t len;
        int slot;
    };

    static const OperatorName kOperatorNames[] = {
        {"__add__", 7, VM::SLOT_ADD},
        {"__radd__", 8, VM::SLOT_RADD},
        {"__sub__", 7, VM::SLOT_SUB},
        {"__rsub__", 8, VM::SLOT_RSUB},
        {"__mul__", 7, VM::SLOT_MUL},
        {"__rmul__", 8, VM::SLOT_RMUL},
        {"__div__", 7, VM::SLOT_DIV},
        {"__truediv__", 11, VM::SLOT_DIV},
        {"__rdiv__", 8, VM::SLOT_RDIV},
        {"__floordiv__", 12, VM::SLOT_IDIV},
        {"__pow__", 7, VM::SLOT_POW},
        {"__mod__", 7, VM::SLOT_MOD},
        {"__rmod__", 8, VM::SLOT_RMOD},
        {"__neg__", 7, VM::SLOT_NEG},
        {"__eq__", 6, VM::SLOT_EQ},
        {"__lt__", 6, VM::SLOT_LT},
        {"__le__", 6, VM::SLOT_LE},
        {"__gt__", 6, VM::SLOT_GT},
        {"__ge__", 6, VM::SLOT_GE},
        {"__str__", 7, VM::SLOT_STR},
        {"__len__", 7, VM::SLOT_LEN},
        {"__bool__", 8, VM::SLOT_BOOL},
        {"__hash__", 8, VM::SLOT_HASH},
    };

    static inline int operator_slot_for_name(const char *name, int len)
    {
        for (int i = 0; i < (int)(sizeof(kOperatorNames) / sizeof(kOperatorNames[0])); i++)
        {
            if (kOperatorNames[i].len == len &&
                memcmp(kOperatorNames[i].name, name, (size_t)len) == 0)
                return kOperatorNames[i].slot;
        }
        return -1;
    }
}

#endif /* ZEN_NAME_TABLES_H */
