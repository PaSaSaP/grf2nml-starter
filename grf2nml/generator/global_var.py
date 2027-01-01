"""global_var — GLOBAL_VAR / FEAT_GLOBAL_VAR feature handling for Define.

Handles GLOBAL_VAR definitions which are special: they do not produce an
``item()`` block.  Instead they emit either a ``cargotable { ... }`` block
(property 09) or a ``basecost { ... }`` block.  Other properties fall back
to a TODO stub.
"""

import ast as _ast
from typing import Any

from ..cargotable import CargoTable
from ..label_tables import RailtypeTableError
from .basecost import BASECOST_BASE_OFFSET, BASECOST_ENTRY_SIZE, format_basecost_block
from .comments import mark_generator_comments
from .define_utils import format_nml_text, format_entry_string
from .global_var_table import (
  TableEntry,
  apply_modify_sprites,
  build_railtype_table_block,
)


def build_cargotable_block(entries: list[Any]) -> str:
  """Builds an NML ``cargotable { ... }`` block from evaluated entries.

  String entries (``bytes``/``str``) are formatted per byte with
  ``format_entry_string``: printable ASCII stays literal and every other byte
  becomes a ``\\XX`` hex escape.  Non-string values are stringified and quoted
  with the legacy helper.
  """
  lines = ["cargotable {"]
  for entry in entries:
    if isinstance(entry, (bytes, str)):
      text = format_entry_string(entry)
    else:
      text = format_nml_text(str(entry))
    lines.append(f"    {text},")
  lines[-1] = lines[-1].removesuffix(",")
  lines.append("}")
  return "\n".join(lines) + "\n"


def single_basecost_entry(item_id: Any, props: list[tuple[str, Any]]) -> tuple[int, int] | None:
  """Zwraca (indeks, wartość) dla pojedynczego GLOBAL_VAR z `basecost`, jeśli poprawne."""
  if not isinstance(item_id, int) or isinstance(item_id, bool):
    return None
  value: Any = None
  found = False
  for name, candidate in props:
    if name == "basecost":
      value = candidate
      found = True
      break
  if not found:
    return None
  if isinstance(value, (list, tuple)):
    if len(value) != 1:
      return None
    value = value[0]
  if not isinstance(value, int) or isinstance(value, bool):
    return None
  return (item_id, value)


def generate_global_var_cargo_table(props: list[tuple[str, Any]], node_line: int) -> str:
  """Emits a cargotable block for a GLOBAL_VAR definition.

  Returns a TODO stub when no ``cargo_table`` property is present or when
  it is not a list/tuple.
  """
  cargo_table_entries: Any = None
  for name, value in props:
    if name == "cargo_table":
      cargo_table_entries = value
      break

  if cargo_table_entries is None:
    return mark_generator_comments(f"// TODO: DefineMultiple GLOBAL_VAR without cargo_table (line {node_line})")

  if not isinstance(cargo_table_entries, (list, tuple)):
    return mark_generator_comments(f"// TODO: DefineMultiple cargo_table is not a list (line {node_line})")

  entries: list[Any] = []
  for index, entry in enumerate(cargo_table_entries):
    try:
      entries.append(_ast.literal_eval(entry))
    except (ValueError, TypeError):
      return mark_generator_comments(
        f"// TODO: DefineMultiple GLOBAL_VAR cargo_table (line {node_line}) has unsupported entry at index {index}"
      )
  return build_cargotable_block(entries)


def generate_global_var_basecost_single(item_id: Any, props: list[tuple[str, Any]]) -> str:
  """Emits a basecost block for a single Define(GLOBAL_VAR) definition."""
  entry = single_basecost_entry(item_id, props)
  if entry is not None:
    return format_basecost_block([entry])
  return f"// TODO: GLOBAL_VAR basecost (id={item_id}) has unsupported value or index"


def _basecost_entry_value(entry: TableEntry, value: int) -> int | str:
  """Returns the NML value for one basecode entry, honoring ModifySprites.

  The last modification wins for an entry, matching the previous per-byte
  mapping; entries without modifications keep their original constant.
  """
  if entry.modifications:
    return entry.modifications[-1].param
  return value


