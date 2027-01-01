"""Odczyt i przygotowanie sprite'ów plikowych oraz artefakty plikowe."""

import ast
import json
import re
from dataclasses import dataclass
from pathlib import Path

from .comments import mark_generator_comments
from ..parser import Node, NodeArguments
from .ast_helpers import integer_expression, expression_value, ast_integer, signed_byte
from .constants import GLOBAL_SPRITE_NAMES, SOURCE_ZOOM_LEVELS, SPRITE_PALETTE_NAMES


@dataclass(frozen=True)
class FileSpriteInfo:
  zoom: str | None
  bit_depth: str
  filename: str
  coordinates: tuple[str, str, str, str]
  xofs: str
  yofs: str
  flags: str | None
  mask: str | None


def keyword_values(call: ast.Call) -> dict[str, ast.AST]:
  return {keyword.arg: keyword.value for keyword in call.keywords if keyword.arg is not None}


def _node_position(all_nodes: list[Node], node: Node) -> int | None:
  cache_key = (id(all_nodes), id(node))
  cached = _NODE_POSITION_CACHE.get(cache_key)
  if cached is not None:
    return cached
  for index, candidate in enumerate(all_nodes):
    if candidate is node:
      _NODE_POSITION_CACHE[cache_key] = index
      _NODE_POSITION_REFS.append((all_nodes, node))
      return index
  return None


def sprite_helpers(node, all_nodes):
  node_index = _node_position(all_nodes, node)
  if node_index is None:
    return []

  helpers = []
  for candidate in all_nodes[node_index + 1 :]:
    if candidate.kind == "Comment":
      continue
    if candidate.kind not in {"ImageFile", "FileSprite"}:
      break
    helpers.append(candidate)
  return helpers


_FILE_SPRITE_INFO_CACHE: dict[tuple[int, int], tuple["FileSpriteInfo | None", list[str]]] = {}
_FILE_SPRITE_INFO_CACHE_REFS: list[tuple[object, object]] = []
_IMAGE_FILE_PATHS_CACHE: dict[int, dict[str, str]] = {}
_IMAGE_FILE_PATHS_CACHE_REFS: list[object] = []
_NODE_POSITION_CACHE: dict[tuple[int, int], int] = {}
_NODE_POSITION_REFS: list[tuple[list[Node], Node]] = []


def reset_sprite_caches() -> None:
  _FILE_SPRITE_INFO_CACHE.clear()
  _FILE_SPRITE_INFO_CACHE_REFS.clear()
  _IMAGE_FILE_PATHS_CACHE.clear()
  _IMAGE_FILE_PATHS_CACHE_REFS.clear()
  _NODE_POSITION_CACHE.clear()
  _NODE_POSITION_REFS.clear()


def image_file_paths(nodes):
  key = id(nodes)
  cached = _IMAGE_FILE_PATHS_CACHE.get(key)
  if cached is not None:
    return cached
  image_paths = {}
  for node in nodes:
    if node.kind != "ImageFile" or node.name is None or not node.call.args:
      continue
    path_node = node.call.args[0]
    if isinstance(path_node, ast.Constant) and isinstance(path_node.value, str):
      image_paths[node.name] = path_node.value
  _IMAGE_FILE_PATHS_CACHE[key] = image_paths
  _IMAGE_FILE_PATHS_CACHE_REFS.append(nodes)
  return image_paths


def file_sprite_info(node, image_paths):
  cache_key = (id(node), id(image_paths))
  cached = _FILE_SPRITE_INFO_CACHE.get(cache_key)
  if cached is not None:
    return cached[0], list(cached[1])
  result = _file_sprite_info_uncached(node, image_paths)
  _FILE_SPRITE_INFO_CACHE[cache_key] = (result[0], list(result[1]))
  _FILE_SPRITE_INFO_CACHE_REFS.append((node, image_paths))
  return result


