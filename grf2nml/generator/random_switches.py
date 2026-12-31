"""Generowanie bloków random_switch dla NML."""

import ast
import re

from ..parser import Node, NodeArguments
from .node_args import RandomSwitchArgs
from .callback_results import apply_callback_return_codes
from .callback_resolver import SwitchCallbackContext
from .loader import CALLBACK_RESOLVER
from .comments import normalize_feature_name
from .expressions import format_switch_expression
from .references import resolve_action2_name
from .switches import switch_return_value
from .switch_modify_sprites import apply_random_switch_modifications
from .variable_sizes import resolve_size_override_set


def _format_random_switch_var(
  value: ast.AST,
  feat_feature: str,
  action2_tables=None,
  variable_index=None,
) -> str | None:
  """Format a var() group expression using the switch's own scope."""

  formatted, todo = format_switch_expression(
    ast.unparse(value),
    feat_feature,
    variable_index=variable_index,
    action2_tables=action2_tables,
  )
  if todo is not None:
    return None
  if re.search(r"\bvar\s*\[", formatted):
    return None
  return formatted


def _is_var_expression(value: object) -> bool:
  return (isinstance(value, ast.Call) and isinstance(value.func, ast.Name) and value.func.id == "var") or (
    isinstance(value, ast.Subscript) and isinstance(value.value, ast.Name) and value.value.id == "var"
  )


def _random_switch_return_value(
  value: object,
  nodes_by_name: dict[str, Node] | None = None,
  action2_by_ref_id: dict[int, list[str]] | None = None,
  feat_feature: str | None = None,
  action2_tables=None,
  variable_index=None,
  object_new_names: dict[str, str] | None = None,
  callback_names: frozenset[str] | None = None,
  cargo_labels=None,
) -> str:
  """Format a random_switch group using the shared switch value mechanism.

  ``var`` expressions use the random switch's own scope/size context.  Every
  other value is delegated to ``_switch_return_value``, the same formatter
  used by regular switches.  In particular ``CB(x)`` is unwrapped to ``x``:
  random_switch branches return values, they do not call callbacks.
  """
  if value is None:
    return "// TODO: Cannot decode random switch group: None"
  if isinstance(value, ast.List):
    return f"// TODO: Cannot decode list group: {ast.unparse(value)}"
  if _is_var_expression(value):
    formatted = _format_random_switch_var(
      value,
      feat_feature or "",
      action2_tables=action2_tables,
      variable_index=variable_index,
    )
    if formatted is not None:
      return f"return {formatted};"
    return f"// TODO: Cannot decode random switch group: {ast.unparse(value)}"
  return_value = switch_return_value(
    value,
    nodes_by_name=nodes_by_name,
    action2_by_ref_id=action2_by_ref_id,
    object_new_names=object_new_names,
  )
  if callback_names:
    return_value = apply_callback_return_codes(return_value, callback_names, cargo_labels)
  return return_value


def generate_random_switch(
  node: Node,
  nodes_by_name: dict[str, Node] | None = None,
  action2_by_ref_id: dict[int, list[str]] | None = None,
  size_config=None,
  switch_callback_names: dict[str, SwitchCallbackContext] | None = None,
  object_new_names: dict[str, str] | None = None,
  modify_sprites: list[dict[str, int]] | None = None,
) -> str:
  size_overrides = resolve_size_override_set(size_config)
  action2_tables = size_overrides.action2_tables if size_overrides is not None else None
  variable_index = size_overrides.variable_index if size_overrides is not None else None
  node_arguments = NodeArguments(node)
  args_node = node_arguments.raw
  args: RandomSwitchArgs = node_arguments.normalized

  feat_feature = normalize_feature_name(args.get("feature", "UNKNOWN"))

  scope_value = args.get("scope", "self")
  if isinstance(scope_value, str):
    scope = "PARENT" if scope_value.lower() == "parent" else "SELF"
  else:
    scope = "SELF"

  original_switch_name = node.name or f"random_switch_{feat_feature.lower()}_{node.line}"
  switch_name = (
    object_new_names.get(original_switch_name, original_switch_name) if object_new_names else original_switch_name
  )

  triggers = args.get("triggers", 0)
  cmp_all = args.get("cmp_all", False)

  trigger_expr = ""
  if isinstance(triggers, int) and triggers != 0:
    if cmp_all:
      trigger_expr = f", bitmask(TRIGGER_ALL_NEEDED, 0x{triggers:X})"
    else:
      trigger_expr = f", bitmask(0x{triggers:X})"

  groups_node = args_node.get("groups")
  group_entries: list[tuple[str, str]] = []
  _raw_ctx = switch_callback_names.get(node.name) if switch_callback_names and node.name else None
  callback_names = None
  if _raw_ctx is not None:
    _resolved = {u.resolved_name(CALLBACK_RESOLVER) for u in _raw_ctx.usages}
    _resolved.discard(None)
    if _resolved and None not in _resolved:
      callback_names = frozenset(_resolved)
  if isinstance(groups_node, ast.List):
    for elt in groups_node.elts:
      return_value = _random_switch_return_value(
        elt,
        nodes_by_name,
        action2_by_ref_id,
        feat_feature=feat_feature,
        action2_tables=action2_tables,
        variable_index=variable_index,
        object_new_names=object_new_names,
        callback_names=callback_names,
      )
      group_entries.append(("1", return_value))

  todo_notes: list[str] = []
  if modify_sprites:
    entries = [(str(index), value) for index, (_, value) in enumerate(group_entries)]
    modified_entries, _, todo_notes = apply_random_switch_modifications(
      entries,
      modify_sprites,
    )
    group_entries = [(probability, value) for (probability, _), (_, value) in zip(group_entries, modified_entries)]

  lines = [f"random_switch({feat_feature}, {scope}, {switch_name}{trigger_expr}) {{"]
  for note in todo_notes:
    lines.append(f"    {note}")

  for prob, return_value in group_entries:
    lines.append(f"    {prob}: {return_value}")

  lines.append("}")
  return "\n".join(lines)
