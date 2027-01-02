"""TRAIN purchase subdispatcher expansion into graphics entries."""

from __future__ import annotations

import ast
from collections.abc import Callable, Mapping

from ..parser import Node, NodeArguments
from .action3_analysis import is_current_callback_expression
from .ast_helpers import ast_integer
from .callback_resolver import CallbackCandidate
from .loader import CALLBACK_RESOLVER
from .train_change_properties import is_change_properties_subdispatcher


def _target_switch_name(
  value: ast.AST,
  nodes_by_name: Mapping[str, Node],
  action2_by_ref_id: Mapping[int, list[str]],
  object_new_names: Mapping[str, str] | None,
) -> str | None:
  if isinstance(value, ast.Name):
    if value.id in nodes_by_name:
      return value.id
    if object_new_names is not None:
      for original, generated in object_new_names.items():
        if generated == value.id and original in nodes_by_name:
          return original
  if (
    isinstance(value, ast.Call) and isinstance(value.func, ast.Name) and value.func.id == "Ref" and len(value.args) == 1
  ):
    ref_id = ast_integer(value.args[0])
    if ref_id is None:
      return None
    matches = action2_by_ref_id.get(ref_id, [])
    if len(matches) == 1 and matches[0] in nodes_by_name:
      return matches[0]
  return None


def _target_text(
  value: ast.AST,
  nodes_by_name: Mapping[str, Node],
  action2_by_ref_id: Mapping[int, list[str]],
  object_new_names: Mapping[str, str] | None,
) -> str:
  from .action3 import action3_target

  return action3_target(value, dict(nodes_by_name), dict(action2_by_ref_id), object_new_names)


def _graphics_entry(
  key: str,
  target: str,
  context: str,
) -> tuple[str, str]:
  if target.startswith("// TODO:"):
    return ("__comment__", target)
  return (key, target)


def _purchase_candidate_name(candidate: CallbackCandidate) -> str | None:
  if isinstance(candidate.purchase, str):
    return candidate.purchase
  if candidate.purchase in (None, 0, 1, 2):
    return candidate.nml_name
  return None


def resolve_train_purchase_callback_name(callback_id: int) -> str | None:
  """Resolve a TRAIN callback id to its purchase-context NML name."""
  candidates = CALLBACK_RESOLVER.candidates("FEAT_TRAINS", callback_id)
  if not candidates:
    return None

  named = [candidate for candidate in candidates if isinstance(candidate.purchase, str)]
  if len(named) == 1:
    return _purchase_candidate_name(named[0])
  if len({candidate.purchase for candidate in named}) == 1:
    return _purchase_candidate_name(named[0])

  purchase_only = [candidate for candidate in candidates if candidate.purchase == 2]
  if len(purchase_only) == 1:
    return _purchase_candidate_name(purchase_only[0])

  if len(candidates) == 1:
    return _purchase_candidate_name(candidates[0])
  return None


def resolve_train_purchase_property_name(property_id: int) -> str | None:
  """Resolve a TRAIN 0x36 property id to its purchase-context NML name."""
  candidates = CALLBACK_RESOLVER.candidates("FEAT_TRAINS", 0x36)
  if not candidates:
    return None

  matching = [candidate for candidate in candidates if candidate.var10 == property_id]
  if not matching:
    return None

  named = [candidate for candidate in matching if isinstance(candidate.purchase, str)]
  if len(named) == 1:
    return _purchase_candidate_name(named[0])

  purchase_only = [candidate for candidate in matching if candidate.purchase == 2]
  if len(purchase_only) == 1:
    return _purchase_candidate_name(purchase_only[0])

  general = [candidate for candidate in matching if candidate.purchase in (None, 0, 1)]
  if len(general) == 1:
    return _purchase_candidate_name(general[0])

  if len(matching) == 1:
    return _purchase_candidate_name(matching[0])
  return None


