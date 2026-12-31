"""Cargo-specific Action3 generation."""

from .defines import format_item_header
from ..parser import Node, NodeArguments
from .node_args import Action3Args
from .comments import mark_generator_comments, normalize_feature_name


def _generate_cargo_action3(
  node: Node,
  args: Action3Args,
  feat_feature: str,
  nodes_by_name: dict[str, Node],
  action2_by_ref_id: dict[int, list[str]],
  declared_items: set[tuple[str, str]] | None = None,
  object_new_names: dict[str, str] | None = None,
  only_id: int | None = None,
) -> str:
  from .action3 import action3_target, _generate_feature_action3
  from .action3_analysis import action3_dispatcher

  dispatcher = action3_dispatcher(node, feat_feature, nodes_by_name)
  if dispatcher is not None:
    return _generate_feature_action3(
      node,
      args,
      feat_feature,
      dispatcher,
      nodes_by_name,
      action2_by_ref_id,
      declared_items,
      object_new_names,
      only_id=only_id,
    )

  ids = args.get("ids", [])
  if not isinstance(ids, (list, tuple)) or not ids:
    return f"/// TODO: {feat_feature} Action3 has no decodable IDs"

  default_node = NodeArguments(node).raw.get("default")
  default_target = (
    action3_target(
      default_node,
      nodes_by_name,
      action2_by_ref_id,
      object_new_names,
    )
    if default_node is not None
    else f"// TODO: {feat_feature} Action3 has no default target"
  )

  lines: list[str] = []
  for item_id in ids:
    if not isinstance(item_id, int) or isinstance(item_id, bool):
      lines.append(f"// TODO: Cannot decode {feat_feature} item ID {item_id!r}")
      continue
    if only_id is not None and item_id != only_id:
      continue
    if declared_items is not None and (feat_feature, str(item_id)) in declared_items:
      continue
    item_name = f"cargo_{item_id}"
    lines.extend(
      [
        format_item_header(feat_feature, item_name, item_id, declared_items),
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

  return mark_generator_comments("\n".join(lines))
