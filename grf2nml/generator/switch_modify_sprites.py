"""Shared ModifySprites mapping for Switch and RandomSwitch result fields.

The two action types use different serialized field layouts:

- Switch: code at 6, result fields at 11, 21, 31, ...; the default is the
  final field.
- RandomSwitch: group fields at 7, 9, 11, 13, ...; there is no default and
  no code field.

Every entry is validated against the actual layout before it is applied.
``size=2`` replaces a field with ``param[num]``; ``size=0x82`` (130) means
size 2 with the add flag set and produces ``original + param[num]``.  A
Switch code entry at offset 6 accepts sizes 1-4 (or the add-flag variants)
and extracts ``param[num]`` or ``getbits(param[num], 0, width)``.  Invalid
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
SWITCH_CODE_OFFSET = 6
CODE_BASE_SIZES = (1, 2, 3, 4)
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


def _code_size_parts(modification: ModifySpritesEntry) -> tuple[int, bool] | None:
  size = modification.get("size")
  if not _is_int(size) or not 0 <= size <= 0xFF:
    return None
  base_size = size & 0x7F
  add = bool(size & ADD_FLAG)
  if base_size not in CODE_BASE_SIZES:
    return None
  return base_size, add


def _code_field_expression(modification: ModifySpritesEntry) -> str | None:
  num = modification.get("num")
  parts = _code_size_parts(modification)
  if not _is_int(num) or parts is None:
    return None
  base_size, _ = parts
  param = f"param[0x{num:02X}]"
  if base_size == 4:
    return param
  return f"getbits({param}, 0, {base_size * 8})"


def _code_modification_problem(modification: ModifySpritesEntry) -> str | None:
  num = modification.get("num")
  size = modification.get("size")
  offset = modification.get("offset")
  problems: list[str] = []
  if not _is_int(num):
    problems.append("invalid num")
  if _code_size_parts(modification) is None:
    problems.append(f"size must be 1-4 or 0x81-0x84 (got {size!r})")
  if not _is_int(offset) or offset != SWITCH_CODE_OFFSET:
    problems.append(f"offset {offset!r} does not match a Switch code field")
  if not problems:
    return None
  return "; ".join(problems)


def _apply_code_modification(
  code: str,
  modification: ModifySpritesEntry,
  *,
  previous_was_replacement: bool,
) -> tuple[str | None, str | None]:
  problem = _code_modification_problem(modification)
  if problem is not None:
    return None, problem
  expression = _code_field_expression(modification)
  if expression is None:
    return None, "invalid code modification"
  _, add = _code_size_parts(modification)
  if add and not previous_was_replacement and not _is_addable_code_expression(code):
    return None, "cannot add parameter to non-numeric Switch code"
  if add:
    return f"{code} + {expression}", None
  return expression, None


def apply_code_modifications(
  code: str,
  modifications: list[ModifySpritesEntry] | None,
) -> tuple[str, list[str]]:
  """Apply Switch offset-6 code modifications before result-field processing."""
  current = code
  notes: list[str] = []
  previous_was_replacement = False
  for modification in modifications or []:
    if modification.get("offset") != SWITCH_CODE_OFFSET:
      continue
    replacement, problem = _apply_code_modification(
      current,
      modification,
      previous_was_replacement=previous_was_replacement,
    )
    if problem is not None:
      notes.append(
        f"// TODO: ModifySprites entry not applied for Switch code: {problem}. Valid code offset: {SWITCH_CODE_OFFSET}."
      )
      continue
    current = replacement
    previous_was_replacement = True
  return current, notes


def _single_code_expression(module: ast.Module | None) -> ast.expr | None:
  if module is None or len(module.body) != 1 or not isinstance(module.body[0], ast.Expr):
    return None
  return module.body[0].value


def _is_addable_code_ast(module: ast.Module | None) -> bool:
  expression = _single_code_expression(module)
  return expression is not None and not (isinstance(expression, ast.Constant) and isinstance(expression.value, str))


def apply_code_modifications_ast(
  module: ast.Module | None,
  modifications: list[ModifySpritesEntry] | None,
  original_code: str,
) -> tuple[ast.Module | None, list[str], bool, str]:
  """Apply Switch code field replacements directly to its AST."""
  current = ast.Module(body=list(module.body), type_ignores=list(module.type_ignores)) if module is not None else None
  current_source = original_code
  notes: list[str] = []
  previous_was_replacement = False
  changed = False

  for modification in modifications or []:
    if modification.get("offset") != SWITCH_CODE_OFFSET:
      continue
    problem = _code_modification_problem(modification)
    expression_text = _code_field_expression(modification)
    if problem is not None or expression_text is None:
      notes.append(
        "// TODO: ModifySprites entry not applied for Switch code: "
        f"{problem or 'invalid code modification'}. Valid code offset: {SWITCH_CODE_OFFSET}."
      )
      continue

    expression = ast.parse(expression_text, mode="eval").body
    _, add = _code_size_parts(modification)
    if add and not previous_was_replacement and not _is_addable_code_ast(current):
      notes.append(
        "// TODO: ModifySprites entry not applied for Switch code: "
        f"cannot add parameter to non-numeric Switch code. Valid code offset: {SWITCH_CODE_OFFSET}."
      )
      continue

    if add:
      current_expression = _single_code_expression(current)
      if current_expression is None:
        notes.append(
          "// TODO: ModifySprites entry not applied for Switch code: "
          f"cannot add parameter to non-numeric Switch code. Valid code offset: {SWITCH_CODE_OFFSET}."
        )
        continue
      replacement = ast.BinOp(left=current_expression, op=ast.Add(), right=expression)
      ast.copy_location(replacement, current_expression)
      current = ast.Module(body=[ast.Expr(value=replacement)], type_ignores=[])
      current_source = f"{current_source} + {expression_text}"
    else:
      current = ast.Module(body=[ast.Expr(value=expression)], type_ignores=[])
      current_source = expression_text
    ast.fix_missing_locations(current)
    previous_was_replacement = True
    changed = True

  return current, notes, changed, current_source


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


def _is_addable_code_expression(expression: str) -> bool:
  try:
    parsed = ast.parse(expression, mode="eval").body
  except SyntaxError:
    return False
  return not (isinstance(parsed, ast.Constant) and isinstance(parsed.value, str))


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


def apply_switch_result_modifications(
  entries: list[RangeEntry],
  modifications: list[ModifySpritesEntry] | None,
  default_value: str | None,
) -> tuple[list[RangeEntry], str | None, list[str]]:
  """Apply Switch result offsets, excluding the offset-6 code field."""
  result_modifications = [
    modification for modification in modifications or [] if modification.get("offset") != SWITCH_CODE_OFFSET
  ]
  return _apply_modifications(
    entries,
    result_modifications,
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
