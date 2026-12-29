"""Generowanie Action1, indeksowanie i referencje sprite'ów."""

import ast
import json
import re
from dataclasses import dataclass
from pathlib import Path

from .comments import _mark_generator_comments, generate_stub
from ..project_logging import get_logger
from .ast_helpers import _integer_expression, _expression_value, _ast_integer, _signed_byte
from .constants import GLOBAL_SPRITE_NAMES, SOURCE_ZOOM_LEVELS, SPRITE_PALETTE_NAMES
from .sprite_files import (
    FileSpriteInfo,
    _file_sprite_info,
    _image_file_paths,
    _render_file_sprite,
    _sprite_helpers,
    _keyword_values,
)

logger = get_logger("sprites")


@dataclass(frozen=True)
class _Action1Entry:
    node: object
    feature: str | None
    line: int
    first_set: int
    set_count: int
    sprite_count: int
    spriteset_name: str | None


def _action1_counts(node):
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


def _spriteset_name(filename):
    name = re.sub(r"\W", "_", Path(filename).stem)
    if not name or name[0].isdigit():
        name = f"_{name}"
    return f"{name}_sprites"


def _action1_spriteset_name(node, all_nodes, image_paths=None):
    if image_paths is None:
        image_paths = _image_file_paths(all_nodes)
    for helper in _sprite_helpers(node, all_nodes):
        if helper.kind != "FileSprite":
            continue
        sprite, _ = _file_sprite_info(helper, image_paths)
        if sprite is not None:
            return _spriteset_name(sprite.filename)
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


def _action1_sprite_reference(
    sprite_id,
    feature,
    layout,
    all_nodes,
    action1_index=None,
):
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


def _render_spriteset_sprite(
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


def generate_action1(node, all_nodes):
    counts = _action1_counts(node)
    if counts is None:
        from .comments import generate_stub

        return generate_stub(node)
    set_count, sprite_count = counts

    helpers = _sprite_helpers(node, all_nodes)
    file_sprite_nodes = [helper for helper in helpers if helper.kind == "FileSprite"]

    if not file_sprite_nodes:
        return "/// TODO: Action1 has no associated FileSprite entries"

    lines = []
    image_paths = _image_file_paths(all_nodes)
    sprites = []
    logger.debug(
        "Action1 %s: processing %d FileSprite helpers",
        node.name or node.line,
        len(file_sprite_nodes),
    )
    for helper in file_sprite_nodes:
        sprite, warnings = _file_sprite_info(helper, image_paths)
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
            f"/// TODO: Action1 declares {expected_count} sprites, "
            f"but {len(sprites)} usable FileSprite entries were found."
        )
    if not sprites:
        return "\n".join(lines)

    filenames = {sprite.filename for sprite in sprites}
    default_filename = next(iter(filenames)) if len(filenames) == 1 else None
    name = _spriteset_name(sprites[0].filename)
    parameters = [name]
    if default_filename is not None:
        parameters.append(json.dumps(default_filename))
    lines.append(f"spriteset({', '.join(parameters)}) {{")

    x_width = max(len(sprite.coordinates[0]) for sprite in sprites)
    offset_width = max(
        max(len(sprite.xofs), len(sprite.yofs))
        for sprite in sprites
    )
    for sprite in sprites:
        lines.append(
            "    "
            + _render_spriteset_sprite(
                sprite,
                default_filename,
                x_width,
                offset_width,
            )
        )
    lines.append("}")
    return _mark_generator_comments("\n".join(lines))


def _sprite_helper_is_consumed(node, all_nodes):
    for candidate in all_nodes:
        if (
            candidate.kind not in {"Action1", "ReplaceOldSprites"}
            or candidate.line >= node.line
        ):
            continue
        if candidate.kind == "Action1":
            if _action1_counts(candidate) is None:
                continue
        helpers = _sprite_helpers(candidate, all_nodes)
        if any(helper is node for helper in helpers):
            return True
    return False
