"""Generowanie konstrukcji Action3 (graphics / callback binding)."""

import ast
import logging
import re
from typing import Mapping

from .ast_helpers import _ast_integer
from .callback_results import apply_callback_return_codes
from .comments import _feature, _mark_generator_comments, generate_stub
from .constants import ACTION3_FEATURE_NAMES, CALLBACK_VARIABLE_CONSTANT_CONTEXTS
from .defines import _build_house_slave_map, _format_item_header
from ..cargotable import CargoTable, format_cargo_label, resolve_cargo_label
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
  _action3_dispatcher,
  _build_object_new_names,
  _callback_name_for_feature,
  _callback_name_resolution_diagnostic,
  _collect_boundary_info,
  _collect_contexts_by_node,
  _collect_object_callback_names,
  _collect_spritelayout_names,
  _collect_switch_callback_contexts,
  _collect_switch_callback_names,
  _collect_switch_naming_diagnostics,
  _code_from_node,
  _extract_names_from_ast,
  _extract_names_from_code,
  _feature_abbreviation,
  _is_current_callback_expression,
  _iter_reference_edges,
  _object_type_for_node,
  _parse_eval,
  _plan_callback_name_seeds,
  _plan_variable_context_seeds,
  _ranges_value_nodes,
  _reference_targets_in_ast,
  _reference_targets_in_text,
)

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


def _action3_map_callback_name(
  feature: str,
  cid: int,
  cargo_labels: CargoTable | Mapping[int, str] | None,
) -> str | None:
  if cid == 0xFF and feature in _ACTION3_MAP_PURCHASE_FEATURES:
    return "purchase"
  if cid == 0xFE and feature in _ACTION3_MAP_CARGO_WAITING_FEATURES:
    return f"0x{cid:02X}"
  if feature in _ACTION3_MAP_CARGO_FEATURES and 0 <= cid <= 0xFE:
    return format_cargo_label(cid, cargo_labels)
  if feature in _ACTION3_MAP_CARGO_WAITING_FEATURES and 0 <= cid <= 0xFD:
    return format_cargo_label(cid, cargo_labels)
  return None


def _map_switch_context_name(
  feature: str,
  cid: int,
  cargo_labels: CargoTable | Mapping[int, str] | None,
) -> str | None:
  if cid == 0xFF and feature in _ACTION3_MAP_PURCHASE_FEATURES:
    return "purchase"
  if cid == 0xFE and feature in _ACTION3_MAP_CARGO_WAITING_FEATURES:
    return f"0x{cid:02X}"
  if feature in _ACTION3_MAP_CARGO_FEATURES and 0 <= cid <= 0xFE:
    label = resolve_cargo_label(cargo_labels, cid, quoted=False, fallback=None)
    if label[0] is not None:
      return label[0]
    return f"cargo_{cid:02X}"
  if feature in _ACTION3_MAP_CARGO_WAITING_FEATURES and 0 <= cid <= 0xFD:
    label = resolve_cargo_label(cargo_labels, cid, quoted=False, fallback=None)
    if label[0] is not None:
      return label[0]
    return f"cargo_{cid:02X}"
  return None


