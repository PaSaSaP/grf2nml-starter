"""Generowanie Action1, indeksowanie i referencje sprite'ów."""

import ast
import json
import re
from dataclasses import dataclass
from pathlib import Path

from .comments import mark_generator_comments
from ..project_logging import get_logger
from .ast_helpers import integer_expression
from .sprite_files import (
  FileSpriteInfo,
  file_sprite_info,
  image_file_paths,
  sprite_helpers,
  keyword_values,
)
from ..parser import Node

logger = get_logger("sprites")

VEHICLE_FEATURES = frozenset({"TRAIN", "RV", "ROADV", "SHIP", "AIRCRAFT"})


@dataclass(frozen=True)
class _Action1Entry:
  node: object
  feat_feature: str | None
  line: int
  first_set: int
  set_count: int
  sprite_count: int
  spriteset_name: str | None


@dataclass(frozen=True)
class _Action1SetEntry:
  node: object
  feat_feature: str | None
  line: int
  set_id: int
  spriteset_name: str | None
  complete: bool
  position: int = 0


_ACTION1_SET_INDEX_CACHE: dict[int, list[_Action1SetEntry]] = {}
_ACTION1_SET_INDEX_REFS: list[list[Node]] = []
_ACTION1_INDEX_CACHE: dict[tuple[int, int], list[_Action1Entry]] = {}
_ACTION1_INDEX_REFS: list[tuple[list[Node], dict[str, str]]] = []


def reset_sprite_action1_caches() -> None:
  """Drop per-conversion Action1 sprite indexes."""
  _ACTION1_SET_INDEX_CACHE.clear()
  _ACTION1_SET_INDEX_REFS.clear()
  _ACTION1_INDEX_CACHE.clear()
  _ACTION1_INDEX_REFS.clear()


def action1_counts(node):
  from ..parser import NodeArguments
  from .node_args import Action1Args

  arguments: Action1Args = NodeArguments(node).normalized
  set_count = arguments.get("set_count")
  sprite_count = arguments.get("sprite_count")
  if (
    not isinstance(set_count, int)
    or isinstance(set_count, bool)
    or set_count <= 0
    or not isinstance(sprite_count, int)
    or isinstance(sprite_count, bool)
    or sprite_count <= 0
  ):
    return None
  return set_count, sprite_count


def is_vehicle_feature(feat_feature: str | None) -> bool:
  return feat_feature in VEHICLE_FEATURES


def parse_action1_set_ids(value: object) -> list[int] | None:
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


def _action1_feature(node) -> str | None:
  feature_node = keyword_values(node.call).get("feature")
  return ast.unparse(feature_node) if feature_node is not None else None


def _action1_first_set(node) -> int | None:
  first_set_node = keyword_values(node.call).get("first_set")
  if first_set_node is None:
    return 0
  if isinstance(first_set_node, ast.Constant) and first_set_node.value is None:
    return 0
  first_set = integer_expression(first_set_node)
  if first_set is None or first_set < 0:
    return None
  return first_set


def _action1_file_sprites(
  node,
  all_nodes,
  image_paths=None,
) -> tuple[list[FileSpriteInfo], list[str]]:
  if image_paths is None:
    image_paths = image_file_paths(all_nodes)
  file_nodes = [helper for helper in sprite_helpers(node, all_nodes) if helper.kind == "FileSprite"]
  sprites = []
  warnings = []
  for helper in file_nodes:
    sprite, helper_warnings = file_sprite_info(helper, image_paths)
    warnings.extend(helper_warnings)
    if sprite is None:
      continue
    if sprite.zoom is not None or sprite.bit_depth != "BIT_DEPTH_8BPP":
      warnings.append(f"Action1 sprite at line {helper.line} does not support 8bpp ZOOM_NORMAL; it was omitted.")
      continue
    sprites.append(sprite)
  return sprites, warnings


def _action1_set_spriteset_name(first_sprite_filename: str, set_id: int, set_count: int) -> str:
  base_name = spriteset_name(first_sprite_filename)
  if set_count == 1:
    return base_name
  stem = base_name.removesuffix("_sprites")
  return f"{stem}_{set_id}_sprites"


