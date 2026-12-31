"""Generowanie konstrukcji Action3 (graphics / callback binding)."""

import ast
import logging
from typing import Mapping

from .ast_helpers import ast_integer
from .action3_entries import build_action3_entries
from .callback_results import apply_callback_return_codes
from .comments import normalize_feature_name, mark_generator_comments, generate_stub
from .constants import ACTION3_FEATURE_NAMES, CALLBACK_VARIABLE_CONSTANT_CONTEXTS
from .defines import build_house_slave_map, format_item_header
from ..cargotable import CargoTable, resolve_cargo_label
from .house_define import (
  DEFAULT_HOUSE_SIZES,
  _OLD_HOUSE_ADDITIONAL_TILES,
)
from .loader import ACTION3_CALLBACK_NAMES
from .references import (
  build_action2_maps,
  build_reference_maps,
  is_referenceable_node,
  resolve_action2_name,
  resolve_reference_name,
)
from ..project_logging import get_logger, Progress
from ..parser import Node, NodeArguments
from .node_args import Action3Args
from .inputs import Action3Inputs
from .node_context import MutationContext, ResolutionContext

from .action3_analysis import (
  action3_dispatcher,
  build_object_new_names,
  callback_name_for_feature,
  callback_name_resolution_diagnostic,
  collect_boundary_info,
  collect_contexts_by_node,
  collect_object_callback_names,
  collect_spritelayout_names,
  collect_switch_callback_contexts,
  collect_switch_callback_names,
  collect_switch_naming_diagnostics,
  code_from_node,
  extract_names_from_ast,
  extract_names_from_code,
  feature_abbreviation,
  is_current_callback_expression,
  iter_reference_edges,
  object_type_for_node,
  parse_eval,
  plan_callback_name_seeds,
  plan_variable_context_seeds,
  ranges_value_nodes,
  reference_targets_in_ast,
  reference_targets_in_text,
)

from .action3_house import (
  HouseGraphicsConflictError,
  build_house_graphics_data,
  build_house_master_block,
  _generate_house_action3,
)
from .action3_cargo import _generate_cargo_action3

logger = get_logger("action3")

_ACTION3_MAP_CARGO_FEATURES = frozenset(
  {
    "FEAT_TRAINS",
    "FEAT_ROADVEHS",
    "FEAT_SHIPS",
    "FEAT_AIRCRAFT",
  }
)
_ACTION3_MAP_CARGO_WAITING_FEATURES = frozenset(
  {
    "FEAT_STATIONS",
    "FEAT_ROADSTOPS",
  }
)
_ACTION3_MAP_PURCHASE_FEATURES = (
  _ACTION3_MAP_CARGO_FEATURES
  | _ACTION3_MAP_CARGO_WAITING_FEATURES
  | {
    "FEAT_HOUSES",
    "FEAT_INDUSTRIES",
    "FEAT_INDUSTRYTILES",
    "FEAT_AIRPORTS",
    "FEAT_OBJECTS",
  }
)


def action3_map_callback_name(
  feat_feature: str,
  cid: int,
  cargo_labels: CargoTable | Mapping[int, str] | None,
  *,
  fallback: str | None = None,
) -> str | None:
  if cid == 0xFF and feat_feature in _ACTION3_MAP_PURCHASE_FEATURES:
    return "purchase"
  if cid == 0xFE and feat_feature in _ACTION3_MAP_CARGO_WAITING_FEATURES:
    return f"0x{cid:02X}"
  if fallback is None:
    fallback = f"CARGO_0x{cid:02X}"
  if feat_feature in _ACTION3_MAP_CARGO_FEATURES and 0 <= cid <= 0xFE:
    return resolve_cargo_label(cargo_labels, cid, quoted=False, fallback=fallback)[0]
  if feat_feature in _ACTION3_MAP_CARGO_WAITING_FEATURES and 0 <= cid <= 0xFD:
    return resolve_cargo_label(cargo_labels, cid, quoted=False, fallback=fallback)[0]
  return None