def _file_sprite_info_uncached(node, image_paths):
  call = node.call
  if len(call.args) < 5:
    return None, ["FileSprite requires an image and four source rectangle values"]

  image_node = call.args[0]
  if isinstance(image_node, ast.Name):
    filename = image_paths.get(image_node.id)
    if filename is None:
      return None, [f"Cannot resolve ImageFile reference {image_node.id!r}"]
  elif isinstance(image_node, ast.Constant) and isinstance(image_node.value, str):
    filename = image_node.value
  elif (
    isinstance(image_node, ast.Call)
    and isinstance(image_node.func, ast.Name)
    and image_node.func.id == "ImageFile"
    and image_node.args
    and isinstance(image_node.args[0], ast.Constant)
    and isinstance(image_node.args[0].value, str)
  ):
    filename = image_node.args[0].value
  else:
    return None, [f"Unsupported FileSprite image {ast.unparse(image_node)!r}"]

  keyword_nodes = {keyword.arg: keyword.value for keyword in call.keywords if keyword.arg is not None}

  def value_text(value, fallback):
    return ast.unparse(value) if value is not None else fallback

  xofs_node = keyword_nodes.get("xofs")
  yofs_node = keyword_nodes.get("yofs")
  if len(call.args) > 5:
    xofs_node = call.args[5]
  if len(call.args) > 6:
    yofs_node = call.args[6]

  zoom_node = keyword_nodes.get("zoom")
  if len(call.args) > 7:
    zoom_node = call.args[7]
  if zoom_node is None:
    zoom_name = "ZOOM_NORMAL"
  elif isinstance(zoom_node, ast.Name):
    zoom_name = zoom_node.id
  else:
    return None, [f"Unsupported FileSprite zoom {ast.unparse(zoom_node)!r}"]
  if zoom_name not in SOURCE_ZOOM_LEVELS:
    return None, [f"Unsupported FileSprite zoom {zoom_name!r}"]
  zoom = SOURCE_ZOOM_LEVELS[zoom_name]

  depth_node = keyword_nodes.get(
    "bit_depth",
    keyword_nodes.get("bpp", keyword_nodes.get("type")),
  )
  if depth_node is None:
    bit_depth = "BIT_DEPTH_8BPP"
  elif isinstance(depth_node, ast.Name) and depth_node.id in {
    "BIT_DEPTH_8BPP",
    "BIT_DEPTH_32BPP",
  }:
    bit_depth = depth_node.id
  elif isinstance(depth_node, ast.Constant) and depth_node.value in {8, 32}:
    bit_depth = f"BIT_DEPTH_{depth_node.value}BPP"
  else:
    return None, [f"Unsupported FileSprite bit depth {ast.unparse(depth_node)!r}"]

  flags_node = keyword_nodes.get("flags")
  mask_node = keyword_nodes.get("mask")
  mask = None
  if mask_node is not None:
    if isinstance(mask_node, ast.Constant) and isinstance(mask_node.value, str):
      mask = json.dumps(mask_node.value)
    elif isinstance(mask_node, ast.Name) and mask_node.id in image_paths:
      mask = json.dumps(image_paths[mask_node.id])
    else:
      mask = ast.unparse(mask_node)

  supported_keywords = {
    "xofs",
    "yofs",
    "zoom",
    "flags",
    "mask",
    "bit_depth",
    "bpp",
    "type",
  }
  warnings = [
    f"Unsupported FileSprite option {keyword.arg!r}"
    for keyword in call.keywords
    if keyword.arg is not None and keyword.arg not in supported_keywords
  ]

  info = FileSpriteInfo(
    zoom=zoom,
    bit_depth=bit_depth,
    filename=filename,
    coordinates=(
      ast.unparse(call.args[1]),
      ast.unparse(call.args[2]),
      ast.unparse(call.args[3]),
      ast.unparse(call.args[4]),
    ),
    xofs=value_text(xofs_node, "0"),
    yofs=value_text(yofs_node, "0"),
    flags=ast.unparse(flags_node) if flags_node is not None else None,
    mask=mask,
  )
  return info, warnings


