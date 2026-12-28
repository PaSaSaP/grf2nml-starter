"""Sprite helpers moved out of sprites.py (file/Action1 sprites and legacy replacements)."""

from ..parser import Node, get_arguments

from pathlib import Path

from .constants import GLOBAL_SPRITE_NAMES, SOURCE_ZOOM_LEVELS, SPRITE_PALETTE_NAMES

from .ast_helpers import _integer_expression, _expression_value, _ast_integer, _signed_byte

import ast

from dataclasses import dataclass

from ..parser import Node, get_arguments

import json

import re

@dataclass(frozen=True)
class _Action1Entry:
    """Wstępnie obliczone informacje o węźle Action1 dla szybkiego wyszukiwania."""
    node: Node
    feature: str | None
    line: int
    first_set: int
    set_count: int
    sprite_count: int
    spriteset_name: str | None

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

def _sprite_helpers(node: Node, all_nodes: list[Node]) -> list[Node]:
    node_index = next(
        (index for index, candidate in enumerate(all_nodes) if candidate is node),
        None,
    )
    if node_index is None:
        return []

    helpers = []
    for candidate in all_nodes[node_index + 1:]:
        if candidate.kind == "Comment":
            continue
        if candidate.kind not in {"ImageFile", "FileSprite"}:
            break
        helpers.append(candidate)
    return helpers

def _image_file_paths(nodes: list[Node]) -> dict[str, str]:
    image_paths = {}
    for node in nodes:
        if node.kind != "ImageFile" or node.name is None or not node.call.args:
            continue
        path_node = node.call.args[0]
        if isinstance(path_node, ast.Constant) and isinstance(path_node.value, str):
            image_paths[node.name] = path_node.value
    return image_paths

def _file_sprite_info(
    node: Node,
    image_paths: dict[str, str],
) -> tuple[FileSpriteInfo | None, list[str]]:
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

    keyword_nodes = {
        keyword.arg: keyword.value
        for keyword in call.keywords
        if keyword.arg is not None
    }

    def value_text(value: ast.AST | None, fallback: str) -> str:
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

def _render_file_sprite(
    sprite: FileSpriteInfo,
    default_filename: str | None,
) -> str:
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

def _generate_old_sprite_set(
    block_name: str,
    first_sprite: str | int,
    sprites: list[FileSpriteInfo],
    zoom: str | None,
    bit_depth: str,
    lines: list[str],
) -> bool:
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
        lines.append(f"    {_render_file_sprite(sprite, default_filename)}")
    lines.append("}")
    return True

def _render_spriteset_sprite(
    sprite: FileSpriteInfo,
    default_filename: str | None,
    x_width: int,
    offset_width: int,
) -> str:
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

def _action1_counts(node: Node) -> tuple[int, int] | None:
    arguments = get_arguments(node)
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

def _spriteset_name(filename: str) -> str:
    name = re.sub(r"\W", "_", Path(filename).stem)
    if not name or name[0].isdigit():
        name = f"_{name}"
    return f"{name}_sprites"

def _action1_spriteset_name(
    node: Node,
    all_nodes: list[Node],
    image_paths: dict[str, str] | None = None,
) -> str | None:
    if image_paths is None:
        image_paths = _image_file_paths(all_nodes)
    for helper in _sprite_helpers(node, all_nodes):
        if helper.kind != "FileSprite":
            continue
        sprite, _ = _file_sprite_info(helper, image_paths)
        if sprite is not None:
            return _spriteset_name(sprite.filename)
    return None