def build_action3_map_entries(
  feat_feature: str,
  maps: ast.Dict,
  nodes_by_name: dict[str, Node],
  action2_by_ref_id: dict[int, list[str]],
  object_new_names: dict[str, str] | None,
  cargo_labels: CargoTable | Mapping[int, str] | None = None,
) -> list[tuple[str, str]]:
  entries: list[tuple[str, str]] = []
  for key_node, value_node in zip(maps.keys, maps.values):
    cid = ast_integer(key_node) if isinstance(key_node, ast.AST) else key_node
    if not isinstance(cid, int) or isinstance(cid, bool):
      key_text = ast.unparse(key_node) if isinstance(key_node, ast.AST) else repr(key_node)
      entries.append(
        (
          "__comment__",
          f"// TODO: Unsupported Action3 maps key {key_text}",
        )
      )
      continue
    callback_name = action3_map_callback_name(feat_feature, cid, cargo_labels)
    if callback_name is None:
      entries.append(
        (
          "__comment__",
          f"// TODO: Unsupported Action3 maps cid 0x{cid:02X} for {feat_feature}",
        )
      )
      continue
    if not isinstance(value_node, ast.AST):
      entries.append(
        (
          "__comment__",
          f"// TODO: Unsupported Action3 maps value for 0x{cid:02X}: {value_node!r}",
        )
      )
      continue
    if (
      isinstance(value_node, ast.Constant)
      and isinstance(value_node.value, int)
      and not isinstance(value_node.value, bool)
    ):
      entries.append(
        (
          "__comment__",
          f"// TODO: Action3 map 0x{cid:02X} uses numeric set ID; expected an Action2 reference",
        )
      )
      continue
    target = action3_target(value_node, nodes_by_name, action2_by_ref_id, object_new_names)
    if target.startswith("// TODO:"):
      entries.append(("__comment__", target))
      continue
    entries.append((callback_name, target))
  return entries


def _format_action3_map_entries(entries: list[tuple[str, str]]) -> list[str]:
  lines: list[str] = []
  for key, target in entries:
    if key == "__comment__":
      lines.append(f"        {target}")
    else:
      lines.append(f"        {key}: {target}")
  return lines


def action3_target(
  value: ast.AST,
  nodes_by_name: dict[str, Node],
  action2_by_ref_id: dict[int, list[str]],
  object_new_names: dict[str, str] | None = None,
) -> str:
  target_name = resolve_action2_name(value, nodes_by_name, action2_by_ref_id)
  if target_name is not None:
    if object_new_names and target_name in object_new_names:
      target_name = object_new_names[target_name]
    return f"{target_name};"

  if isinstance(value, ast.Name):
    return f"// TODO: Unresolved Action2 switch reference {value.id!r}"

  if isinstance(value, ast.Call) and isinstance(value.func, ast.Name):
    if value.func.id == "CB" and len(value.args) == 1:
      return f"return {ast.unparse(value.args[0])};"
    if value.func.id == "Ref" and len(value.args) == 1:
      return f"// TODO: Cannot resolve Action2 Ref({ast.unparse(value.args[0])}) to a unique Action2"
    return f"// TODO: Unsupported Action3 target {ast.unparse(value)}"

  if isinstance(value, ast.Constant) and isinstance(value.value, int):
    return f"return {value.value};"
  return f"// TODO: Unsupported Action3 target {ast.unparse(value)}"