def _action1_set_entries(
  node,
  all_nodes,
  image_paths=None,
  position: int = 0,
) -> list[_Action1SetEntry]:
  counts = action1_counts(node)
  if counts is None:
    return []
  set_count, sprite_count = counts
  first_set = _action1_first_set(node)
  if first_set is None:
    return []
  feat_feature = _action1_feature(node)
  sprites, _ = _action1_file_sprites(node, all_nodes, image_paths)
  complete = len(sprites) == set_count * sprite_count
  entries = []
  for set_index in range(set_count):
    set_id = first_set + set_index
    spriteset_name = None
    if complete:
      set_sprites = sprites[set_index * sprite_count : (set_index + 1) * sprite_count]
      spriteset_name = _action1_set_spriteset_name(set_sprites[0].filename, set_id, set_count)
    entries.append(
      _Action1SetEntry(
        node=node,
        feat_feature=feat_feature,
        line=node.line,
        set_id=set_id,
        spriteset_name=spriteset_name,
        complete=complete,
        position=position,
      )
    )
  return entries


def _build_action1_set_index(all_nodes) -> list[_Action1SetEntry]:
  image_paths = image_file_paths(all_nodes)
  entries = []
  for position, node in enumerate(all_nodes):
    if node.kind != "Action1":
      continue
    entries.extend(_action1_set_entries(node, all_nodes, image_paths, position))
  return entries


def build_action1_set_index(all_nodes, before_index=None) -> list[_Action1SetEntry]:
  limit = len(all_nodes) if before_index is None else before_index
  cache_key = id(all_nodes)
  cached = _ACTION1_SET_INDEX_CACHE.get(cache_key)
  if cached is None:
    cached = _build_action1_set_index(all_nodes)
    _ACTION1_SET_INDEX_CACHE[cache_key] = cached
    _ACTION1_SET_INDEX_REFS.append(all_nodes)
  return [entry for entry in cached if entry.position < limit]


def resolve_action1_set_ids(
  set_ids: list[int],
  feat_feature: str | None,
  entries: list[_Action1SetEntry],
) -> tuple[list[str] | None, str | None]:
  resolved = []
  for set_id in set_ids:
    matches = [entry for entry in entries if entry.feat_feature == feat_feature and entry.set_id == set_id]
    if not matches:
      return None, f"Cannot resolve Action1 set {set_id} for feature {feat_feature}."
    entry = max(matches, key=lambda candidate: candidate.line)
    if not entry.complete or entry.spriteset_name is None:
      return None, f"Action1 set {set_id} for feature {feat_feature} is incomplete."
    resolved.append(entry.spriteset_name)
  return resolved, None


def spriteset_name(filename):
  name = re.sub(r"\W", "_", Path(filename).stem)
  if not name or name[0].isdigit():
    name = f"_{name}"
  return f"{name}_sprites"


def action1_spriteset_name(node, all_nodes, image_paths=None):
  if image_paths is None:
    image_paths = image_file_paths(all_nodes)
  for helper in sprite_helpers(node, all_nodes):
    if helper.kind != "FileSprite":
      continue
    sprite, _ = file_sprite_info(helper, image_paths)
    if sprite is not None:
      return spriteset_name(sprite.filename)
  return None


def _build_action1_index(all_nodes, image_paths):
  """Buduje wstępnie obliczony indeks węzłów Action1.

  Unika wielokrotnego skanowania all_nodes, wywoływania _keyword_values
  i NodeArguments dla każdego odwołania do SpriteRef.
  """
  entries = []
  for node in all_nodes:
    if node.kind != "Action1":
      continue
    arguments = keyword_values(node.call)
    candidate_feature = arguments.get("feature")
    feat_feature = ast.unparse(candidate_feature) if candidate_feature is not None else None
    counts = action1_counts(node)
    if counts is None:
      continue
    set_count, sprite_count = counts
    first_set_node = arguments.get("first_set")
    if first_set_node is None or isinstance(first_set_node, ast.Constant) and first_set_node.value is None:
      first_set = 0
    else:
      first_set = integer_expression(first_set_node)
      if first_set is None:
        continue
    spriteset_name = action1_spriteset_name(node, all_nodes, image_paths)
    entries.append(
      _Action1Entry(
        node=node,
        feat_feature=feat_feature,
        line=node.line,
        first_set=first_set,
        set_count=set_count,
        sprite_count=sprite_count,
        spriteset_name=spriteset_name,
      )
    )
  return entries