def _build_action1_index(
    all_nodes: list[Node],
    image_paths: dict[str, str],
) -> list[_Action1Entry]:
    """Buduje wstępnie obliczony indeks węzłów Action1.

    Unika wielokrotnego skanowania all_nodes, wywoływania _keyword_values
    i get_arguments dla każdego odwołania do SpriteRef.
    """
    entries: list[_Action1Entry] = []
    for node in all_nodes:
        if node.kind != "Action1":
            continue
        arguments = _keyword_values(node.call)
        candidate_feature = arguments.get("feature")
        feature = (
            ast.unparse(candidate_feature) if candidate_feature is not None else None
        )
        counts = _action1_counts(node)
        if counts is None:
            continue
        set_count, sprite_count = counts
        first_set_node = arguments.get("first_set")
        if (
            first_set_node is None
            or isinstance(first_set_node, ast.Constant)
            and first_set_node.value is None
        ):
            first_set = 0
        else:
            first_set = _integer_expression(first_set_node)
            if first_set is None:
                continue
        spriteset_name = _action1_spriteset_name(node, all_nodes, image_paths)
        entries.append(
            _Action1Entry(
                node=node,
                feature=feature,
                line=node.line,
                first_set=first_set,
                set_count=set_count,
                sprite_count=sprite_count,
                spriteset_name=spriteset_name,
            )
        )
    return entries

def _keyword_values(call: ast.Call) -> dict[str, ast.AST]:
    return {
        keyword.arg: keyword.value
        for keyword in call.keywords
        if keyword.arg is not None
    }

def _dict_values(node: ast.AST) -> dict[str, ast.AST] | None:
    if not isinstance(node, ast.Dict):
        return None
    result = {}
    for key, value in zip(node.keys, node.values):
        if isinstance(key, ast.Constant) and isinstance(key.value, str):
            result[key.value] = value
    return result

def _action1_sprite_reference(
    sprite_id: int,
    feature: str | None,
    layout: Node,
    all_nodes: list[Node],
    action1_index: list[_Action1Entry] | None = None,
) -> tuple[str | None, str | None]:
    matches = []
    if action1_index is not None:
        for entry in action1_index:
            if entry.line >= layout.line:
                continue
            if feature is not None and entry.feature != feature:
                continue
            if entry.first_set <= sprite_id < entry.first_set + entry.set_count:
                matches.append(
                    (entry.line, entry.node, entry.first_set, entry.sprite_count)
                )
    else:
        for candidate in all_nodes:
            if candidate.kind != "Action1" or candidate.line >= layout.line:
                continue
            arguments = _keyword_values(candidate.call)
            candidate_feature = arguments.get("feature")
            if feature is not None and (
                candidate_feature is None
                or ast.unparse(candidate_feature) != feature
            ):
                continue
            counts = _action1_counts(candidate)
            if counts is None:
                continue
            set_count, sprite_count = counts
            first_set_node = arguments.get("first_set")
            if (
                first_set_node is None
                or isinstance(first_set_node, ast.Constant)
                and first_set_node.value is None
            ):
                first_set = 0
            else:
                first_set = _integer_expression(first_set_node)
                if first_set is None:
                    continue
            if first_set <= sprite_id < first_set + set_count:
                matches.append((candidate.line, candidate, first_set, sprite_count))

    if not matches:
        feature_label = f" for {feature}" if feature is not None else ""
        return None, (
            f"Cannot resolve non-global SpriteRef id {sprite_id}{feature_label} "
            "to a preceding Action1 spriteset."
        )

    _, action1, first_set, sprite_count = max(matches, key=lambda match: match[0])
    if action1_index is not None:
        spriteset_name = next(
            (
                entry.spriteset_name
                for entry in action1_index
                if entry.node is action1
            ),
            None,
        )
    else:
        spriteset_name = _action1_spriteset_name(action1, all_nodes)
    if spriteset_name is None:
        return None, f"Action1 spriteset containing id {sprite_id} has no usable FileSprite."

    sprite_index = (sprite_id - first_set) * sprite_count
    if sprite_count == 1:
        index_expression = str(sprite_index)
    elif sprite_count == 2:
        index_expression = (
            f"{sprite_index} + (construction_state == 3 ? 1 : 0)"
        )
    elif sprite_count == 3:
        index_expression = (
            f"{sprite_index} + "
            "(construction_state == 0 ? 0 : "
            "(construction_state == 3 ? 2 : 1))"
        )
    else:
        index_expression = f"{sprite_index} + construction_state"
    return f"{spriteset_name}({index_expression})", None
