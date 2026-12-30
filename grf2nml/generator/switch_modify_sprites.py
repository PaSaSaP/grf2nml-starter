"""Shared ModifySprites mapping for Switch and RandomSwitch result fields.

The two action types use different serialized field layouts:

- Switch: result fields at 11, 21, 31, ...; the default is the final field.
- RandomSwitch: group fields at 7, 9, 11, 13, ...; there is no default.

Every entry is validated against the actual layout before it is applied.
``size=2`` replaces a field with ``param[num]``; ``size=0x82`` (130) means
size 2 with the add flag set and produces ``original + param[num]``.  Invalid
entries emit a TODO and do not shift the mapping of other entries.
"""

from __future__ import annotations

import ast
from dataclasses import dataclass
from typing import TypeAlias

ModifySpritesEntry: TypeAlias = dict[str, int]
RangeEntry: TypeAlias = tuple[str, str]

SWITCH_RESULT_FIRST_OFFSET = 11
SWITCH_RESULT_STRIDE = 10
RANDOM_SWITCH_RESULT_FIRST_OFFSET = 7
RANDOM_SWITCH_RESULT_STRIDE = 2
ADD_FLAG = 0x80
SUPPORTED_BASE_SIZE = 2


@dataclass(frozen=True)
class ResultLayout:
  """Serialized result-field layout for one switch action type."""

  name: str
  first_offset: int
  stride: int
  include_default: bool

  def offsets(self, values: list[str], default_value: str | None) -> list[int]:
    field_count = len(values) + (1 if self.include_default and default_value is not None else 0)
    return [self.first_offset + index * self.stride for index in range(field_count)]


SWITCH_LAYOUT = ResultLayout("Switch", SWITCH_RESULT_FIRST_OFFSET, SWITCH_RESULT_STRIDE, True)
RANDOM_SWITCH_LAYOUT = ResultLayout(
  "RandomSwitch",
  RANDOM_SWITCH_RESULT_FIRST_OFFSET,
  RANDOM_SWITCH_RESULT_STRIDE,
  False,
)


def _is_int(value: object) -> bool:
  return isinstance(value, int) and not isinstance(value, bool)


def _size_parts(modification: ModifySpritesEntry) -> tuple[int, bool] | None:
  size = modification.get("size")
  if not _is_int(size) or not 0 <= size <= 0xFF:
    return None
  base_size = size & 0x7F
  add = bool(size & ADD_FLAG)
  if base_size != SUPPORTED_BASE_SIZE:
    return None
  return base_size, add


def _param_ref(modification: ModifySpritesEntry) -> str | None:
  num = modification.get("num")
  if not _is_int(num) or _size_parts(modification) is None:
    return None
  return f"param[0x{num:02X}]"


def _strip_return(value: str) -> str:
  stripped = value.strip()
  if stripped.startswith("return ") and stripped.endswith(";"):
    return stripped[len("return ") : -1].strip()
  return stripped


def _is_numeric_node(node: ast.AST) -> bool:
  if isinstance(node, ast.Constant):
    return isinstance(node.value, (int, float)) and not isinstance(node.value, bool)
  if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
    return _is_numeric_node(node.operand)
  if isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Add, ast.Sub, ast.Mult, ast.Div)):
    return _is_numeric_node(node.left) and _is_numeric_node(node.right)
  return False


def _is_numeric_expression(expression: str) -> bool:
  try:
    parsed = ast.parse(expression, mode="eval").body
  except SyntaxError:
    return False
  return _is_numeric_node(parsed)


def _apply_to_value(value: str, modification: ModifySpritesEntry) -> str:
  num = modification.get("num")
  if not _is_int(num) or _size_parts(modification) is None:
    return value
  _, add = _size_parts(modification)
  param = f"param[0x{num:02X}]"
  if add:
    original = _strip_return(value)
    if _is_numeric_expression(original):
      return f"{original} + {param};"
    return value
  return f"{param};"


def _modification_problem(
  modification: ModifySpritesEntry,
  offsets: list[int],
  layout_name: str,
) -> str | None:
  num = modification.get("num")
  size = modification.get("size")
  offset = modification.get("offset")
  problems: list[str] = []
  if not _is_int(num):
    problems.append("invalid num")
  if _size_parts(modification) is None:
    problems.append(f"size must be 2 or 0x82 (got {size!r})")
  if not _is_int(offset) or offset not in offsets:
    problems.append(f"offset {offset!r} does not match a {layout_name} result field")
  if not problems:
    return None
  return "; ".join(problems)


def _apply_modifications(
  entries: list[RangeEntry],
  modifications: list[ModifySpritesEntry] | None,
  *,
  layout: ResultLayout,
  default_value: str | None,
) -> tuple[list[RangeEntry], str | None, list[str]]:
  values = [value for _, value in entries]
  if not modifications:
    return list(entries), default_value, []

  offsets = layout.offsets(values, default_value)
  offset_to_index = {offset: index for index, offset in enumerate(offsets)}
  result_values = list(values)
  result_default = default_value
  notes: list[str] = []

  for modification in modifications:
    problem = _modification_problem(modification, offsets, layout.name)
    if problem is not None:
      valid = ", ".join(str(offset) for offset in offsets)
      notes.append(
        f"// TODO: ModifySprites entry not applied for {layout.name}: {problem}. Valid result offsets: {valid}."
      )
      continue

    index = offset_to_index[modification["offset"]]
    if index == len(result_values) and layout.include_default and default_value is not None:
      result_default = _apply_to_value(result_default, modification)
    else:
      result_values[index] = _apply_to_value(result_values[index], modification)

  return list(zip((key for key, _ in entries), result_values)), result_default, notes


def apply_switch_modifications(
  entries: list[RangeEntry],
  modifications: list[ModifySpritesEntry] | None,
  default_value: str | None,
) -> tuple[list[RangeEntry], str | None, list[str]]:
  """Apply Switch-offset mappings, including the optional default field."""
  return _apply_modifications(
    entries,
    modifications,
    layout=SWITCH_LAYOUT,
    default_value=default_value,
  )


def apply_random_switch_modifications(
  entries: list[RangeEntry],
  modifications: list[ModifySpritesEntry] | None,
) -> tuple[list[RangeEntry], str | None, list[str]]:
  """Apply RandomSwitch group-offset mappings (no default field)."""
  return _apply_modifications(
    entries,
    modifications,
    layout=RANDOM_SWITCH_LAYOUT,
    default_value=None,
  )


def apply_modifications_to_entries(
  entries: list[RangeEntry],
  modifications: list[ModifySpritesEntry] | None,
  default_value: str | None,
  *,
  include_default: bool = True,
) -> tuple[list[RangeEntry], str | None, list[str]]:
  """Backward-compatible wrapper; ``include_default=False`` uses RandomSwitch layout."""
  if include_default:
    return apply_switch_modifications(entries, modifications, default_value)
  return apply_random_switch_modifications(entries, modifications)
