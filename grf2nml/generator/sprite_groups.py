"""GenericSpriteLayout -> vehicle spritegroup generation."""

from ..parser import Node, NodeArguments
from .comments import mark_generator_comments
from .sprite_action1 import (
  build_action1_set_index,
  is_vehicle_feature,
  resolve_action1_set_ids,
)


def _parse_set_ids(value) -> list[int] | None:
  if value is None or isinstance(value, bool):
    return None
  if isinstance(value, int):
    return [value]
  if not isinstance(value, (tuple, list)) or not value:
    return None
  result = []
  for item in value:
    if isinstance(item, bool) or not isinstance(item, int):
      return None
    result.append(item)
  return result


def _format_spriteset_list(names: list[str]) -> str:
  if len(names) == 1:
    return names[0]
  return "[" + ", ".join(names) + "]"


def generate_generic_sprite_layout(node: Node, all_nodes: list[Node]) -> str:
  args = NodeArguments(node).normalized
  feat_feature = args.get("feature")
  if not isinstance(feat_feature, str):
    return "/// TODO: GenericSpriteLayout has no decodable feature"
  if not is_vehicle_feature(feat_feature):
    return f"/// TODO: GenericSpriteLayout for non-vehicle feature {feat_feature} is not supported"

  ent1 = _parse_set_ids(args.get("ent1"))
  ent2 = _parse_set_ids(args.get("ent2"))
  if ent1 is None or ent2 is None:
    return "/// TODO: GenericSpriteLayout has invalid ent1/ent2 sprite set IDs"

  try:
    position = all_nodes.index(node)
  except ValueError:
    position = len(all_nodes)

  entries = build_action1_set_index(all_nodes, before_index=position)
  loaded, error = resolve_action1_set_ids(ent1, feat_feature, entries)
  if error is not None:
    return f"/// TODO: {error}"
  loading, error = resolve_action1_set_ids(ent2, feat_feature, entries)
  if error is not None:
    return f"/// TODO: {error}"

  ref_id = args.get("ref_id")
  if isinstance(ref_id, int) and not isinstance(ref_id, bool):
    fallback_name = f"spritegroup_{ref_id}"
  else:
    fallback_name = f"spritegroup_{node.line}"
  name = node.name or fallback_name
  lines = [
    f"spritegroup {name} {{",
    f"  loaded: {_format_spriteset_list(loaded)};",
    f"  loading: {_format_spriteset_list(loading)};",
    "}",
  ]
  return mark_generator_comments("\n".join(lines))
