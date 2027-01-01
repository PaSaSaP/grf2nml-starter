"""Documented callback return-code constants.

The mappings are derived exclusively from the local documentation in
``external_doc``.  Exact numeric return values are replaced by their named
constant when every callback associated with the switch agrees on the mapping.

Shared return-value sets (multiple callbacks share one mapping):

* ``location_check`` and ``tile_check`` (industry tiles, objects, stations)
  share ``_LOCATION_CODES`` — documented in
  ``external_doc/GRFSpecs/NML_LocationCheckResults.txt`` and
  ``external_doc/GRFSpecs/NML_IndustryTiles.txt``.
* ``random_prod_change`` and ``monthly_prod_change`` share
  ``_PRODUCTION_CHANGE_CODES`` — documented in
  ``external_doc/GRFSpecs/NML_Industries.txt``.
* ``anim_control``, ``construction_anim`` and ``watched_cargo_accepted``
  (houses) share ``_ANIM_CONTROL_CODES`` — documented in
  ``external_doc/GRFSpecs/NML_Houses.txt``.

Production change callbacks are the documented exception for flag bits: bit 7
suppresses the news message and bit 8 replaces it with a custom message read
from register 0x100.  Such values are formatted as the base production
constant plus ``bitmask(7)`` / ``bitmask(8)`` terms, with any other bits kept
as hexadecimal literals when a documented flag is present.  Values with only
unknown bits and no documented flag are left untouched.  Bit 7/8 have no
equivalent documented meaning in other callbacks, so this formatting is
restricted to switches associated exclusively with the production change
callbacks.

Other bitmask/flag/cost returns (for example ``every_32_days`` and
``refit_cost``), plain booleans, strings, cargo IDs and palette values are
intentionally not mapped.  The local documentation defines
``CB_RESULT_LOCATION_ALLOW`` as 0x400, not as 12.
"""

from __future__ import annotations

import ast
import re
from collections.abc import Collection

from ..cargotable import resolve_cargo_label

_LOCATION_CODES = {
  0x400: "CB_RESULT_LOCATION_ALLOW",
  0x401: "CB_RESULT_LOCATION_DISALLOW",
  0x402: "CB_RESULT_LOCATION_DISALLOW_ONLY_RAINFOREST",
  0x403: "CB_RESULT_LOCATION_DISALLOW_ONLY_DESERT",
  0x404: "CB_RESULT_LOCATION_DISALLOW_ONLY_ABOVE_SNOWLINE",
  0x405: "CB_RESULT_LOCATION_DISALLOW_ONLY_BELOW_SNOWLINE",
  0x406: "CB_RESULT_LOCATION_DISALLOW_NOT_ON_OPEN_SEA",
  0x407: "CB_RESULT_LOCATION_DISALLOW_NOT_ON_CANAL",
  0x408: "CB_RESULT_LOCATION_DISALLOW_NOT_ON_RIVER",
}

_PRODUCTION_CHANGE_CODES = {
  0x00: "CB_RESULT_IND_PROD_NO_CHANGE",
  0x01: "CB_RESULT_IND_PROD_HALF",
  0x02: "CB_RESULT_IND_PROD_DOUBLE",
  0x03: "CB_RESULT_IND_PROD_CLOSE",
  0x04: "CB_RESULT_IND_PROD_RANDOM",
  0x05: "CB_RESULT_IND_PROD_DIVIDE_BY_4",
  0x06: "CB_RESULT_IND_PROD_DIVIDE_BY_8",
  0x07: "CB_RESULT_IND_PROD_DIVIDE_BY_16",
  0x08: "CB_RESULT_IND_PROD_DIVIDE_BY_32",
  0x09: "CB_RESULT_IND_PROD_MULTIPLY_BY_4",
  0x0A: "CB_RESULT_IND_PROD_MULTIPLY_BY_8",
  0x0B: "CB_RESULT_IND_PROD_MULTIPLY_BY_16",
  0x0C: "CB_RESULT_IND_PROD_MULTIPLY_BY_32",
  0x0D: "CB_RESULT_IND_PROD_DECREMENT_BY_1",
  0x0E: "CB_RESULT_IND_PROD_INCREMENT_BY_1",
  0x0F: "CB_RESULT_IND_PROD_SET_BY_0x100",
}

