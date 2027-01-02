"""Deprecated textual fallback for Switch.code store extraction.

The AST store path in :mod:`grf2nml.generator.switch_stores` is authoritative.
This module keeps the older text-based helpers for compatibility and diagnostics.
New code should use :func:`grf2nml.generator.expression_format.format_switch_expression_ast`
or the public ``format_switch_expression`` API instead.
"""

from __future__ import annotations

import re
import warnings
from collections import defaultdict

from .ast_helpers import format_register_address
from ..cargotable import CargoTable
from .expression_format import (
  extract_nested_register_assignments_ast,
  extract_var_placeholders,
  finalize_expression,
  format_switch_store_condition,
  normalize_temp_perm_addresses,
  original_expression_todo,
  prepare_expression,
  simplify_nml_expression,
)


_DEPRECATION_MESSAGE = (
  "split_and_build_stores/extract_nested_stores are deprecated textual fallback "
  "helpers; use the AST store path or format_switch_expression_ast instead."
)
_COUNTER_KEYS = (
  "extract_nested_stores_calls",
  "split_and_build_stores_calls",
  "text_fallback_calls",
  "text_fallback_unsupported",
  "equivalence_checks",
  "equivalence_mismatches",
)
_COUNTERS: dict[str, int] = defaultdict(int)


def _record(name: str) -> None:
  _COUNTERS[name] += 1


def _deprecated(kind: str) -> None:
  _record(f"{kind}_calls")
  warnings.warn(_DEPRECATION_MESSAGE, DeprecationWarning, stacklevel=3)


def get_fallback_stats() -> dict[str, int]:
  """Return diagnostic counters for the textual fallback helpers."""
  return {key: _COUNTERS.get(key, 0) for key in _COUNTER_KEYS}


def reset_fallback_stats() -> None:
  """Reset all fallback diagnostic counters."""
  _COUNTERS.clear()


def record_equivalence(equivalent: bool) -> None:
  """Record an AST-versus-text equivalence check."""
  _record("equivalence_checks")
  if not equivalent:
    _record("equivalence_mismatches")


def _extract_nested_stores_impl(
  expression: str,
  var_placeholders: dict[str, str],
  original_code: str,
) -> tuple[str, list[tuple[str, str, str]], str | None, bool]:
  nested_stores: list[tuple[str, str, str]] = []
  expression, nested_stores, was_transformed, unsupported = extract_nested_register_assignments_ast(
    expression, var_placeholders
  )

  todo_comment: str | None = None
  if was_transformed:
    todo_comment = original_expression_todo(original_code)
  elif unsupported:
    todo_lines = original_code.split("\n")
    todo_comment = (
      "// TODO: Nested TEMP/PERM assignments inside conditional "
      "(if/else) or short-circuit expressions cannot be extracted "
      "safely; review the expression below:\n" + "\n".join("// " + line for line in todo_lines)
    )
    return original_code, nested_stores, todo_comment, True

  return expression, nested_stores, todo_comment, False


def _split_and_build_stores_impl(
  expression: str,
  nested_stores: list[tuple[str, str, str]],
  var_placeholders: dict[str, str],
  format_store_condition: bool,
  todo_comment: str | None,
) -> tuple[str, str | None] | None:
  assignment_split: list[str] = []
  depth = 0
  start = 0
  index = 0
  while index < len(expression):
    char = expression[index]
    if char in "([":
      depth += 1
    elif char in ")]":
      depth -= 1
    elif char == "=" and depth == 0:
      before = expression[index - 1] if index > 0 else ""
      after = expression[index + 1] if index + 1 < len(expression) else ""
      if before in "=!<>" or after in "=<>!":
        index += 1
        continue
      assignment_split.append(expression[start:index].strip())
      start = index + 1
      index += 1
      continue
    index += 1
  if start > 0:
    assignment_split.append(expression[start:].strip())
  if len(assignment_split) <= 1:
    return None

  value = assignment_split[-1].strip()
  targets = assignment_split[:-1]
  stores = list(nested_stores)
  for target in targets:
    target_match = re.search(r"(TEMP|PERM)\[([^\]]+)\]\s*$", target)
    if not target_match:
      continue
    storage, address = target_match.groups()
    raw_address = address.strip()
    address = format_register_address(address)
    value_expression = re.sub(
      r"\b(TEMP|PERM)\[([^\]]+)\]",
      lambda match: f"LOAD_{match.group(1)}({format_register_address(match.group(2))})",
      value,
    )
    for placeholder, formatted in var_placeholders.items():
      value_expression = value_expression.replace(placeholder, formatted)
    value_expression = re.sub(r"\s+", " ", value_expression).strip()
    value_expression = simplify_nml_expression(value_expression)
    function = f"STORE_{storage}"
    stores.append((function, value_expression, raw_address, address))

  if stores:
    if len(stores) == 1 and not nested_stores:
      function, value_expression, raw_address, address = stores[0]
      formatted = f"{function}({value_expression}, {address})"
    else:
      formatted = (
        "["
        + ", ".join(f"{function}({value_expression}, {address})" for function, value_expression, _, address in stores)
        + "]"
      )
    if format_store_condition:
      formatted = format_switch_store_condition(formatted)
    return normalize_temp_perm_addresses(formatted), todo_comment

  return None