def render_file_sprite(sprite, default_filename):
  parts = [
    *sprite.coordinates,
    sprite.xofs,
    sprite.yofs,
  ]
  if sprite.flags is not None:
    parts.append(sprite.flags)
  if sprite.filename != default_filename or sprite.mask is not None:
    parts.append(json.dumps(sprite.filename))
  if sprite.mask is not None:
    parts.append(sprite.mask)
  return "[" + ", ".join(parts) + "]"


def generate_old_sprite_set(
  block_name,
  first_sprite,
  sprites,
  zoom,
  bit_depth,
  lines,
):
  if not sprites:
    return False

  filenames = {sprite.filename for sprite in sprites}
  default_filename = next(iter(filenames)) if len(filenames) == 1 else None
  if zoom is None and bit_depth == "BIT_DEPTH_8BPP":
    parameters = [str(first_sprite)]
    if default_filename is not None:
      parameters.append(json.dumps(default_filename))
    lines.append(f"replace {block_name}({', '.join(parameters)}) {{")
  else:
    if zoom is None:
      zoom = "ZOOM_LEVEL_NORMAL"
    parameters = [block_name, zoom, bit_depth]
    if default_filename is not None:
      parameters.append(json.dumps(default_filename))
    lines.append(f"alternative_sprites({', '.join(parameters)}) {{")

  for sprite in sprites:
    lines.append(f"    {render_file_sprite(sprite, default_filename)}")
  lines.append("}")
  return True


def _node_index(all_nodes: list[Node], node: Node) -> int:
  position = _node_position(all_nodes, node)
  return -1 if position is None else position