_PRODUCTION_CALLBACK_NAMES = frozenset({"random_prod_change", "monthly_prod_change"})
_PRODUCTION_BASE_MASK = 0x0F
_PRODUCTION_FLAG_BITS = (7, 8)
_PRODUCTION_FLAG_MASK = sum(1 << bit for bit in _PRODUCTION_FLAG_BITS)
_PRODUCTION_KNOWN_MASK = _PRODUCTION_BASE_MASK | _PRODUCTION_FLAG_MASK
_PRODUCTION_RESULT_MAX = 0x7FFF
_PRODUCTION_CONSTANT_NAMES = {constant: code for code, constant in _PRODUCTION_CHANGE_CODES.items()}

_ANIM_CONTROL_CODES = {
  0xFD: "CB_RESULT_DO_NOTHING",
  0xFE: "CB_RESULT_START_ANIMATION",
  0xFF: "CB_RESULT_STOP_ANIMATION",
}

_COLOUR_CODES = {
  0: "COLOUR_DARK_BLUE",
  1: "COLOUR_PALE_GREEN",
  2: "COLOUR_PINK",
  3: "COLOUR_YELLOW",
  4: "COLOUR_RED",
  5: "COLOUR_LIGHT_BLUE",
  6: "COLOUR_GREEN",
  7: "COLOUR_DARK_GREEN",
  8: "COLOUR_BLUE",
  9: "COLOUR_CREAM",
  10: "COLOUR_MAUVE",
  11: "COLOUR_PURPLE",
  12: "COLOUR_ORANGE",
  13: "COLOUR_BROWN",
  14: "COLOUR_GREY",
  15: "COLOUR_WHITE",
  # Palette values (used by house colour callback)
  771: "PALETTE_TILE_RED_PULSATING",
  772: "PALETTE_SEL_TILE_RED",
  773: "PALETTE_SEL_TILE_BLUE",
  775: "PALETTE_IDENTITY",
  776: "PALETTE_CC_PALE_GREEN",
  777: "PALETTE_CC_PINK",
  778: "PALETTE_CC_YELLOW",
  779: "PALETTE_CC_RED",
  780: "PALETTE_CC_LIGHT_BLUE",
  781: "PALETTE_CC_GREEN",
  782: "PALETTE_CC_DARK_GREEN",
  783: "PALETTE_CC_BLUE",
  784: "PALETTE_CC_CREAM",
  785: "PALETTE_CC_MAUVE",
  786: "PALETTE_CC_PURPLE",
  787: "PALETTE_CC_ORANGE",
  788: "PALETTE_CC_BROWN",
  789: "PALETTE_CC_GREY",
  790: "PALETTE_CC_WHITE",
  791: "PALETTE_BARE_LAND",
  795: "PALETTE_STRUCT_BLUE",
  796: "PALETTE_STRUCT_BROWN",
  797: "PALETTE_STRUCT_WHITE",
  798: "PALETTE_STRUCT_RED",
  799: "PALETTE_STRUCT_GREEN",
  800: "PALETTE_STRUCT_CONCRETE",
  801: "PALETTE_STRUCT_YELLOW",
  802: "PALETTE_TRANSPARENT",
  803: "PALETTE_STRUCT_GREY",
  804: "PALETTE_CRASH",
  1438: "PALETTE_CHURCH_RED",
  1439: "PALETTE_CHURCH_CREAM",
}
_CALLBACK_RESULT_CODES_BASE: dict[str, dict[int, str]] = {
  "location_check": _LOCATION_CODES,
  "tile_check": _LOCATION_CODES,
  "construction_probability": {
    0x0000: "CB_RESULT_IND_NO_CONSTRUCTION",
    0x0100: "CB_RESULT_IND_PROBABILITY_FROM_PROPERTY",
  },
  "random_prod_change": _PRODUCTION_CHANGE_CODES,
  "monthly_prod_change": _PRODUCTION_CHANGE_CODES,
  "cargo_subtype_display": {
    0x400: "CB_RESULT_NO_TEXT",
    0x401: "CB_RESULT_IND_NO_TEXT_NO_AMOUNT",
  },
  "anim_control": _ANIM_CONTROL_CODES,
  "construction_anim": _ANIM_CONTROL_CODES,
  "watched_cargo_accepted": _ANIM_CONTROL_CODES,
  "anim_next_frame": {
    0xFE: "CB_RESULT_NEXT_FRAME",
    0xFF: "CB_RESULT_STOP_ANIMATION",
  },
  "foundations": {
    0x00: "CB_RESULT_NO_FOUNDATIONS",
    0x01: "CB_RESULT_FOUNDATIONS",
  },
  "autoslope": {
    0x00: "CB_RESULT_AUTOSLOPE",
    0x01: "CB_RESULT_NO_AUTOSLOPE",
  },
  "can_attach_wagon": {
    0x400: "CB_RESULT_ATTACH_ALLOW_IF_RAILTYPES",
    0x401: "CB_RESULT_ATTACH_ALLOW",
    0x402: "CB_RESULT_ATTACH_DISALLOW",
  },
  "articulated_part": {
    0x7FFF: "CB_RESULT_NO_MORE_ARTICULATED_PARTS",
    0x4000: "CB_RESULT_REVERSED_VEHICLE",
  },
  "sound_effect": {
    0x7EFF: "CB_RESULT_NO_SOUND",
  },
  "colour": _COLOUR_CODES,
  "company_colour1": _COLOUR_CODES,
  "company_colour2": _COLOUR_CODES,
  "founder_colour1": _COLOUR_CODES,
  "founder_colour2": _COLOUR_CODES,
  "cargo_subtype_text": {
    0x400: "CB_RESULT_NO_TEXT",
  },
  "start_stop": {
    0x400: "CB_RESULT_NO_TEXT",
  },
  "create_effect": {
    0x2000: "CB_RESULT_CREATE_EFFECT_CENTER",
    0x4000: "CB_RESULT_CREATE_EFFECT_NO_ROTATION",
  },
}