def extract_nested_stores(
  expression: str,
  var_placeholders: dict[str, str],
  original_code: str,
) -> tuple[str, list[tuple[str, str, str]], str | None, bool]:
  """Extract nested TEMP/PERM stores from text.

  .. deprecated::
      Textual fallback only. The AST store path is authoritative.
  """
  _deprecated("extract_nested_stores")
  return _extract_nested_stores_impl(expression, var_placeholders, original_code)


def split_and_build_stores(
  expression: str,
  nested_stores: list[tuple[str, str, str]],
  var_placeholders: dict[str, str],
  format_store_condition: bool,
  todo_comment: str | None,
) -> tuple[str, str | None] | None:
  """Split text assignments and build STORE_TEMP/STORE_PERM instructions.

  .. deprecated::
      Textual fallback only. The AST store path is authoritative.
  """
  _deprecated("split_and_build_stores")
  return _split_and_build_stores_impl(
    expression,
    nested_stores,
    var_placeholders,
    format_store_condition,
    todo_comment,
  )


def format_text_fallback(
  expression: str,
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
) -> tuple[str, str | None]:
  """Run the deprecated text pipeline explicitly for diagnostics/tests.

  Production code should not call this; it exists to exercise the legacy
  fallback and keep AST/text equivalence observable through the counters.
  """
  _record("text_fallback_calls")
  prepared = prepare_expression(
    expression,
    feat_feature,
    switch_ranges,
    default_range_exists,
    allow_persistent_storage,
    callback_variable_contexts,
    cargo_labels,
    variable_feature,
    variable_index,
    action2_tables,
    format_store_condition,
    acceptance_cargo_ids,
    production_cargo_ids,
  )
  if prepared[0] == "final":
    return prepared[1], prepared[2]

  (_, expression, lookup_feature, table, allow_persistent_storage, original_code) = prepared
  has_temp_perm_access = re.search(r"\b(?:TEMP|PERM)\s*\[", expression) is not None
  if "/*" in expression and not has_temp_perm_access:
    expression, var_placeholders = extract_var_placeholders(
      expression,
      lookup_feature,
      switch_ranges,
      default_range_exists,
      allow_persistent_storage,
      table,
      action2_tables,
    )
    return finalize_expression(expression, [], var_placeholders, format_store_condition, None)

  expression, var_placeholders = extract_var_placeholders(
    expression,
    lookup_feature,
    switch_ranges,
    default_range_exists,
    allow_persistent_storage,
    table,
    action2_tables,
  )
  expression, nested_stores, todo_comment, unsupported = _extract_nested_stores_impl(
    expression, var_placeholders, original_code
  )
  if unsupported:
    _record("text_fallback_unsupported")
    return original_code, todo_comment

  built = _split_and_build_stores_impl(
    expression,
    nested_stores,
    var_placeholders,
    format_store_condition,
    todo_comment,
  )
  if built is None:
    return finalize_expression(expression, nested_stores, var_placeholders, format_store_condition, todo_comment)

  formatted, todo_comment = built
  return finalize_expression(formatted, nested_stores, var_placeholders, format_store_condition, todo_comment)