def _generate_recolour_replace_old_sprites(
  node: Node,
  all_nodes: list[Node],
  valid_sets: list[tuple[int | str, int]],
  first_sprite_override: str | int | None,
) -> str | None:
  """Generate replace blocks filled with recolour_sprite entries.

  Returns None when the input is not covered by the recolour path so the
  caller can fall back to the regular FileSprite-based generation.
  """
  from .sprite_recolour import (
    extract_palette_remap,
    following_source_nodes,
    format_recolour_sprite,
  )

  node_index = _node_index(all_nodes, node)
  if node_index < 0:
    return None

  sources = following_source_nodes(all_nodes, node_index)
  if not sources:
    return None

  ordered: list[tuple[str, object]] = []
  palettes: list[bytes] = []
  for source in sources:
    if source.kind == "PaletteRemap":
      palette = extract_palette_remap(source)
      if palette is None or len(palette) != 256:
        return None
      palettes.append(palette)
      ordered.append(("palette", palette))
    else:
      ordered.append(("sprite", source))

  if not palettes:
    return None

  def resolve_sprite_id(set_index: int) -> int | str | None:
    sprite_id = (
      first_sprite_override if set_index == 0 and first_sprite_override is not None else valid_sets[set_index][0]
    )
    if isinstance(sprite_id, bool) or not isinstance(sprite_id, (int, str)):
      return None
    if isinstance(sprite_id, str):
      return None
    return sprite_id

  def resolve_recolour_only_id(set_index: int) -> int | str | None:
    sprite_id = (
      first_sprite_override if set_index == 0 and first_sprite_override is not None else valid_sets[set_index][0]
    )
    if isinstance(sprite_id, bool) or not isinstance(sprite_id, (int, str)):
      return None
    return sprite_id

  file_nodes = [source for source in sources if source.kind == "FileSprite"]
  if not file_nodes:
    lines: list[str] = []
    for set_index, (_, count) in enumerate(valid_sets):
      if count == 0:
        continue
      sprite_id = resolve_recolour_only_id(set_index)
      if sprite_id is None:
        return None
      palette = palettes[set_index] if set_index < len(palettes) else palettes[-1]
      named = isinstance(sprite_id, str) or first_sprite_override is not None
      if named:
        lines.append(f"replace old_sprites_{node.line}_{set_index}({sprite_id}) {{")
      else:
        lines.append(f"replace({sprite_id}) {{")
      for _ in range(count):
        lines.append(format_recolour_sprite(palette))
      lines.append("}")
    return "\n".join(lines)

  total_count = sum(count for _, count in valid_sets)
  if file_nodes and len(file_nodes) == total_count and palettes:
    # Every sprite slot has a base FileSprite; the palettes recolour those
    # sprites instead of alternating with them as replacement slots.
    image_paths = image_file_paths(all_nodes)
    base_infos: list[FileSpriteInfo] = []
    for source in file_nodes:
      sprite, warnings = file_sprite_info(source, image_paths)
      if sprite is None or warnings:
        return None
      if sprite.zoom is not None or sprite.bit_depth != "BIT_DEPTH_8BPP":
        return None
      base_infos.append(sprite)

    filenames = {info.filename for info in base_infos}
    default_filename = next(iter(filenames)) if len(filenames) == 1 else None
    named_override = isinstance(first_sprite_override, str) and default_filename is not None

    def resolve_base_sprite_id(set_index: int) -> int | str | None:
      sprite_id = (
        first_sprite_override if set_index == 0 and first_sprite_override is not None else valid_sets[set_index][0]
      )
      if isinstance(sprite_id, bool) or not isinstance(sprite_id, (int, str)):
        return None
      return sprite_id

    lines = []
    sprite_slot = 0
    for set_index, (_, count) in enumerate(valid_sets):
      if count == 0:
        continue
      sprite_id = resolve_base_sprite_id(set_index)
      if sprite_id is None:
        return None
      palette = palettes[set_index % len(palettes)]
      if named_override:
        lines.append(f'replace old_sprites_{node.line}_{set_index}({sprite_id}, "{default_filename}") {{')
      else:
        lines.append(f"replace({sprite_id}) {{")
      for _ in range(count):
        lines.append(f"    {render_file_sprite(base_infos[sprite_slot], default_filename)}")
        sprite_slot += 1
        lines.append(format_recolour_sprite(palette))
      lines.append("}")
    return "\n".join(lines)

  if len(ordered) != sum(count for _, count in valid_sets):
    return None

  image_paths = image_file_paths(all_nodes)
  infos: list[FileSpriteInfo | bytes] = []
  for kind, value in ordered:
    if kind == "palette":
      infos.append(value)
      continue
    source = value
    assert isinstance(source, Node)
    sprite, warnings = file_sprite_info(source, image_paths)
    if sprite is None or warnings:
      return None
    if sprite.zoom is not None or sprite.bit_depth != "BIT_DEPTH_8BPP":
      return None
    infos.append(sprite)

  filenames = {info.filename for info in infos if isinstance(info, FileSpriteInfo)}
  default_filename = next(iter(filenames)) if len(filenames) == 1 else None

  lines = []
  slot = 0
  for set_index, (_, count) in enumerate(valid_sets):
    if count == 0:
      continue
    sprite_id = resolve_sprite_id(set_index)
    if sprite_id is None:
      return None
    lines.append(f"replace({sprite_id}) {{")
    for _ in range(count):
      entry = infos[slot]
      slot += 1
      if isinstance(entry, bytes):
        lines.append(format_recolour_sprite(entry))
      else:
        lines.append(f"    {render_file_sprite(entry, default_filename)}")
    lines.append("}")
  return "\n".join(lines)