CALLBACK_RESULT_CODES = _CALLBACK_RESULT_CODES_BASE

_HEX_FORMAT_CALLBACK_NAMES = frozenset(
  {"cargo_amount_accept", "anim_control", "construction_anim", "watched_cargo_accepted"}
)
_HEX_FORMAT_WIDTH = 2
_HEX_FORMAT_MIN_VALUE = 1

# Callbacks whose return value is a cargo type (or 0xFF as list terminator).
# The returned cargo ID is interpreted as an index in the cargo translation
# table when one is available (GRF version >= 7 with CTT), so it is emitted
# as a direct NML cargo symbol ``return LABEL;`` rather than a raw number.
_CARGO_CALLBACK_NAMES = frozenset({"cargo_input", "cargo_output"})
_CARGO_TERMINATOR = 0xFF

# HOUSE cargo_production returns (cargo_type << 8) | amount, where cargo_type
# occupies bits 8-14 and amount bits 0-7.  The special value 0x20FF means
# "no more production" and must be recognized before decoding a regular pair.
_HOUSE_CARGO_PRODUCTION_CALLBACK_NAMES = frozenset({"cargo_production"})
_HOUSE_CARGO_PRODUCTION_NO_MORE = 0x20FF
_HOUSE_CARGO_PRODUCTION_SPECIAL_CODES = {
  _HOUSE_CARGO_PRODUCTION_NO_MORE: "CB_RESULT_HOUSE_NO_MORE_PRODUCTION",
}


_RETURN_STATEMENT = re.compile(r"return\s+(?P<expression>[^;]+);")


def _eval_numeric_node(
  node: ast.AST,
  name_values: dict[str, int] | None,
) -> int | None:
  if isinstance(node, ast.Constant):
    if isinstance(node.value, int) and not isinstance(node.value, bool):
      return node.value
    return None
  if isinstance(node, ast.Name):
    if name_values is None:
      return None
    return name_values.get(node.id)
  if isinstance(node, ast.BinOp):
    left = _eval_numeric_node(node.left, name_values)
    right = _eval_numeric_node(node.right, name_values)
    if left is None or right is None:
      return None
    if isinstance(node.op, ast.BitOr):
      return left | right
    if isinstance(node.op, ast.BitAnd):
      return left & right
    if isinstance(node.op, ast.BitXor):
      return left ^ right
    if isinstance(node.op, ast.Add):
      return left + right
    if isinstance(node.op, ast.Sub):
      return left - right
    if isinstance(node.op, ast.LShift):
      if right < 0 or right >= 64:
        return None
      return left << right
    return None
  if isinstance(node, ast.Call):
    if isinstance(node.func, ast.Name) and node.func.id == "bitmask" and not node.keywords and node.args:
      value = 0
      for argument in node.args:
        bit = _eval_numeric_node(argument, name_values)
        if bit is None or bit < 0 or bit >= 32:
          return None
        value |= 1 << bit
      return value
    return None
  if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
    operand = _eval_numeric_node(node.operand, name_values)
    if operand is None:
      return None
    return operand if isinstance(node.op, ast.UAdd) else -operand
  return None


