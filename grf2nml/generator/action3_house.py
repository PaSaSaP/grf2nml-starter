"""House-specific Action3 graphics generation."""

from .defines import build_house_slave_map, format_item_header
from .house_define import (
  DEFAULT_HOUSE_SIZES,
  _OLD_HOUSE_ADDITIONAL_TILES,
)
from ..parser import Node, NodeArguments
from .node_args import Action3Args
from .comments import mark_generator_comments, normalize_feature_name
from .action3_entries import build_action3_entries


class HouseGraphicsConflictError(ValueError):
  """Raised when a slave default would overwrite a master graphics slot."""


def _describe_callback_target(target: str, key: str | None = None) -> str:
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
  todos: list[str] = []
  for key, target in slave_entries:
    if key == "default":
      continue
    if key == "__comment__":
      text = target.strip()
      if text.startswith("/// Callback entries expanded"):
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


def _build_per_id_entries(
  node: Node,
  feat_feature: str,
  nodes_by_name: dict[str, Node],
  action2_by_ref_id: dict[int, list[str]],
  object_new_names: dict[str, str] | None,
  cargo_labels=None,
) -> list[tuple[str, str]]:
  return build_action3_entries(
    node,
    feat_feature,
    nodes_by_name,
    action2_by_ref_id,
    object_new_names,
    cargo_labels=cargo_labels,
  )


def build_house_graphics_data(
  all_nodes: list[Node],
  nodes_by_name: dict[str, Node],
  action2_by_ref_id: dict[int, list[str]],
  object_new_names: dict[str, str] | None,
) -> tuple[
  dict[int, tuple[int, str]],
  dict[int, list[tuple[str, str]]],
  dict[int, str],
]:
  slave_map = build_house_slave_map(all_nodes)
  master_sizes: dict[int, str] = {}
  entries: dict[int, list[tuple[str, str]]] = {}

  for node in all_nodes:
    if node.kind != "Action3":
      continue
    args: Action3Args = NodeArguments(node).normalized
    if normalize_feature_name(args.get("feature", "UNKNOWN")) != "FEAT_HOUSES":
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
    if normalize_feature_name(dm_args.get("feature", "UNKNOWN")) != "FEAT_HOUSES":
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
    if normalize_feature_name(d_args.get("feature", "UNKNOWN")) != "FEAT_HOUSES":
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


def build_house_master_block(
  master_id: int,
  entries: dict[int, list[tuple[str, str]]],
  slave_map: dict[int, tuple[int, str]],
  declared_items: set[tuple[str, str]] | None,
  master_sizes: dict[int, str] | None = None,
  mark_declared: bool = True,
) -> str | None:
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
    block = build_house_master_block(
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
  from .comments import mark_generator_comments

  return mark_generator_comments("\n".join(chunks))
