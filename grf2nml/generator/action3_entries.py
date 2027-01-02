"""Shared Action3 graphics-entry builder.

Extracted from ``action3.py`` so that both ``_generate_feature_action3``
and ``_build_per_id_entries`` share a single implementation of the maps /
dispatcher / default emission logic.
"""

import ast
from collections.abc import Mapping

from ..cargotable import CargoTable
from ..parser import Node, NodeArguments
from .action3_analysis import (
  action3_dispatcher,
  callback_name_for_feature,
  callback_name_resolution_diagnostic,
  resolve_train_visual_effect_name,
)
from .ast_helpers import ast_integer
from .train_change_properties import (
  is_change_properties_subdispatcher,
  change_property_callback_name,
)
from .train_purchase_expansion import expand_train_purchase_entries
from .switch_code import switch_code_expression_ast
from .callback_results import apply_callback_return_codes


def build_action3_entries(
  node: Node,
  feat_feature: str,
  nodes_by_name: dict[str, Node],
  action2_by_ref_id: dict[int, list[str]],
  object_new_names: dict[str, str] | None = None,
  cargo_labels: CargoTable | Mapping[int, str] | None = None,
  wagon_override: bool = False,
  dispatcher: tuple[
    str,
    list[tuple[ast.AST, ast.AST]],
    ast.AST | None,
  ]
  | None = None,
) -> list[tuple[str, str]]:
  """Build the canonical list of Action3 graphics entries for one node.

  Returns ordered ``(callback, target)`` pairs, where ``callback`` may be
  ``"__comment__"`` for TODO/comment entries. Both ``_generate_feature_action3``
  and ``_build_per_id_entries`` consume this list, formatting it according
  to their own conventions.
  """
  from .action3 import action3_target, build_action3_map_entries

  if dispatcher is None:
    dispatcher = action3_dispatcher(node, feat_feature, nodes_by_name)

  entries: list[tuple[str, str]] = []

  if wagon_override:
    entries.append(
      (
        "__comment__",
        f"// TODO: {feat_feature} wagon overrides are unsupported",
      )
    )

  raw_maps = NodeArguments(node).raw.get("maps")
  if isinstance(raw_maps, ast.Dict):
    entries.extend(
      build_action3_map_entries(
        feat_feature,
        raw_maps,
        nodes_by_name,
        action2_by_ref_id,
        object_new_names,
        cargo_labels,
      )
    )

  if dispatcher is None:
    default_node = NodeArguments(node).raw.get("default")
    if default_node is None:
      entries.append(
        (
          "__comment__",
          f"// TODO: {feat_feature} Action3 has no default target",
        )
      )
    else:
      default_target = action3_target(
        default_node,
        nodes_by_name,
        action2_by_ref_id,
        object_new_names,
      )
      if default_target.startswith("// TODO:"):
        entries.append(("__comment__", default_target))
      elif feat_feature == "FEAT_INDUSTRIES":
        entries.append(("produce_256_ticks", default_target))
      else:
        entries.append(("default", default_target))
  else:
    dispatcher_name, callback_ranges, dispatcher_default = dispatcher
    entries.append(
      (
        "__comment__",
        f"/// Callback entries expanded from Action2 dispatcher {dispatcher_name}.",
      )
    )
    for key_node, target_node in callback_ranges:
      callback_id = ast_integer(key_node)
      if callback_id is None:
        entries.append(
          (
            "__comment__",
            f"// TODO: Unsupported callback range {ast.unparse(key_node)}",
          )
        )
        continue

      # TRAIN change vehicle properties (0x36): direct target may be a
      # subdispatcher keyed by getbits(extra_callback_info1, 0, 8).
      if feat_feature == "FEAT_TRAINS" and callback_id == 0x36:
        master_names = set()
        for kn, _ in callback_ranges:
          other_id = ast_integer(kn)
          if other_id is None or other_id == 0x36:
            continue
          if feat_feature == "FEAT_TRAINS" and other_id == 0x10:
            master_names.add("visual_effect_and_powered")
            master_names.add("effect_spawn_model_and_powered")
            continue
          nm = None
          nm = callback_name_for_feature(feat_feature, other_id)
          if nm is not None:
            master_names.add(nm)
        switch_node = None
        if isinstance(target_node, ast.Name) and target_node.id in nodes_by_name:
          switch_node = nodes_by_name[target_node.id]
        code_node = None
        ranges_node = None
        if switch_node is not None:
          code_node = switch_code_expression_ast(switch_node)
          ranges_node = NodeArguments(switch_node).raw.get("ranges")
        if is_change_properties_subdispatcher(code_node) and isinstance(ranges_node, ast.Dict):
          for k, v in zip(ranges_node.keys, ranges_node.values):
            prop_id = ast_integer(k)
            cb_name = change_property_callback_name(prop_id)
            if cb_name is None:
              entries.append(("__comment__", f"// TODO: Unsupported property {prop_id} for callback 0x36"))
              continue
            if cb_name in master_names:
              target_id = v.id if isinstance(v, ast.Name) else ast.unparse(v)
              entries.append(
                (
                  "__comment__",
                  f"/// NOTICE: Duplicate callback {cb_name} from 0x36 property dispatcher targeting {target_id}; master dispatcher entry takes precedence.",
                )
              )
              continue
            tgt = action3_target(v, nodes_by_name, action2_by_ref_id, object_new_names)
            entries.append((cb_name, tgt))
          continue
        # fall through to default TODO handling

      # TRAIN visual effect callback (0x10): choose the NML property name with
      # the existing CallbackResolver, based on whether create_effect (0x160)
      # is defined for the same dispatcher.
      if feat_feature == "FEAT_TRAINS" and callback_id == 0x10:
        callback_name = resolve_train_visual_effect_name(callback_ranges)
        if callback_name is None:
          entries.append(
            (
              "__comment__",
              (
                f"// TODO: No unique NML callback name for {feat_feature} callback ID 0x{callback_id:X}: "
                f"{callback_name_resolution_diagnostic(feat_feature, callback_id)}"
              ),
            )
          )
          continue
        callback_target = action3_target(
          target_node,
          nodes_by_name,
          action2_by_ref_id,
          object_new_names,
        )
        entries.append((callback_name, callback_target))
        continue

      callback_name = callback_name_for_feature(feat_feature, callback_id)
      if callback_name is None:
        entries.append(
          (
            "__comment__",
            (
              f"// TODO: No unique NML callback name for {feat_feature} callback ID 0x{callback_id:X}: "
              f"{callback_name_resolution_diagnostic(feat_feature, callback_id)}"
            ),
          )
        )
        continue
      target = action3_target(
        target_node,
        nodes_by_name,
        action2_by_ref_id,
        object_new_names,
      )
      target = apply_callback_return_codes(target, {callback_name})
      entries.append((callback_name, target))

    if dispatcher_default is not None:
      item_default = action3_target(
        dispatcher_default,
        nodes_by_name,
        action2_by_ref_id,
        object_new_names,
      )
      if feat_feature == "FEAT_INDUSTRIES" and not any(ast_integer(key_node) == 0 for key_node, _ in callback_ranges):
        entries.append(("produce_256_ticks", item_default))
      else:
        entries.append(("default", item_default))

  if feat_feature == "FEAT_TRAINS":
    entries = expand_train_purchase_entries(
      entries,
      nodes_by_name,
      action2_by_ref_id,
      object_new_names,
    )

  return entries
