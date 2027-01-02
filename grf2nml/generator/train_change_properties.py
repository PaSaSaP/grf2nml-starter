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
    return code_node.value.strip() == "extra_callback_info1_byte"
  if isinstance(code_node, ast.Name):
    return code_node.id == "extra_callback_info1_byte"
  if not (
    isinstance(code_node, ast.Call)
    and isinstance(code_node.func, ast.Name)
    and code_node.func.id == "getbits"
    and len(code_node.args) == 3
    and not code_node.keywords
    and isinstance(code_node.args[0], ast.Name)
    and code_node.args[0].id == "extra_callback_info1"
  ):
    return False
  return ast_integer(code_node.args[1]) == 0 and ast_integer(code_node.args[2]) == 8


def change_property_callback_name(prop_id: int | None, *, purchase: bool = False) -> str | None:
  if prop_id is None:
    return None
  base = TRAIN_CHANGE_PROPERTY_CALLBACKS.get(prop_id)
  if base is None:
    return None
  if purchase and prop_id == 0x14:
    return "purchase_cargo_capacity"
  return base