def _expand_change_properties_subdispatcher(
  switch_name: str,
  switch_node: Node,
  nodes_by_name: Mapping[str, Node],
  action2_by_ref_id: Mapping[int, list[str]],
  object_new_names: Mapping[str, str] | None,
  active_switches: frozenset[str],
  seen_keys: set[str],
  target_resolver: Callable[
    [ast.AST, Mapping[str, Node], Mapping[int, list[str]], Mapping[str, str] | None],
    str,
  ],
) -> list[tuple[str, str]]:
  if switch_name in active_switches:
    return [
      (
        "__comment__",
        f"// TODO: Cyclic change-properties subdispatcher {switch_name}",
      )
    ]
  args = NodeArguments(switch_node).raw
  if not is_change_properties_subdispatcher(args.get("code")):
    return []

  ranges = args.get("ranges")
  if not isinstance(ranges, ast.Dict):
    return [
      (
        "__comment__",
        f"// TODO: Unsupported change-properties dispatcher {switch_name} without ranges",
      )
    ]

  active = active_switches | {switch_name}
  entries: list[tuple[str, str]] = []
  for key_node, value_node in zip(ranges.keys, ranges.values):
    property_id = ast_integer(key_node)
    if property_id is None:
      entries.append(
        (
          "__comment__",
          f"// TODO: Unsupported change-properties key {ast.unparse(key_node) if isinstance(key_node, ast.AST) else repr(key_node)} in {switch_name}",
        )
      )
      continue
    callback_name = resolve_train_purchase_property_name(property_id)
    if callback_name is None:
      entries.append(
        (
          "__comment__",
          f"// TODO: Unsupported TRAIN purchase property 0x{property_id:02X} in {switch_name}",
        )
      )
      continue

    nested_name = _target_switch_name(value_node, nodes_by_name, action2_by_ref_id, object_new_names)
    if nested_name is not None:
      nested_node = nodes_by_name[nested_name]
      if is_change_properties_subdispatcher(NodeArguments(nested_node).raw.get("code")):
        entries.extend(
          _expand_change_properties_subdispatcher(
            nested_name,
            nested_node,
            nodes_by_name,
            action2_by_ref_id,
            object_new_names,
            active,
            seen_keys,
            target_resolver,
          )
        )
        continue

    target = target_resolver(value_node, nodes_by_name, action2_by_ref_id, object_new_names)
    if callback_name in seen_keys:
      entries.append(
        (
          "__comment__",
          f"/// NOTICE: Skipping duplicate graphics entry {callback_name}; already emitted.",
        )
      )
      continue
    seen_keys.add(callback_name)
    entries.append(_graphics_entry(callback_name, target, f"0x36 property 0x{property_id:02X}"))

  default_node = args.get("default")
  if default_node is not None:
    nested_name = _target_switch_name(default_node, nodes_by_name, action2_by_ref_id, object_new_names)
    if nested_name is not None:
      nested_node = nodes_by_name[nested_name]
      if is_change_properties_subdispatcher(NodeArguments(nested_node).raw.get("code")):
        entries.extend(
          _expand_change_properties_subdispatcher(
            nested_name,
            nested_node,
            nodes_by_name,
            action2_by_ref_id,
            object_new_names,
            active,
            seen_keys,
            target_resolver,
          )
        )
    entries.append(
      (
        "__comment__",
        f"/// NOTICE: Skipping default branch in purchase change-properties dispatcher {switch_name}; no purchase-specific property mapping is emitted.",
      )
    )
  return entries


