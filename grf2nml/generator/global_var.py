"""global_var — GLOBAL_VAR / FEAT_GLOBAL_VAR feature handling for Define.

Handles GLOBAL_VAR definitions which are special: they do not produce an
``item()`` block.  Instead they emit either a ``cargotable { ... }`` block
(property 09) or a ``basecost { ... }`` block.  Other properties fall back
to a TODO stub.
"""

import ast as _ast
from typing import Any

from ..cargotable import CargoTable
from .basecost import format_basecost_block
from .comments import _mark_generator_comments
from .define_utils import _format_nml_text


def _build_cargotable_block(entries: list[Any]) -> str:
  """Builds an NML ``cargotable { ... }`` block from evaluated entries.

  Entries may be ``bytes`` (decoded latin-1), ``str`` or any other value
  stringified with ``str()``.
  """
  lines = ["cargotable {"]
  for entry in entries:
    if isinstance(entry, bytes):
      text = entry.decode("latin-1")
    elif isinstance(entry, str):
      text = entry
    else:
      text = str(entry)
    lines.append(f"    {_format_nml_text(text)},")
  if lines[-1].endswith(","):
    lines[-1] = lines[-1][:-1]
  lines.append("}")
  return "\n".join(lines) + "\n"


def _single_basecost_entry(item_id: Any, props: list[tuple[str, Any]]) -> tuple[int, int] | None:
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
    return _mark_generator_comments(f"// TODO: DefineMultiple GLOBAL_VAR without cargo_table (line {node_line})")

  if not isinstance(cargo_table_entries, (list, tuple)):
    return _mark_generator_comments(f"// TODO: DefineMultiple cargo_table is not a list (line {node_line})")

  entries: list[Any] = []
  for index, entry in enumerate(cargo_table_entries):
    try:
      entries.append(_ast.literal_eval(entry))
    except (ValueError, TypeError):
      return _mark_generator_comments(
        f"// TODO: DefineMultiple GLOBAL_VAR cargo_table (line {node_line}) has unsupported entry at index {index}"
      )
  return _build_cargotable_block(entries)


def generate_global_var_basecost_single(item_id: Any, props: list[tuple[str, Any]]) -> str:
  """Emits a basecost block for a single Define(GLOBAL_VAR) definition."""
  entry = _single_basecost_entry(item_id, props)
  if entry is not None:
    return format_basecost_block([entry])
  return f"// TODO: GLOBAL_VAR basecost (id={item_id}) has unsupported value or index"


def generate_global_var_basecost_multiple(
  node: Any,
  first_id: Any,
  count: Any,
  basecost_elts: list[_ast.expr],
  modify_sprites: list[dict] | None,
) -> str:
  """Emits a basecost block for DefineMultiple(GLOBAL_VAR).

  Applies ModifySprites param substitution: offset 8 → basecost[0],
  offset 9 → basecost[1], etc. (index = offset - 8).  Each modified byte
  is replaced with ``param[0x{num-1:02X}]``.
  """
  if not (isinstance(first_id, int) and not isinstance(first_id, bool)):
    return _mark_generator_comments(
      f"// TODO: DefineMultiple GLOBAL_VAR basecost (line {node.line}) has invalid first_id"
    )
  if not (isinstance(count, int) and not isinstance(count, bool)) or count <= 0:
    return _mark_generator_comments(f"// TODO: DefineMultiple GLOBAL_VAR basecost (line {node.line}) has invalid count")
  if len(basecost_elts) != count:
    return _mark_generator_comments(
      f"// TODO: DefineMultiple GLOBAL_VAR basecost (line {node.line}) has invalid length"
    )

  # Build offset -> param reference mapping from ModifySprites.
  offset_to_param: dict[int, str] = {}
  if modify_sprites:
    for mod in modify_sprites:
      if not isinstance(mod, dict):
        continue
      offset = mod.get("offset")
      num = mod.get("num")
      size = mod.get("size", 1)
      if not isinstance(offset, int) or isinstance(offset, bool):
        continue
      if not isinstance(num, int) or isinstance(num, bool):
        continue
      if not isinstance(size, int) or isinstance(size, bool) or size < 1:
        continue
      param_ref = f"param[0x{num - 1:02X}]"
      for i in range(size):
        offset_to_param[offset + i] = param_ref

  entries: list[tuple[int, int | str]] = []
  for index, elt in enumerate(basecost_elts):
    try:
      value = _ast.literal_eval(elt)
    except (ValueError, TypeError):
      return _mark_generator_comments(
        f"// TODO: DefineMultiple GLOBAL_VAR basecost (line {node.line}) has unsupported value at index {index}"
      )
    if not isinstance(value, int) or isinstance(value, bool):
      return _mark_generator_comments(
        f"// TODO: DefineMultiple GLOBAL_VAR basecost (line {node.line}) has unsupported value at index {index}"
      )
    offset_for_entry = index + 8
    if offset_for_entry in offset_to_param:
      value = offset_to_param[offset_for_entry]
    entries.append((first_id + index, value))
  return format_basecost_block(entries)


def generate_global_var(
  feature: str,
  item_id: Any,
  props: list[tuple[str, Any]],
  table: CargoTable | None,
  all_nodes: list[Any] | None,
  node_line: int,
) -> str | None:
  """Dispatch for GLOBAL_VAR / FEAT_GLOBAL_VAR feature.

  Handles cargo_table and basecost properties; returns a TODO stub for
  anything else.
  """
  if feature not in {"GLOBAL_VAR", "FEAT_GLOBAL_VAR"}:
    return None

  for name, value in props:
    if name == "cargo_table" and isinstance(value, (list, tuple)):
      return _build_cargotable_block(list(value))

  if any(name == "basecost" for name, _ in props):
    entry = _single_basecost_entry(item_id, props)
    if entry is not None:
      return format_basecost_block([entry])
    return f"// TODO: GLOBAL_VAR basecost (id={item_id}) has unsupported value or index"

  return f"// TODO: GLOBAL_VAR definition (id={item_id}) is not supported"