def _eval_numeric_expression(
  expression: str,
  name_values: dict[str, int] | None = None,
) -> int | None:
  try:
    tree = ast.parse(expression, mode="eval")
  except SyntaxError:
    return None
  return _eval_numeric_node(tree.body, name_values)


def _is_production_only(callback_names: Collection[str] | None) -> bool:
  if not callback_names:
    return False
  return all(name in _PRODUCTION_CALLBACK_NAMES for name in callback_names)


def _format_production_return(
  value: int,
  callback_names: Collection[str] | None,
) -> str | None:
  if not _is_production_only(callback_names):
    return None
  if not 0 <= value <= _PRODUCTION_RESULT_MAX:
    return None
  base = value & _PRODUCTION_BASE_MASK
  constant = _PRODUCTION_CHANGE_CODES.get(base)
  if constant is None:
    return None
  unknown = value & ~_PRODUCTION_KNOWN_MASK
  if unknown and not (value & _PRODUCTION_FLAG_MASK):
    return None
  parts = [constant]
  for bit in _PRODUCTION_FLAG_BITS:
    if value & (1 << bit):
      parts.append(f"bitmask({bit})")
  for bit in range(15):
    if bit < 4 or bit in _PRODUCTION_FLAG_BITS:
      continue
    if unknown & (1 << bit):
      parts.append(f"0x{1 << bit:X}")
  return " | ".join(parts)


def callback_return_constant(
  value: int,
  callback_names: Collection[str] | None,
) -> str | None:
  """Return the shared NML constant for *value* in every callback context.

  Returns ``None`` when the value is not mapped by every callback or when
  the callbacks disagree.  This prevents replacing a value in a switch that
  is shared by callbacks with different meanings.
  """

  if not callback_names:
    return None
  mapping_dicts = [
    mapping for mapping in (CALLBACK_RESULT_CODES.get(name) for name in callback_names) if mapping is not None
  ]
  if len(mapping_dicts) != len(set(callback_names)):
    return None
  if any(value not in mapping for mapping in mapping_dicts):
    return None
  constants = {mapping[value] for mapping in mapping_dicts}
  if len(constants) != 1:
    return None
  return constants.pop()


def _format_hex_return(
  value: int,
  callback_names: Collection[str] | None,
) -> str | None:
  if not callback_names:
    return None
  if not all(name in _HEX_FORMAT_CALLBACK_NAMES for name in callback_names):
    return None
  if value < _HEX_FORMAT_MIN_VALUE:
    return None
  return f"0x{value:0{_HEX_FORMAT_WIDTH}X}"


def _format_cargo_return(
  value: int,
  callback_names: Collection[str] | None,
  cargo_labels: object,
) -> str | None:
  """Map a numeric cargo ID returned by cargo_input/cargo_output to a label.

  Returns ``return LABEL;`` when every associated callback is
  ``cargo_input`` or ``cargo_output``, the value is not the 0xFF terminator,
  and a cargo translation table provides a label for the ID.  Returns
  ``None`` when the mapping cannot be applied, leaving the numeric value.
  """
  if not callback_names:
    return None
  if not all(name in _CARGO_CALLBACK_NAMES for name in callback_names):
    return None
  if value == _CARGO_TERMINATOR:
    return None
  text, replaced = resolve_cargo_label(cargo_labels, value, quoted=False, fallback=f"0x{value:02X}")
  if not replaced:
    return None
  return f"return {text};"


def _format_house_cargo_production_return(
  value: int,
  callback_names: Collection[str] | None,
  cargo_labels: object,
) -> str | None:
  """Map a HOUSE cargo_production return value to cargo_type + amount.

  The return value is ``(cargo_type << 8) | amount``: cargo_type occupies
  bits 8-14 and amount bits 0-7.  The special value 0x20FF means "no more
  production" and is recognized before any regular pair is decoded.

  Returns ``return CB_RESULT_HOUSE_NO_MORE_PRODUCTION;`` for the special
  value, ``return (LABEL << 8) | amount;`` when the cargo type resolves to
  a NML cargo symbol, or ``None`` when the mapping cannot be applied.
  """
  if not callback_names:
    return None
  if not all(name in _HOUSE_CARGO_PRODUCTION_CALLBACK_NAMES for name in callback_names):
    return None
  if value in _HOUSE_CARGO_PRODUCTION_SPECIAL_CODES:
    return f"return {_HOUSE_CARGO_PRODUCTION_SPECIAL_CODES[value]};"
  cargo_type = (value >> 8) & 0x7F
  amount = value & 0xFF
  text, replaced = resolve_cargo_label(cargo_labels, cargo_type, quoted=False, fallback=None)
  if not replaced:
    return None
  return f"return ({text} << 8) | {amount};"