def generate_global_var_basecost_multiple(
  node: Any,
  first_id: Any,
  count: Any,
  basecost_elts: list[_ast.expr],
  modify_sprites: list[dict] | None,
) -> str:
  """Emits a basecost block for DefineMultiple(GLOBAL_VAR).

  Applies the shared ModifySprites mapping: offset 8 → basecode[0],
  offset 9 → basecode[1], etc. (index = offset - 8).  Each modified byte
  is replaced with ``param[0x{num-1:02X}]``.  Entry size is one byte; the
  shared mapper also handles ranges spanning multiple entries.
  """
  if not (isinstance(first_id, int) and not isinstance(first_id, bool)):
    return mark_generator_comments(
      f"// TODO: DefineMultiple GLOBAL_VAR basecost (line {node.line}) has invalid first_id"
    )
  if not (isinstance(count, int) and not isinstance(count, bool)) or count <= 0:
    return mark_generator_comments(f"// TODO: DefineMultiple GLOBAL_VAR basecost (line {node.line}) has invalid count")
  if len(basecost_elts) != count:
    return mark_generator_comments(f"// TODO: DefineMultiple GLOBAL_VAR basecost (line {node.line}) has invalid length")

  values: list[int] = []
  for index, elt in enumerate(basecost_elts):
    try:
      value = _ast.literal_eval(elt)
    except (ValueError, TypeError):
      return mark_generator_comments(
        f"// TODO: DefineMultiple GLOBAL_VAR basecost (line {node.line}) has unsupported value at index {index}"
      )
    if not isinstance(value, int) or isinstance(value, bool):
      return mark_generator_comments(
        f"// TODO: DefineMultiple GLOBAL_VAR basecost (line {node.line}) has unsupported value at index {index}"
      )
    values.append(value)

  result = apply_modify_sprites(
    modify_sprites,
    BASECOST_BASE_OFFSET,
    BASECOST_ENTRY_SIZE,
    values,
  )
  entries: list[tuple[int, int | str]] = []
  for index, value in enumerate(values):
    entry = result.entries[index]
    entries.append((first_id + index, _basecost_entry_value(entry, value)))
  return format_basecost_block(entries)


def generate_global_var(
  feat_feature: str,
  item_id: Any,
  props: list[tuple[str, Any]],
  table: CargoTable | None,
  all_nodes: list[Any] | None,
  node_line: int,
  modify_sprites: list[dict] | None = None,
  conversion_tables: Any = None,
) -> str | None:
  """Dispatch for GLOBAL_VAR / FEAT_GLOBAL_VAR feature.

  Handles cargo_table, railtype_table and basecost properties; returns a TODO
  stub for anything else.  ``modify_sprites`` applies to a single
  railtype_table list, whose entries are ordered by the ModifySprites offsets.
  """
  if feat_feature not in {"GLOBAL_VAR", "FEAT_GLOBAL_VAR"}:
    return None

  external_railtyable_table = None
  if conversion_tables is not None:
    external_railtyable_table = getattr(conversion_tables, "railtyable_table", None)

  for name, value in props:
    if name == "cargo_table" and isinstance(value, (list, tuple)):
      return build_cargotable_block(list(value))

  for name, value in props:
    if name in {"railtype_table", "railtyable_table"} and isinstance(value, (list, tuple)):
      if external_railtyable_table is not None:
        try:
          entries = external_railtyable_table.entries()
        except RailtypeTableError as exc:
          return mark_generator_comments(f"// TODO: {exc}")
        return build_railtype_table_block(entries, modify_sprites)
      return build_railtype_table_block(value, modify_sprites)

  if any(name == "basecost" for name, _ in props):
    entry = single_basecost_entry(item_id, props)
    if entry is not None:
      if modify_sprites:
        result = apply_modify_sprites(
          modify_sprites,
          BASECOST_BASE_OFFSET,
          BASECOST_ENTRY_SIZE,
          [entry[1]],
        )
        value = _basecost_entry_value(result.entries[0], entry[1])
        return format_basecost_block([(item_id, value)])
      return format_basecost_block([entry])
    return f"// TODO: GLOBAL_VAR basecost (id={item_id}) has unsupported value or index"

  return f"// TODO: GLOBAL_VAR definition (id={item_id}) is not supported"
