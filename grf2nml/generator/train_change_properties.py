"""TRAIN change-vehicle-properties (callback 0x36) helpers.

A direct target of an Action3 callback range with id 0x36 may be a
subdispatcher whose ``code`` is ``getbits(extra_callback_info1, 0, 8)``.
Its range keys are Action0 property numbers; each maps to an NML callback
name. This module holds the shared recognition + mapping logic used by both
entry generation and context collection.
"""

import ast

from .ast_helpers import ast_integer

TRAIN_CHANGE_PROPERTY_CALLBACKS: dict[int, str] = {
  0x07: "loading_speed",
  0x09: "speed",
  0x0B: "power",
  0x0D: "running_cost_factor",
  0x14: "cargo_capacity",
  0x16: "weight",
  0x17: "cost_factor",
  0x1F: "tractive_effort_coefficient",
  0x21: "length",
  0x25: "bitmask_vehicle_info",
  0x2B: "cargo_age_period",
  0x2E: "curve_speed_mod",
}


def is_change_properties_subdispatcher(code_node: ast.AST | None) -> bool:
  if code_node is None:
    return False
  if isinstance(code_node, ast.Module):
    if not code_node.body or not isinstance(code_node.body[-1], ast.Expr):
      return False
    code_node = code_node.body[-1].value
  if isinstance(code_node, ast.Constant) and isinstance(code_node.value, str):
    text = code_node.value.strip()
    if text == "extra_callback_info1_byte":
      return True
    try:
      parsed = ast.parse(text, mode="eval").body
    except SyntaxError:
      return False
    code_node = parsed
  try:
    text = ast.unparse(code_node)
  except (ValueError, TypeError):
    return False
  normalized = "".join(text.split())
  return normalized in {
    "extra_callback_info1_byte",
    "getbits(extra_callback_info1,0,8)",
  }


def change_property_callback_name(prop_id: int | None, *, purchase: bool = False) -> str | None:
  if prop_id is None:
    return None
  base = TRAIN_CHANGE_PROPERTY_CALLBACKS.get(prop_id)
  if base is None:
    return None
  if purchase and prop_id == 0x14:
    return "purchase_cargo_capacity"
  return base