def _build_action3_map_entries(
  feature: str,
  maps: ast.Dict,
  nodes_by_name: dict[str, Node],
  action2_by_ref_id: dict[int, list[str]],
  object_new_names: dict[str, str] | None,
  cargo_labels: CargoTable | Mapping[int, str] | None = None,
) -> list[tuple[str, str]]:
  entries: list[tuple[str, str]] = []
  for key_node, value_node in zip(maps.keys, maps.values):
    cid = _ast_integer(key_node) if isinstance(key_node, ast.AST) else key_node
    if not isinstance(cid, int) or isinstance(cid, bool):
      key_text = ast.unparse(key_node) if isinstance(key_node, ast.AST) else repr(key_node)
      entries.append(
        (
          "__comment__",
          f"// TODO: Unsupported Action3 maps key {key_text}",
        )
      )
      continue
    callback_name = _action3_map_callback_name(feature, cid, cargo_labels)
    if callback_name is None:
      entries.append(
        (
          "__comment__",
          f"// TODO: Unsupported Action3 maps cid 0x{cid:02X} for {feature}",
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
    target = _action3_target(value_node, nodes_by_name, action2_by_ref_id, object_new_names)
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


def _action3_target(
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
  feature: str,
  dispatcher: tuple[
    str,
    list[tuple[ast.AST, ast.AST]],
    ast.AST | None,
  ]
  | None,
  callback_names: dict[int, str | None],
  nodes_by_name: dict[str, Node],
  action2_by_ref_id: dict[int, list[str]],
  declared_items: set[tuple[str, str]] | None = None,
  object_new_names: dict[str, str] | None = None,
  only_id: int | None = None,
  cargo_labels: CargoTable | Mapping[int, str] | None = None,
) -> str:
  ids = args.get("ids", [])
  if not isinstance(ids, (list, tuple)) or not ids:
    return f"/// TODO: {feature} Action3 has no decodable IDs"

  raw_maps = NodeArguments(node).raw.get("maps")
  map_entries = (
    _build_action3_map_entries(
      feature,
      raw_maps,
      nodes_by_name,
      action2_by_ref_id,
      object_new_names,
      cargo_labels,
    )
    if isinstance(raw_maps, ast.Dict)
    else []
  )

  default_node = NodeArguments(node).raw.get("default")
  default_target = (
    _action3_target(
      default_node,
      nodes_by_name,
      action2_by_ref_id,
      object_new_names,
    )
    if default_node is not None
    else f"// TODO: {feature} Action3 has no default target"
  )
  lines = []
  for item_id in ids:
    if not isinstance(item_id, int) or isinstance(item_id, bool):
      lines.append(f"// TODO: Cannot decode {feature} item ID {item_id!r}")
      continue
    if only_id is not None and item_id != only_id:
      continue

    if feature == "FEAT_INDUSTRYTILES":
      item_name = f"industry_tile_{item_id}"
    elif feature == "FEAT_HOUSES":
      item_name = f"house_{item_id}"
    else:
      item_name = f"item_{item_id}"
    lines.extend(
      [
        _format_item_header(feature, item_name, item_id, declared_items),
        "    graphics {",
      ]
    )
    if args.get("wagon_override") is True:
      lines.append(f"        // TODO: {feature} wagon overrides are unsupported")

    if dispatcher is None:
      lines.extend(_format_action3_map_entries(map_entries))
      if default_target.startswith("// TODO:"):
        lines.append(f"        {default_target}")
      elif feature == "FEAT_INDUSTRIES":
        lines.append(f"        produce_256_ticks: {default_target}")
      else:
        lines.append(f"        default: {default_target}")
    else:
      lines.extend(_format_action3_map_entries(map_entries))
      dispatcher_name, callback_ranges, dispatcher_default = dispatcher
      lines.append(f"        // Callback entries expanded from Action2 dispatcher {dispatcher_name}.")
      for key_node, target_node in callback_ranges:
        callback_id = _ast_integer(key_node)
        if callback_id is None:
          lines.append(f"        // TODO: Unsupported callback range {ast.unparse(key_node)}")
          continue

        # TRAIN visual effect callback (0x10): choose property name based on
        # whether create_effect (0x160) is defined for this vehicle. The
        # target stays a switch reference or return value, like other callbacks.
        if feature == "FEAT_TRAINS" and callback_id == 0x10:
          has_create_effect = any(_ast_integer(k) == 0x160 for k, _ in callback_ranges)
          callback_name = "effect_spawn_model_and_powered" if has_create_effect else "visual_effect_and_powered"
          callback_target = _action3_target(
            target_node,
            nodes_by_name,
            action2_by_ref_id,
            object_new_names,
          )
          lines.append(f"        {callback_name}: {callback_target}")
          continue

        callback_name = callback_names.get(callback_id)
        if callback_name is None:
          lines.append(
            f"        // TODO: No unique NML callback name for {feature} callback ID 0x{callback_id:X}: "
            f"{_callback_name_resolution_diagnostic(feature, callback_id)}"
          )
          continue
        callback_target = _action3_target(
          target_node,
          nodes_by_name,
          action2_by_ref_id,
          object_new_names,
        )
        callback_target = apply_callback_return_codes(callback_target, {callback_name})
        lines.append(f"        {callback_name}: {callback_target}")
      if dispatcher_default is not None:
        item_default = _action3_target(
          dispatcher_default,
          nodes_by_name,
          action2_by_ref_id,
          object_new_names,
        )
        if feature == "FEAT_INDUSTRIES" and not any(_ast_integer(key_node) == 0 for key_node, _ in callback_ranges):
          lines.append(f"        produce_256_ticks: {item_default}")
        else:
          lines.append(f"        default: {item_default}")

    lines.extend(["    }", "}"])
  return _mark_generator_comments("\n".join(lines))


class HouseGraphicsConflictError(ValueError):
  """Raised when a slave default would overwrite a master graphics slot."""


def _build_per_id_entries(
  node: Node,
  feature: str,
  nodes_by_name: dict[str, Node],
  action2_by_ref_id: dict[int, list[str]],
  object_new_names: dict[str, str] | None,
  callback_names: dict[int, str | None],
  cargo_labels: CargoTable | Mapping[int, str] | None = None,
) -> list[tuple[str, str]]:
  """Buduje per-ID wpisy graphics (pary callback/target) dla jednego węzła Action3."""
  args: Action3Args = NodeArguments(node).normalized
  dispatcher = _action3_dispatcher(node, feature, nodes_by_name)
  per_id: list[tuple[str, str]] = []
  if args.get("wagon_override") is True:
    per_id.append(
      (
        "__comment__",
        f"// TODO: {feature} wagon overrides are unsupported",
      )
    )
  raw_maps = NodeArguments(node).raw.get("maps")
  if isinstance(raw_maps, ast.Dict):
    per_id.extend(
      _build_action3_map_entries(
        feature,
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
      per_id.append(
        (
          "__comment__",
          f"// TODO: {feature} Action3 has no default target",
        )
      )
    else:
      default_target = _action3_target(
        default_node,
        nodes_by_name,
        action2_by_ref_id,
        object_new_names,
      )
      if default_target.startswith("// TODO:"):
        per_id.append(("__comment__", default_target))
      else:
        per_id.append(("default", default_target))
  else:
    dispatcher_name, callback_ranges, dispatcher_default = dispatcher
    per_id.append(
      (
        "__comment__",
        f"/// Callback entries expanded from Action2 dispatcher {dispatcher_name}.",
      )
    )
    for key_node, target_node in callback_ranges:
      callback_id = _ast_integer(key_node)
      if callback_id is None:
        per_id.append(
          (
            "__comment__",
            f"// TODO: Unsupported callback range {ast.unparse(key_node)}",
          )
        )
        continue
      callback_name = callback_names.get(callback_id)
      if callback_name is None:
        per_id.append(
          (
            "__comment__",
            f"// TODO: No unique NML callback name for {feature} callback ID 0x{callback_id:X}: "
            f"{_callback_name_resolution_diagnostic(feature, callback_id)}",
          )
        )
        continue
      target = _action3_target(
        target_node,
        nodes_by_name,
        action2_by_ref_id,
        object_new_names,
      )
      target = apply_callback_return_codes(target, {callback_name})
      per_id.append((callback_name, target))
    if dispatcher_default is not None:
      item_default = _action3_target(
        dispatcher_default,
        nodes_by_name,
        action2_by_ref_id,
        object_new_names,
      )
      per_id.append(("default", item_default))
  return per_id


def _build_house_graphics_data(
  all_nodes: list[Node],
  nodes_by_name: dict[str, Node],
  action2_by_ref_id: dict[int, list[str]],
  object_new_names: dict[str, str] | None,
) -> tuple[
  dict[int, tuple[int, str]],
  dict[int, list[tuple[str, str]]],
  dict[int, str],
]:
  """Build slave mappings and per-ID graphics entries for FEAT_HOUSES.

  Entries are kept as ordered ``(callback, target)`` pairs, mirroring the
  lines that :func:`_generate_feature_action3` would emit. This lets slave
  defaults be merged into a master block without touching generated text.

  The third return value maps every house master ID to its size constant so
  repeated declarations still emit the correct ``item()`` arguments.
  """
  slave_map = _build_house_slave_map(all_nodes)
  master_sizes: dict[int, str] = {}
  entries: dict[int, list[tuple[str, str]]] = {}
  callback_names = ACTION3_CALLBACK_NAMES.get("FEAT_HOUSES", {})

  for node in all_nodes:
    if node.kind != "Action3":
      continue
    args: Action3Args = NodeArguments(node).normalized
    if _feature(args.get("feature", "UNKNOWN")) != "FEAT_HOUSES":
      continue
    ids = args.get("ids", [])
    ids = args.get("ids", [])
    if not isinstance(ids, (list, tuple)) or not ids:
      continue

    per_id = _build_per_id_entries(
      node,
      "FEAT_HOUSES",
      nodes_by_name,
      action2_by_ref_id,
      object_new_names,
      callback_names,
    )

    for item_id in ids:
      if not isinstance(item_id, int) or isinstance(item_id, bool):
        continue
      existing = entries.get(item_id)
      if existing is None:
        entries[item_id] = list(per_id)
        continue
      existing_keys = {key for key, _ in existing}
      for key, target in per_id:
        if key == "__comment__":
          continue
        if key in existing_keys:
          continue
        existing.append((key, target))
        existing_keys.add(key)

  for node in all_nodes:
    if node.kind != "DefineMultiple":
      continue
    dm_args = NodeArguments(node).normalized
    if _feature(dm_args.get("feature", "UNKNOWN")) != "FEAT_HOUSES":
      continue
    first_id = dm_args.get("first_id")
    count = dm_args.get("count")
    props = dm_args.get("props", {})
    if not isinstance(first_id, int) or isinstance(first_id, bool):
      continue
    if not isinstance(count, int) or isinstance(count, bool) or count < 0:
      continue
    if not isinstance(props, dict):
      continue
    substitutes = props.get("substitute")
    if not isinstance(substitutes, list) or len(substitutes) != count:
      continue

    entries_multi = [(first_id + index, substitutes[index]) for index in range(count)]
    for item_id, substitute in entries_multi:
      if not isinstance(substitute, int) or isinstance(substitute, bool):
        continue
      if substitute in _OLD_HOUSE_ADDITIONAL_TILES:
        continue
      size = DEFAULT_HOUSE_SIZES.get(str(substitute).zfill(2))
      if size is not None:
        master_sizes[item_id] = size

  for node in all_nodes:
    if node.kind != "Define":
      continue
    d_args = NodeArguments(node).normalized
    if _feature(d_args.get("feature", "UNKNOWN")) != "FEAT_HOUSES":
      continue
    item_id = d_args.get("id")
    props = d_args.get("props", {})
    if not isinstance(item_id, int) or isinstance(item_id, bool):
      continue
    if not isinstance(props, dict):
      continue
    substitute = props.get("substitute")
    if not isinstance(substitute, int) or isinstance(substitute, bool):
      continue
    if substitute in _OLD_HOUSE_ADDITIONAL_TILES:
      continue
    size = DEFAULT_HOUSE_SIZES.get(str(substitute).zfill(2))
    if size is not None:
      master_sizes[item_id] = size

  return slave_map, entries, master_sizes


def _describe_callback_target(target: str, key: str | None = None) -> str:
  """Describe a callback target for a TODO comment.

  Returns ``switch '<name>'`` for a plain switch reference and a quoted
  expression otherwise, so the comment always shows what the callback
  references. Generation targets may carry a ``cb_<key>_switch_obj_`` (or
  ``cb_default_switch_obj_``) prefix that is stripped to recover the switch.
  """
  ref = target.strip()
  if ref.endswith(";"):
    ref = ref[:-1]
  if key is not None:
    prefix = f"cb_{key}_switch_obj_"
    if ref.startswith(prefix):
      ref = ref[len(prefix) :]
  prefix = "cb_default_switch_obj_"
  if ref.startswith(prefix):
    ref = ref[len(prefix) :]
  if ref.isidentifier() and not ref[0].isdigit():
    return f"switch '{ref}'"
  return f"'{ref}'"


def _slave_callback_todos(master_id: int, slave_id: int, slave_entries: list[tuple[str, str]]) -> list[str]:
  """Build TODO comments for a slave tile's callbacks that are dropped.

  Only the slave ``default`` is merged into the master block; every other
  callback is currently dropped. One TODO is emitted per dropped callback,
  naming the callback, the switch it references, the master house and the
  slave tile. Informational dispatcher notes are not callbacks and are
  skipped.
  """
  todos: list[str] = []
  for key, target in slave_entries:
    if key == "default":
      continue
    if key == "__comment__":
      text = target.strip()
      if text.startswith("/// Callback entries expanded"):
        # informational dispatcher note, not a dropped callback
        continue
      cleaned = text.lstrip("/").strip()
      if cleaned.startswith("TODO:"):
        cleaned = cleaned[len("TODO:") :].strip()
      todos.append(
        f"/// TODO: Slave house tile house_{master_id} (tile {slave_id}) has unsupported callback detail: {cleaned}"
      )
      continue
    todos.append(
      f"/// TODO: Slave house tile house_{master_id} (tile {slave_id}) "
      f"defines callback '{key}' referencing "
      f"{_describe_callback_target(target, key)}. "
      f"This callback is not currently supported by the converter."
    )
  seen: set[str] = set()
  unique: list[str] = []
  for todo in todos:
    if todo not in seen:
      seen.add(todo)
      unique.append(todo)
  return unique


def _build_house_master_block(
  master_id: int,
  entries: dict[int, list[tuple[str, str]]],
  slave_map: dict[int, tuple[int, str]],
  declared_items: set[tuple[str, str]] | None,
  master_sizes: dict[int, str] | None = None,
  mark_declared: bool = True,
) -> str | None:
  """Build one graphics block for a house master, including slave defaults."""
  master_entries = list(entries.get(master_id, []))
  occupied = {key for key, _ in master_entries if key != "__comment__"}

  slave_defaults: list[tuple[str, str]] = []
  for slave_id, (slave_master, slot) in slave_map.items():
    if slave_master != master_id:
      continue
    slave_entries = entries.get(slave_id, [])
    default_entry = next(
      (entry for entry in slave_entries if entry[0] == "default"),
      None,
    )
    if default_entry is None:
      continue
    if slot in occupied:
      raise HouseGraphicsConflictError(
        f"House graphics conflict: house {master_id} already defines {slot}, cannot merge default from house {slave_id}"
      )
    occupied.add(slot)
    slave_defaults.append((slot, default_entry[1]))

  if not master_entries and not slave_defaults:
    return None

  slot_order = {
    "graphics_east": 0,
    "graphics_west": 1,
    "graphics_south": 2,
  }
  slave_defaults.sort(key=lambda entry: slot_order.get(entry[0], 99))
  merged = master_entries + slave_defaults

  todo_comments: list[str] = []
  for slave_id, (slave_master, _slot) in slave_map.items():
    if slave_master != master_id:
      continue
    todo_comments.extend(_slave_callback_todos(master_id, slave_id, entries.get(slave_id, [])))
  if todo_comments:
    merged = merged + [("__comment__", todo) for todo in todo_comments]

  master_key = ("FEAT_HOUSES", str(master_id))
  size_constant = None
  if master_sizes is not None:
    size_constant = master_sizes.get(master_id)
  if size_constant is not None:
    header = f"item(FEAT_HOUSES, house_{master_id}, -1, {size_constant}) {{"
  else:
    header = f"item(FEAT_HOUSES, house_{master_id}, -1) {{"
  if mark_declared and declared_items is not None:
    declared_items.add(master_key)

  lines = [header, "    graphics {"]
  for key, target in merged:
    if key == "__comment__":
      lines.append(f"        {target}")
    else:
      lines.append(f"        {key}: {target}")
  lines.extend(["    }", "}"])
  return "\n".join(lines)


def _generate_house_action3(
  args: Action3Args,
  declared_items: set[tuple[str, str]] | None,
  slave_map: dict[int, tuple[int, str]],
  entries: dict[int, list[tuple[str, str]]],
  emitted_masters: set[int],
  master_sizes: dict[int, str] | None = None,
) -> str:
  ids = args.get("ids", [])
  if not isinstance(ids, (list, tuple)) or not ids:
    return "/// TODO: FEAT_HOUSES Action3 has no decodable IDs"

  ordered_masters: list[int] = []
  current_ids = {item_id for item_id in ids if isinstance(item_id, int) and not isinstance(item_id, bool)}
  for item_id in ids:
    if not isinstance(item_id, int) or isinstance(item_id, bool):
      continue
    master_id, _ = slave_map.get(item_id, (item_id, None))
    if master_id in emitted_masters or master_id in ordered_masters:
      continue
    ordered_masters.append(master_id)

  chunks: list[str] = []
  for master_id in ordered_masters:
    if master_id in emitted_masters:
      continue
    block = _build_house_master_block(
      master_id,
      entries,
      slave_map,
      declared_items,
      master_sizes=master_sizes,
      mark_declared=(master_id in current_ids),
    )
    if block is None:
      continue
    emitted_masters.add(master_id)
    chunks.append(block)

  if not chunks:
    return ""
  return _mark_generator_comments("\n".join(chunks))


def _generate_cargo_action3(
  node: Node,
  args: Action3Args,
  feature: str,
  nodes_by_name: dict[str, Node],
  action2_by_ref_id: dict[int, list[str]],
  declared_items: set[tuple[str, str]] | None = None,
  object_new_names: dict[str, str] | None = None,
  only_id: int | None = None,
) -> str:
  dispatcher = _action3_dispatcher(node, feature, nodes_by_name)
  if dispatcher is not None:
    return _generate_feature_action3(
      node,
      args,
      feature,
      dispatcher,
      ACTION3_CALLBACK_NAMES.get(feature, {}),
      nodes_by_name,
      action2_by_ref_id,
      declared_items,
      object_new_names,
      only_id=only_id,
    )

  ids = args.get("ids", [])
  if not isinstance(ids, (list, tuple)) or not ids:
    return f"/// TODO: {feature} Action3 has no decodable IDs"

  default_node = NodeArguments(node).raw.get("default")
  default_target = (
    _action3_target(
      default_node,
      nodes_by_name,
      action2_by_ref_id,
      object_new_names,
    )
    if default_node is not None
    else f"// TODO: {feature} Action3 has no default target"
  )

  lines: list[str] = []
  for item_id in ids:
    if not isinstance(item_id, int) or isinstance(item_id, bool):
      lines.append(f"// TODO: Cannot decode {feature} item ID {item_id!r}")
      continue
    if only_id is not None and item_id != only_id:
      continue
    if declared_items is not None and (feature, str(item_id)) in declared_items:
      continue
    item_name = f"cargo_{item_id}"
    lines.extend(
      [
        _format_item_header(feature, item_name, item_id, declared_items),
        "    graphics {",
      ]
    )
    if default_target.startswith("// TODO:"):
      lines.append(f"        {default_target}")
    else:
      lines.append(f"        default: {default_target}")
    lines.extend(["    }", "}"])

  if not lines:
    return ""

  return _mark_generator_comments("\n".join(lines))


def _generate_action3_impl(inputs) -> str:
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
  feature = _feature(args.get("feature", "UNKNOWN"))
  if feature == "FEAT_HOUSES":
    if house_graphics_data is None:
      house_graphics_data = _build_house_graphics_data(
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
  if feature == "FEAT_INDUSTRYTILES":
    dispatcher = _action3_dispatcher(
      node,
      feature,
      nodes_by_name,
    )
    return _generate_feature_action3(
      node,
      args,
      feature,
      dispatcher,
      ACTION3_CALLBACK_NAMES.get(feature, {}),
      nodes_by_name,
      action2_by_ref_id,
      declared_items,
      object_new_names,
      only_id=only_item_id,
    )
  if feature == "FEAT_CARGOS":
    return _generate_cargo_action3(
      node,
      args,
      feature,
      nodes_by_name,
      action2_by_ref_id,
      declared_items,
      object_new_names,
      only_id=only_item_id,
    )
  if feature not in ACTION3_FEATURE_NAMES.values():
    return generate_stub(node)

  callback_names = ACTION3_CALLBACK_NAMES.get(feature, {})

  dispatcher = _action3_dispatcher(
    node,
    feature,
    nodes_by_name,
  )
  if feature != "FEAT_INDUSTRIES":
    return _generate_feature_action3(
      node,
      args,
      feature,
      dispatcher,
      callback_names,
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
        _format_item_header(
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
        callback_id = _ast_integer(key_node)
        if callback_id is None:
          lines.append(f"        // TODO: Unsupported callback range {ast.unparse(key_node)}")
          continue
        callback_name = _callback_name_for_feature(feature, callback_id)
        if callback_name is None:
          lines.append(
            f"        // TODO: No unique NML callback name for industry callback ID 0x{callback_id:X}: "
            f"{_callback_name_resolution_diagnostic(feature, callback_id)}"
          )
          continue
        target = _action3_target(
          target_node,
          nodes_by_name,
          action2_by_ref_id,
          object_new_names,
        )
        target = apply_callback_return_codes(target, {callback_name})
        lines.append(f"        {callback_name}: {target}")

      if dispatcher_default is not None:
        default_target = _action3_target(
          dispatcher_default,
          nodes_by_name,
          action2_by_ref_id,
          object_new_names,
        )
        if feature == "FEAT_INDUSTRIES" and not any(_ast_integer(key_node) == 0 for key_node, _ in callback_ranges):
          lines.append(f"        produce_256_ticks: {default_target}")
        else:
          lines.append(f"        default: {default_target}")
    else:
      if default_node is not None:
        default_target = _action3_target(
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

  return _mark_generator_comments("\n".join(lines))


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
  """Publiczny wrapper zachowujący dotychczasową sygnaturę."""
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
  return _generate_action3_impl(inputs)
