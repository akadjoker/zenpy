# Where the techniques come from

Reference: CPython 3.12.3 (tag `v3.12.3`), read only.

## str.split (`libzen/src/memory.cpp`: `string_split`, `split_spans`, `split_piece`, `char_string`)

| Technique | Ours | Original |
|---|---|---|
| Whitespace split: skip blanks, take the run, repeat | `split_spans`, no-separator branch | `Objects/stringlib/split.h:54-94` (`split_whitespace`) |
| Split on a separator: find, take the piece before it, continue after it, the rest is the last piece | `split_spans`, separator branch | `Objects/stringlib/split.h:102-137` (`split_char`), `:145-184` (`split`) |
| The result list is allocated before it is filled and pushed without growing | `new_array_sized` + `array_push` in `string_split` | `Objects/stringlib/split.h:14-18` (`MAX_PREALLOC`, `PREALLOC_SIZE`), `:32-48` (`SPLIT_ADD`), `:51` (`FIX_PREALLOC_SIZE`). The original preallocates up to 12 slots and trims the size afterwards; here the pieces are found first into a span table and the list gets the exact count. |
| A one-character piece is a shared string, one per byte value | `char_string`, `GC::char_strings` | `Objects/unicodeobject.c:1764-1767` (`get_latin1_char`), `:1770-1777` (`unicode_char`), `:182` (`LATIN1`) |

Not taken: the original hands back the receiver itself as `list[0]` when it has no separator to split on (`split.h:75-82`).