def _generate_feature_action3(
  node: Node,
  args: Action3Args,
  feat_feature: str,
  dispatcher,
  nodes_by_name: dict[str, Node],
  action2_by_ref_id: dict[int, list[str]],
  declared_items: set[tuple[str, str]] | None = None,
  object_new_names: dict[str, str] | None = None,
  only_id: int | None = None,
  cargo_labels: CargoTable | Mapping[int, str] | None = None,
) -> str:
  ids = args.get("ids", [])
  if not isinstance(ids, (list, tuple)) or not ids:
    return f"/// TODO: {feat_feature} Action3 has no decodable IDs"

  entries = build_action3_entries(
    node,
    feat_feature,
    nodes_by_name,
    action2_by_ref_id,
    object_new_names,
    cargo_labels=cargo_labels,
    wagon_override=args.get("wagon_override") is True,
    dispatcher=dispatcher,
  )

  lines = []
  for item_id in ids:
    if not isinstance(item_id, int) or isinstance(item_id, bool):
      lines.append(f"// TODO: Cannot decode {feat_feature} item ID {item_id!r}")
      continue
    if only_id is not None and item_id != only_id:
      continue

    if feat_feature == "FEAT_INDUSTRYTILES":
      item_name = f"industry_tile_{item_id}"
    elif feat_feature == "FEAT_HOUSES":
      item_name = f"house_{item_id}"
    else:
      item_name = f"item_{item_id}"
    lines.extend(
      [
        format_item_header(feat_feature, item_name, item_id, declared_items),
        "    graphics {",
      ]
    )
    lines.extend(_format_action3_map_entries(entries))
    lines.extend(["    }", "}"])
  return mark_generator_comments("\n".join(lines))


def generate_action3_impl(inputs) -> str:
  node = inputs.node
  all_nodes = inputs.all_nodes
  declared_items = inputs.declared_items
  resolution = inputs.resolution
  mutation = inputs.mutation
  only_item_id = inputs.only_item_id

  action2_nodes_by_name = resolution.action2_nodes_by_name if resolution is not None else None
  action2_by_ref_id = resolution.action2_by_ref_id if resolution is not None else None
  object_new_names = resolution.object_new_names if resolution is not None else None
  cargo_labels = inputs.cargo_labels
  house_graphics_data = mutation.house_graphics_data if mutation is not None else None
  house_graphics_emitted = mutation.house_graphics_emitted if mutation is not None else None

  if action2_nodes_by_name is None or action2_by_ref_id is None:
    action2_nodes_by_name, action2_by_ref_id = build_action2_maps(all_nodes)
  nodes_by_name = action2_nodes_by_name

  feature_node = NodeArguments(node).raw.get("feature")
  if feature_node is None:
    return generate_stub(node)

  args: Action3Args = NodeArguments(node).normalized
  feat_feature = normalize_feature_name(args.get("feature", "UNKNOWN"))
  if feat_feature == "FEAT_HOUSES":
    if house_graphics_data is None:
      house_graphics_data = build_house_graphics_data(
        all_nodes,
        nodes_by_name,
        action2_by_ref_id,
        object_new_names,
      )
    slave_map, entries, master_sizes = house_graphics_data
    if house_graphics_emitted is None:
      house_graphics_emitted = set()
    return _generate_house_action3(
      args,
      declared_items,
      slave_map,
      entries,
      house_graphics_emitted,
      master_sizes,
    )
  if feat_feature == "FEAT_INDUSTRYTILES":
    dispatcher = action3_dispatcher(
      node,
      feat_feature,
      nodes_by_name,
    )
    return _generate_feature_action3(
      node,
      args,
      feat_feature,
      dispatcher,
      nodes_by_name,
      action2_by_ref_id,
      declared_items,
      object_new_names,
      only_id=only_item_id,
    )
  if feat_feature == "FEAT_CARGOS":
    return _generate_cargo_action3(
      node,
      args,
      feat_feature,
      nodes_by_name,
      action2_by_ref_id,
      declared_items,
      object_new_names,
      only_id=only_item_id,
    )
  if feat_feature not in ACTION3_FEATURE_NAMES.values():
    return generate_stub(node)

  dispatcher = action3_dispatcher(
    node,
    feat_feature,
    nodes_by_name,
  )
  if feat_feature != "FEAT_INDUSTRIES":
    return _generate_feature_action3(
      node,
      args,
      feat_feature,
      dispatcher,
      nodes_by_name,
      action2_by_ref_id,
      declared_items,
      object_new_names,
      only_id=only_item_id,
      cargo_labels=cargo_labels,
    )
  ids = args.get("ids", [])
  if not isinstance(ids, (list, tuple)) or not ids:
    return "/// TODO: Industry Action3 has no decodable IDs"
  lines = []
  default_node = NodeArguments(node).raw.get("default")
  if dispatcher is not None:
    dispatcher_name, callback_ranges, dispatcher_default = dispatcher

  for industry_id in ids:
    if not isinstance(industry_id, int) or isinstance(industry_id, bool):
      lines.append(f"// TODO: Cannot decode industry ID {industry_id!r}")
      continue
    if only_item_id is not None and industry_id != only_item_id:
      continue

    lines.extend(
      [
        "// This item maps callback bindings from the original Action3.",
        format_item_header(
          "FEAT_INDUSTRIES",
          f"industry_{industry_id}",
          industry_id,
          declared_items,
        ),
        "    graphics {",
      ]
    )
    if args.get("wagon_override") is True:
      lines.append("        // TODO: Industry wagon overrides are unsupported")
    if args.get("maps") not in ({}, None):
      lines.append("        // TODO: Industry Action3 maps are unsupported")

    if dispatcher is not None:
      lines.append(f"        // Callback entries expanded from Action2 dispatcher {dispatcher_name}.")
      for key_node, target_node in callback_ranges:
        callback_id = ast_integer(key_node)
        if callback_id is None:
          lines.append(f"        // TODO: Unsupported callback range {ast.unparse(key_node)}")
          continue
        callback_name = callback_name_for_feature(feat_feature, callback_id)
        if callback_name is None:
          lines.append(
            f"        // TODO: No unique NML callback name for industry callback ID 0x{callback_id:X}: "
            f"{callback_name_resolution_diagnostic(feat_feature, callback_id)}"
          )
          continue
        target = action3_target(
          target_node,
          nodes_by_name,
          action2_by_ref_id,
          object_new_names,
        )
        target = apply_callback_return_codes(target, {callback_name})
        lines.append(f"        {callback_name}: {target}")

      if dispatcher_default is not None:
        default_target = action3_target(
          dispatcher_default,
          nodes_by_name,
          action2_by_ref_id,
          object_new_names,
        )
        if feat_feature == "FEAT_INDUSTRIES" and not any(ast_integer(key_node) == 0 for key_node, _ in callback_ranges):
          lines.append(f"        produce_256_ticks: {default_target}")
        else:
          lines.append(f"        default: {default_target}")
    else:
      if default_node is not None:
        default_target = action3_target(
          default_node,
          nodes_by_name,
          action2_by_ref_id,
          object_new_names,
        )
        if default_target.startswith("// TODO:"):
          lines.append(f"        {default_target}")
        else:
          lines.append(f"        default: {default_target}")
      else:
        lines.append("        // TODO: Cannot resolve the Action3 callback dispatcher")
    lines.extend(["    }", "}"])

  return mark_generator_comments("\n".join(lines))