def build_action1_index(all_nodes, image_paths):
  cache_key = (id(all_nodes), id(image_paths))
  cached = _ACTION1_INDEX_CACHE.get(cache_key)
  if cached is not None:
    return cached
  entries = _build_action1_index(all_nodes, image_paths)
  _ACTION1_INDEX_CACHE[cache_key] = entries
  _ACTION1_INDEX_REFS.append((all_nodes, image_paths))
  return entries


def action1_sprite_reference(
  sprite_id,
  feat_feature,
  layout,
  all_nodes,
  action1_index=None,
):
  matches = []
  if action1_index is not None:
    for entry in action1_index:
      if entry.line >= layout.line:
        continue
      if feat_feature is not None and entry.feat_feature != feat_feature:
        continue
      if entry.first_set <= sprite_id < entry.first_set + entry.set_count:
        matches.append((entry.line, entry.node, entry.first_set, entry.sprite_count))
  else:
    for candidate in all_nodes:
      if candidate.kind != "Action1" or candidate.line >= layout.line:
        continue
      arguments = keyword_values(candidate.call)
      candidate_feature = arguments.get("feature")
      if feat_feature is not None and (candidate_feature is None or ast.unparse(candidate_feature) != feat_feature):
        continue
      counts = action1_counts(candidate)
      if counts is None:
        continue
      set_count, sprite_count = counts
      first_set_node = arguments.get("first_set")
      if first_set_node is None or isinstance(first_set_node, ast.Constant) and first_set_node.value is None:
        first_set = 0
      else:
        first_set = integer_expression(first_set_node)
        if first_set is None:
          continue
      if first_set <= sprite_id < first_set + set_count:
        matches.append((candidate.line, candidate, first_set, sprite_count))

  if not matches:
    feature_label = f" for {feat_feature}" if feat_feature is not None else ""
    return None, (
      f"Cannot resolve non-global SpriteRef id {sprite_id}{feature_label} to a preceding Action1 spriteset."
    )

  _, action1, first_set, sprite_count = max(matches, key=lambda match: match[0])
  if action1_index is not None:
    spriteset_name = next(
      (entry.spriteset_name for entry in action1_index if entry.node is action1),
      None,
    )
  else:
    spriteset_name = action1_spriteset_name(action1, all_nodes)
  if spriteset_name is None:
    return None, f"Action1 spriteset containing id {sprite_id} has no usable FileSprite."

  sprite_index = (sprite_id - first_set) * sprite_count
  if sprite_count == 1:
    index_expression = str(sprite_index)
  elif sprite_count == 2:
    index_expression = f"{sprite_index} + (construction_state == 3 ? 1 : 0)"
  elif sprite_count == 3:
    index_expression = f"{sprite_index} + (construction_state == 0 ? 0 : (construction_state == 3 ? 2 : 1))"
  else:
    index_expression = f"{sprite_index} + construction_state"
  return f"{spriteset_name}({index_expression})", None


def render_spriteset_sprite(
  sprite,
  default_filename,
  x_width,
  offset_width,
):
  x, y, width, height = sprite.coordinates
  parts = [
    x,
    y,
    width,
    height,
    sprite.xofs.rjust(offset_width),
    sprite.yofs.rjust(offset_width),
  ]
  if sprite.flags is not None:
    parts.append(sprite.flags)
  if sprite.filename != default_filename or sprite.mask is not None:
    parts.append(json.dumps(sprite.filename))
  if sprite.mask is not None:
    parts.append(sprite.mask)
  x_padding = " " * (x_width - len(x) + 1)
  return "[" + x + "," + x_padding + ", ".join(parts[1:]) + "]"


def _render_spriteset_block(
  name: str,
  sprites: list[FileSpriteInfo],
  x_width: int | None = None,
  offset_width: int | None = None,
) -> list[str]:
  filenames = {sprite.filename for sprite in sprites}
  default_filename = next(iter(filenames)) if len(filenames) == 1 else None
  lines = [f"spriteset({name}) {{"]
  if default_filename is not None:
    lines[0] = f"spriteset({name}, {json.dumps(default_filename)}) {{"
  if x_width is None:
    x_width = max(len(sprite.coordinates[0]) for sprite in sprites)
  if offset_width is None:
    offset_width = max(max(len(sprite.xofs), len(sprite.yofs)) for sprite in sprites)
  for sprite in sprites:
    lines.append(
      "    "
      + render_spriteset_sprite(
        sprite,
        default_filename,
        x_width,
        offset_width,
      )
    )
  lines.append("}")
  return lines