def _expand_purchase_switch(
  switch_name: str,
  switch_node: Node,
  nodes_by_name: Mapping[str, Node],
  action2_by_ref_id: Mapping[int, list[str]],
  object_new_names: Mapping[str, str] | None,
  active_switches: frozenset[str],
  seen_keys: set[str],
  target_resolver: Callable[
    [ast.AST, Mapping[str, Node], Mapping[int, list[str]], Mapping[str, str] | None],
    str,
  ],
) -> list[tuple[str, str]] | None:
  if switch_name in active_switches:
    return [
      (
        "__comment__",
        f"// TODO: Cyclic purchase subdispatcher {switch_name}",
      )
    ]
  if switch_node.kind != "Switch":
    return None

  args = NodeArguments(switch_node).raw
  raw_code = args.get("code")
  code_arg = raw_code.value if isinstance(raw_code, ast.Constant) and isinstance(raw_code.value, str) else raw_code
  if not (is_current_callback_expression(code_arg) or is_change_properties_subdispatcher(raw_code)):
    return None

  ranges = args.get("ranges")
  if not isinstance(ranges, ast.Dict):
    return [
      (
        "__comment__",
        f"// TODO: Unsupported purchase dispatcher {switch_name} without ranges",
      )
    ]

  active = active_switches | {switch_name}
  entries: list[tuple[str, str]] = []
  entries.append(
    (
      "__comment__",
      f"/// Callback entries expanded from purchase subdispatcher {switch_name}.",
    )
  )
  for key_node, target_node in zip(ranges.keys, ranges.values):
    callback_id = ast_integer(key_node)
    if callback_id is None:
      entries.append(
        (
          "__comment__",
          f"// TODO: Unsupported purchase key {ast.unparse(key_node) if isinstance(key_node, ast.AST) else repr(key_node)} in {switch_name}",
        )
      )
      continue

    if callback_id == 0:
      target = target_resolver(target_node, nodes_by_name, action2_by_ref_id, object_new_names)
      if "purchase" in seen_keys:
        entries.append(
          (
            "__comment__",
            "/// NOTICE: Skipping duplicate graphics entry purchase; already emitted.",
          )
        )
      else:
        seen_keys.add("purchase")
        entries.append(_graphics_entry("purchase", target, f"purchase branch 0 in {switch_name}"))
      continue

    if callback_id == 0x36:
      nested_name = _target_switch_name(target_node, nodes_by_name, action2_by_ref_id, object_new_names)
      if nested_name is not None:
        nested_node = nodes_by_name[nested_name]
        if is_change_properties_subdispatcher(NodeArguments(nested_node).raw.get("code")):
          entries.extend(
            _expand_change_properties_subdispatcher(
              nested_name,
              nested_node,
              nodes_by_name,
              action2_by_ref_id,
              object_new_names,
              active,
              seen_keys,
              target_resolver,
            )
          )
          continue
      entries.append(
        (
          "__comment__",
          f"// TODO: Unsupported 0x36 target in purchase dispatcher {switch_name}",
        )
      )
      continue

    callback_name = resolve_train_purchase_callback_name(callback_id)
    if callback_name is None:
      entries.append(
        (
          "__comment__",
          f"// TODO: No unique TRAIN purchase callback name for 0x{callback_id:02X} in {switch_name}",
        )
      )
      continue
    target = target_resolver(target_node, nodes_by_name, action2_by_ref_id, object_new_names)
    if callback_name in seen_keys:
      entries.append(
        (
          "__comment__",
          f"/// NOTICE: Skipping duplicate graphics entry {callback_name}; already emitted.",
        )
      )
    else:
      seen_keys.add(callback_name)
      entries.append(_graphics_entry(callback_name, target, f"purchase callback 0x{callback_id:02X}"))

  default_node = args.get("default")
  if default_node is not None:
    default_switch_name = _target_switch_name(default_node, nodes_by_name, action2_by_ref_id, object_new_names)
    if default_switch_name is not None:
      target = target_resolver(default_node, nodes_by_name, action2_by_ref_id, object_new_names)
      default_name = target.removesuffix(";")
      entries.append(
        (
          "__comment__",
          f"/// NOTICE: Skipping purchase default pointing to {default_name}; handled by graphics default.",
        )
      )
    else:
      target = target_resolver(default_node, nodes_by_name, action2_by_ref_id, object_new_names)
      entries.append(
        (
          "__comment__",
          f"// TODO: Unsupported purchase default in {switch_name}: {target}",
        )
      )
  return entries


def expand_train_purchase_entries(
  entries: list[tuple[str, str]],
  nodes_by_name: Mapping[str, Node],
  action2_by_ref_id: Mapping[int, list[str]],
  object_new_names: Mapping[str, str] | None,
) -> list[tuple[str, str]]:
  """Expand TRAIN purchase switch entries, replacing each purchase entry."""
  from .action3 import action3_target

  def target_resolver(
    value: ast.AST,
    node_map: Mapping[str, Node],
    ref_map: Mapping[int, list[str]],
    names: Mapping[str, str] | None,
  ) -> str:
    return action3_target(value, dict(node_map), dict(ref_map), names)

  seen_keys = {key for key, _ in entries if key != "__comment__" and key != "purchase"}
  expanded: list[tuple[str, str]] = []
  for key, target in entries:
    if key != "purchase":
      expanded.append((key, target))
      continue
    target_name = target.removesuffix(";")
    switch_node = nodes_by_name.get(target_name)
    if switch_node is None and object_new_names is not None:
      for original, generated in object_new_names.items():
        if generated == target_name and original in nodes_by_name:
          switch_node = nodes_by_name[original]
          break
    if switch_node is None:
      for original in sorted(nodes_by_name, key=len, reverse=True):
        if target_name.endswith(original):
          switch_node = nodes_by_name[original]
          break
    if switch_node is None:
      expanded.append((key, target))
      continue
    expanded_result = _expand_purchase_switch(
      target_name,
      switch_node,
      nodes_by_name,
      action2_by_ref_id,
      object_new_names,
      frozenset(),
      seen_keys,
      target_resolver,
    )
    if expanded_result is None:
      expanded.append((key, target))
    else:
      expanded.extend(expanded_result)
  return expanded
