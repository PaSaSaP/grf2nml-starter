"""AST-based formatting helpers for Switch expressions."""

from __future__ import annotations

import ast
import copy

from ..cargotable import CargoTable
from .expression_context import global_constant_name
from .expression_stores import _GROUND_SPRITE_FAMILIES, _SLOPE_OFFSET_TO_NAME
from .expression_utils import format_store_value
from .switch_expression_serializer import serialize_switch_expression


def format_ground_sprite(value: int) -> str | None:
  for base, name in _GROUND_SPRITE_FAMILIES.items():
    offset = value - base
    if 0 <= offset <= 18:
      slope_name = _SLOPE_OFFSET_TO_NAME.get(offset)
      if slope_name is None:
        return name
      return f"{name} + slope_to_sprite_offset({slope_name})"
  return None


def format_contextual_constant(
  value: int,
  context: str | None,
  fallback: str | None = None,
) -> str:
  if context == "ground_sprite":
    formatted = format_ground_sprite(value)
    if formatted is not None:
      return formatted
  name = global_constant_name(value, context)
  if name is not None:
    return name
  return fallback if fallback is not None else str(value)


def direct_store_call(expression: ast.AST) -> ast.Call | None:
  if (
    isinstance(expression, ast.Call)
    and isinstance(expression.func, ast.Name)
    and expression.func.id in {"STORE_TEMP", "STORE_PERM"}
    and len(expression.args) == 2
    and not expression.keywords
  ):
    return expression
  return None


def contains_assign_call(node: ast.AST) -> bool:
  if (
    isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in ("_assign_temp", "_assign_perm")
  ):
    return True
  return any(contains_assign_call(child) for child in ast.iter_child_nodes(node))


def contains_conditional_assignment(node: ast.AST) -> bool:
  if isinstance(node, ast.IfExp):
    if contains_assign_call(node.body) or contains_assign_call(node.orelse):
      return True
    return contains_conditional_assignment(node.test)
  if isinstance(node, ast.BoolOp):
    values = node.values
    if any(contains_assign_call(value) for value in values[1:]):
      return True
    return contains_conditional_assignment(values[0])
  if isinstance(node, ast.Compare) and len(node.comparators) > 1:
    if any(contains_assign_call(comparator) for comparator in node.comparators[1:]):
      return True
    return contains_conditional_assignment(node.left) or contains_conditional_assignment(node.comparators[0])
  if isinstance(node, (ast.Lambda, ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)):
    return contains_assign_call(node)
  return any(contains_conditional_assignment(child) for child in ast.iter_child_nodes(node))


def original_expression_todo(original_code: str) -> str:
  """Build the TODO comment carrying the original switch expression."""
  return "// TODO: Original expression (transformed below, semantics preserved):\n" + "\n".join(
    "// " + line for line in original_code.split("\n")
  )


def _switch_unsupported_todo(reason: str, original_code: str) -> str:
  detail = reason.removeprefix("invalid switch code: ")
  return (
    "// TODO: Switch code cannot be represented by the AST boundary; "
    f"reason: {detail}\n"
    "// Original expression (not emitted):\n" + "\n".join("// " + line for line in (original_code.splitlines() or [""]))
  )