def generate_action1_set(node, all_nodes, set_index: int) -> str:
  """Generate one Action1 spriteset for split output."""
  return generate_action1(node, all_nodes, set_index=set_index)


def generate_action1(node, all_nodes, set_index: int | None = None):
  counts = action1_counts(node)
  if counts is None:
    from .comments import generate_stub

    return generate_stub(node)
  set_count, sprite_count = counts

  helpers = sprite_helpers(node, all_nodes)
  file_sprite_nodes = [helper for helper in helpers if helper.kind == "FileSprite"]

  if not file_sprite_nodes:
    return "/// TODO: Action1 has no associated FileSprite entries"

  lines = []
  image_paths = image_file_paths(all_nodes)
  sprites = []
  logger.debug(
    "Action1 %s: processing %d FileSprite helpers",
    node.name or node.line,
    len(file_sprite_nodes),
  )
  for helper in file_sprite_nodes:
    sprite, warnings = file_sprite_info(helper, image_paths)
    lines.extend(f"/// TODO: {warning}" for warning in warnings)
    if sprite is None:
      continue
    if sprite.zoom is not None or sprite.bit_depth != "BIT_DEPTH_8BPP":
      lines.append(
        f"/// TODO: Action1 spriteset does not support "
        f"{sprite.zoom or 'ZOOM_NORMAL'}/{sprite.bit_depth}; "
        "this sprite was omitted."
      )
      continue
    sprites.append(sprite)

  expected_count = set_count * sprite_count
  if len(sprites) != expected_count:
    lines.append(
      f"/// TODO: Action1 declares {expected_count} sprites, but {len(sprites)} usable FileSprite entries were found."
    )

  feat_feature = _action1_feature(node)
  first_set = _action1_first_set(node)
  if is_vehicle_feature(feat_feature) and set_count > 1:
    if first_set is None:
      lines.append("/// TODO: Action1 has an invalid first_set; cannot split vehicle sets.")
      return mark_generator_comments("\n".join(lines))
    if len(sprites) != expected_count:
      return mark_generator_comments("\n".join(lines))
    x_width = max(len(sprite.coordinates[0]) for sprite in sprites)
    offset_width = max(max(len(sprite.xofs), len(sprite.yofs)) for sprite in sprites)
    set_indices = range(set_count) if set_index is None else [set_index]
    for current_set_index in set_indices:
      set_sprites = sprites[current_set_index * sprite_count : (current_set_index + 1) * sprite_count]
      set_id = first_set + current_set_index
      name = _action1_set_spriteset_name(set_sprites[0].filename, set_id, set_count)
      lines.extend(_render_spriteset_block(name, set_sprites, x_width, offset_width))
    return mark_generator_comments("\n".join(lines))

  if not sprites:
    return "\n".join(lines)

  filenames = {sprite.filename for sprite in sprites}
  default_filename = next(iter(filenames)) if len(filenames) == 1 else None
  name = spriteset_name(sprites[0].filename)
  parameters = [name]
  if default_filename is not None:
    parameters.append(json.dumps(default_filename))
  lines.append(f"spriteset({', '.join(parameters)}) {{")

  x_width = max(len(sprite.coordinates[0]) for sprite in sprites)
  offset_width = max(max(len(sprite.xofs), len(sprite.yofs)) for sprite in sprites)
  for sprite in sprites:
    lines.append(
      "    "
      + render_spriteset_sprite(
        sprite,
        default_filename,
        x_width,
        offset_width,
      )
    )
  lines.append("}")
  return mark_generator_comments("\n".join(lines))


def sprite_helper_is_consumed(node, all_nodes):
  for candidate in all_nodes:
    if candidate.kind not in {"Action1", "ReplaceOldSprites"} or candidate.line >= node.line:
      continue
    if candidate.kind == "Action1" and action1_counts(candidate) is None:
      continue
    helpers = sprite_helpers(candidate, all_nodes)
    if any(helper is node for helper in helpers):
      return True
  return False