def generate_action3(
  node: Node,
  all_nodes: list[Node],
  declared_items: set[tuple[str, str]] | None = None,
  action2_nodes_by_name: dict[str, Node] | None = None,
  action2_by_ref_id: dict[int, list[str]] | None = None,
  object_new_names: dict[str, str] | None = None,
  house_graphics_data: tuple[
    dict[int, tuple[int, str]],
    dict[int, list[tuple[str, str]]],
  ]
  | None = None,
  house_graphics_emitted: set[int] | None = None,
  only_item_id: int | None = None,
  cargo_labels: CargoTable | Mapping[int, str] | None = None,
) -> str:
  from .inputs import Action3Inputs
  from .node_context import MutationContext, ResolutionContext

  resolution = ResolutionContext(
    action2_nodes_by_name=action2_nodes_by_name,
    action2_by_ref_id=action2_by_ref_id,
    object_new_names=object_new_names,
  )
  mutation = MutationContext(
    house_graphics_data=house_graphics_data,
    house_graphics_emitted=house_graphics_emitted,
  )
  inputs = Action3Inputs(
    node=node,
    all_nodes=all_nodes,
    declared_items=declared_items,
    resolution=resolution,
    mutation=mutation,
    only_item_id=only_item_id,
    cargo_labels=cargo_labels,
  )
  return generate_action3_impl(inputs)