def format_switch_expression_ast(
  code_ast: ast.AST,
  feat_feature: str = "",
  switch_ranges: list[tuple[int, int]] | None = None,
  default_range_exists: bool = False,
  allow_persistent_storage: bool = True,
  callback_variable_contexts: dict[str, str] | None = None,
  cargo_labels: CargoTable | dict[int, str] | None = None,
  variable_feature: str | None = None,
  variable_index: dict[tuple[str, int], list[tuple[str, dict[str, object]]]] | None = None,
  action2_tables: dict[str, dict[str, dict[str, object]]] | None = None,
  format_store_condition: bool = False,
  acceptance_cargo_ids: list[int] | None = None,
  production_cargo_ids: list[int] | None = None,
  original_code: str | None = None,
  source_code_for_literals: str | None = None,
) -> tuple[str, str | None]:
  """Format a switch expression already represented as an AST.

  All expression decisions and rewrites operate on a copy of the AST. Source
  text is normalized only as a literal-spelling sidecar; it is never parsed.
  """
  if not isinstance(code_ast, ast.AST):
    return "0", "// TODO: Cannot convert non-AST switch expression"

  allow_persistent_storage = allow_persistent_storage and feat_feature != "TOWN"
  source_code = source_code_for_literals if source_code_for_literals is not None else original_code
  module = code_ast if isinstance(code_ast, ast.Module) else ast.Module(body=[ast.Expr(value=code_ast)], type_ignores=[])
  try:
    from .switch_code import prepare_switch_code_for_parse
    from .switch_expression_ast import prepare_switch_expression_ast
    from .switch_stores import (
      _extract_var_placeholders_from_ast,
      build_switch_expression_from_ast,
    )

    source = prepare_switch_code_for_parse(source_code) if source_code is not None else None
    transformed_ast, name_replacements = prepare_switch_expression_ast(
      module,
      source=source,
      feature=feat_feature,
      variable_feature=variable_feature or feat_feature,
      switch_ranges=switch_ranges,
      default_range_exists=default_range_exists,
      allow_persistent_storage=allow_persistent_storage,
      cargo_labels=cargo_labels,
      action2_tables=action2_tables,
      variable_index=variable_index,
      callback_variable_contexts=callback_variable_contexts,
      acceptance_cargo_ids=acceptance_cargo_ids,
      production_cargo_ids=production_cargo_ids,
    )
    if not isinstance(transformed_ast, ast.Module):
      transformed_ast = ast.Module(
        body=[ast.Expr(value=transformed_ast)],
        type_ignores=[],
      )
    built, reason = build_switch_expression_from_ast(
      transformed_ast,
      variable_feature or feat_feature,
      switch_ranges,
      default_range_exists,
      allow_persistent_storage,
      cargo_labels,
      action2_tables,
      original_code or source_code or "",
      source,
    )
    if built is None:
      if reason == "no_store":
        transformed_ast, var_replacements, var_error = _extract_var_placeholders_from_ast(
          transformed_ast,
          source,
          variable_feature or feat_feature,
          switch_ranges,
          default_range_exists,
          allow_persistent_storage,
          cargo_labels,
          action2_tables,
        )
        if var_error is not None:
          return "0", _switch_unsupported_todo(var_error, original_code or source_code or "")
        expression_ast = transformed_ast
      else:
        if reason == "conditional assignment":
          from .switch_stores import _conditional_todo

          return "0", _conditional_todo(original_code or source_code or "")
        return "0", _switch_unsupported_todo(
          reason or "unsupported switch expression",
          original_code or source_code or "",
        )
    else:
      expression_ast = copy.deepcopy(built.expression)
      var_replacements = built.var_replacements
      todo_comment = built.todo_comment

    name_replacements.update(var_replacements)

    if format_store_condition:
      reserved_names = {
        node.id
        for node in ast.walk(expression_ast)
        if isinstance(node, ast.Name)
      }
      reserved_names.update(
        node.value
        for node in ast.walk(expression_ast)
        if isinstance(node, ast.Constant) and isinstance(node.value, str)
      )
      for store in (node for node in ast.walk(expression_ast) if direct_store_call(node) is not None):
        call = direct_store_call(store)
        if call is None:
          continue
        try:
          value = ast.literal_eval(call.args[0])
        except (TypeError, ValueError, SyntaxError):
          continue
        if not isinstance(value, int) or isinstance(value, bool):
          continue
        name = f"__DECOMP_STORE_VALUE_{len(name_replacements)}__"
        while name in reserved_names or (source is not None and name in source):
          name = f"_{name}"
        reserved_names.add(name)
        name_replacements[name] = format_store_value(value)
        replacement = ast.Name(id=name, ctx=ast.Load())
        ast.copy_location(replacement, call.args[0])
        call.args[0] = replacement
      ast.fix_missing_locations(expression_ast)

    serialized = serialize_switch_expression(
      expression_ast,
      source or "",
      name_replacements=name_replacements,
    )
    return serialized, todo_comment if built is not None else None
  except (ValueError, TypeError) as exc:
    return "0", _switch_unsupported_todo(str(exc), original_code or source_code or "")