_VISUAL_EFFECT_CALLBACK_NAMES = frozenset({"visual_effect_and_powered", "effect_spawn_model_and_powered"})

_SPAWN_MODEL_NAMES = {
  0x40: "EFFECT_SPAWN_MODEL_NONE",
  0x41: "EFFECT_SPAWN_MODEL_STEAM",
  0x42: "EFFECT_SPAWN_MODEL_DIESEL",
  0x43: "EFFECT_SPAWN_MODEL_ELECTRIC",
}

_VISUAL_EFFECT_RANGES = (
  (0x00, 0x0F, "VISUAL_EFFECT_DEFAULT"),
  (0x10, 0x1F, "VISUAL_EFFECT_STEAM"),
  (0x20, 0x2F, "VISUAL_EFFECT_DIESEL"),
  (0x30, 0x3F, "VISUAL_EFFECT_ELECTRIC"),
  (0x40, 0x4F, "VISUAL_EFFECT_DISABLE"),
)


def _format_visual_effect_spawn_return(value: int) -> str | None:
  if value < 0 or value > 0xFF:
    return None
  model = _SPAWN_MODEL_NAMES.get(value & 0x7F)
  if model is None:
    return None
  powered = "" if (value & 0x80) else " | ENABLE_WAGON_POWER"
  return f"return {model}{powered};"


def _format_visual_effect_return(
  value: int,
  callback_names: Collection[str] | None,
) -> str | None:
  if not callback_names:
    return None
  if value < 0 or value > 0xFF:
    return None
  if "effect_spawn_model_and_powered" in callback_names:
    if "visual_effect_and_powered" in callback_names:
      return None
    return _format_visual_effect_spawn_return(value)
  if not all(name in _VISUAL_EFFECT_CALLBACK_NAMES for name in callback_names):
    return None
  powered = "DISABLE_WAGON_POWER" if (value & 0x80) else "ENABLE_WAGON_POWER"
  base = value & 0x7F
  effect_name = None
  for low, high, name in _VISUAL_EFFECT_RANGES:
    if low <= base <= high:
      effect_name = name
      break
  if effect_name is None:
    return None
  offset = (value & 0x0F) - 8
  return f"return visual_effect_and_powered({effect_name}, {offset}, {powered});"


def apply_callback_return_codes(
  return_value: str,
  callback_names: Collection[str] | None,
  cargo_labels: object = None,
) -> str:
  """Replace a numeric return with its named constant or production flags.

  A plain numeric literal is replaced by the constant shared by all associated
  callbacks.  For production change callbacks, documented bit 7/8 flags are
  split into ``bitmask(7)`` / ``bitmask(8)`` terms and any remaining bits
  are preserved as hexadecimal literals when a documented flag is present.
  Returns the input unchanged when the value is not a plain numeric
  expression or when the callback context does not determine a unique
  meaning.
  """

  if not callback_names:
    return return_value
  match = _RETURN_STATEMENT.fullmatch(return_value.strip())
  if match is None:
    return return_value
  expression = match.group("expression").strip()
  name_values = _PRODUCTION_CONSTANT_NAMES if _is_production_only(callback_names) else None
  value = _eval_numeric_expression(expression, name_values)
  if value is None:
    return return_value
  cargo_formatted = _format_cargo_return(value, callback_names, cargo_labels)
  if cargo_formatted is not None:
    return cargo_formatted
  house_cargo = _format_house_cargo_production_return(value, callback_names, cargo_labels)
  if house_cargo is not None:
    return house_cargo
  visual_effect = _format_visual_effect_return(value, callback_names)
  if visual_effect is not None:
    return visual_effect
  constant = callback_return_constant(value, callback_names)
  if constant is not None:
    return f"return {constant};"
  formatted = _format_production_return(value, callback_names)
  if formatted is not None:
    return f"return {formatted};"
  hex_formatted = _format_hex_return(value, callback_names)
  if hex_formatted is not None:
    return f"return {hex_formatted};"
  return return_value