def generate_replace_old_sprites(node, all_nodes, first_sprite_override=None):
  from .node_args import ReplaceOldSpritesArgs

  args: ReplaceOldSpritesArgs = NodeArguments(node).normalized
  sets = args.get("sets")
  if not isinstance(sets, (list, tuple)) or not sets:
    return "/// TODO: ReplaceOldSprites has no decodable sprite sets"

  valid_sets = []
  lines = []
  all_sets_valid = True
  for set_index, entry in enumerate(sets):
    first_sprite = entry[0]
    if first_sprite_override is not None and set_index == 0:
      first_sprite = first_sprite_override
    entry = (first_sprite, entry[1])
    if (
      not isinstance(entry, (list, tuple))
      or len(entry) != 2
      or any(not isinstance(value, (int, str)) or isinstance(value, bool) for value in entry)
      or (isinstance(entry[0], int) and (entry[0] < 0 or isinstance(entry[0], bool)))
      or not isinstance(entry[1], int)
      or entry[1] < 0
    ):
      lines.append(f"/// TODO: Invalid Action A sprite set {entry!r}")
      all_sets_valid = False
      continue
    first_sprite, count = entry
    valid_sets.append((first_sprite, count))

  if not valid_sets:
    return "\n".join(lines)

  if all_sets_valid:
    recolour_output = _generate_recolour_replace_old_sprites(
      node,
      all_nodes,
      valid_sets,
      first_sprite_override,
    )
    if recolour_output is not None:
      return recolour_output

  helpers = sprite_helpers(node, all_nodes)
  image_paths = image_file_paths(all_nodes)
  zoom_groups = {}
  for helper_index, helper in enumerate(helpers, start=1):
    if helper.kind != "FileSprite":
      continue
    sprite, warnings = file_sprite_info(helper, image_paths)
    for warning in warnings:
      lines.append(f"/// TODO: {warning}")
    if sprite is None:
      continue
    zoom_groups.setdefault((sprite.zoom, sprite.bit_depth), []).append(sprite)

  expected_count = sum(count for _, count in valid_sets)
  base_key = (None, "BIT_DEPTH_8BPP")
  zoom_groups.setdefault(base_key, [])
  for (zoom, bit_depth), sprites in zoom_groups.items():
    if len(sprites) != expected_count:
      zoom_label = zoom or "ZOOM_NORMAL"
      lines.append(
        f"/// TODO: Action A declares {expected_count} sprites per "
        f"zoom/depth, but {len(sprites)} FileSprite entries were found "
        f"for {zoom_label}/{bit_depth}."
      )

  base_sprites = zoom_groups.get(base_key, [])
  complete_base_sets = set()
  sprite_offset = 0
  for set_index, (first_sprite, count) in enumerate(valid_sets):
    sprite_set = list(base_sprites[sprite_offset : sprite_offset + count])
    sprite_offset += count
    if len(sprite_set) < count:
      lines.append(
        f"/// TODO: Action A set starting at {first_sprite} is missing "
        f"{count - len(sprite_set)} normal 8bpp FileSprite entries; "
        "missing replacements were omitted."
      )
    if (
      generate_old_sprite_set(
        f"old_sprites_{node.line}_{set_index}",
        first_sprite,
        sprite_set,
        None,
        "BIT_DEPTH_8BPP",
        lines,
      )
      and len(sprite_set) == count
    ):
      complete_base_sets.add(set_index)

  for (zoom, bit_depth), sprites in zoom_groups.items():
    if (zoom, bit_depth) == base_key:
      continue
    sprite_offset = 0
    for set_index, (_, count) in enumerate(valid_sets):
      sprite_set = list(sprites[sprite_offset : sprite_offset + count])
      sprite_offset += count
      if len(sprite_set) != count:
        lines.append(
          f"/// TODO: Skipping incomplete alternative sprite set {set_index} for {zoom or 'ZOOM_NORMAL'}/{bit_depth}."
        )
        continue
      if set_index not in complete_base_sets:
        lines.append(
          f"/// TODO: Cannot attach alternative sprites for set {set_index} without a complete normal 8bpp replacement."
        )
        continue
      generate_old_sprite_set(
        f"old_sprites_{node.line}_{set_index}",
        valid_sets[set_index][0],
        sprite_set,
        zoom,
        bit_depth,
        lines,
      )

  return mark_generator_comments("\n".join(lines))
