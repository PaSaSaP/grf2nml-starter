"""Generowanie sprite'ów, układów (layouts) i zamian starych sprite'ów (Action A)."""

import ast
import json
import logging
import re
from dataclasses import dataclass
from pathlib import Path

from .ast_helpers import _integer_expression, _expression_value, _ast_integer, _signed_byte
from .comments import _mark_generator_comments, _feature
from .constants import GLOBAL_SPRITE_NAMES, SOURCE_ZOOM_LEVELS, SPRITE_PALETTE_NAMES
from .expressions import _format_contextual_constant
from ..project_logging import get_logger
from ..parser import Node, get_arguments

logger = get_logger("sprites")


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


@dataclass(frozen=True)
class _LayoutField:
    """Opisuje pole modyfikowalne w ExtendedSpriteLayout.

    part_index: -1 dla ground, >=0 dla indeksu buildingu.
    field_name: nazwa pola NML ("sprite", "xoffset", "yoffset", "zoffset",
        "x_pixel_offset", "y_pixel_offset").
    byte_offset: offset bajtu od począćku Action2 (z nagłówkiem).
    size: rozmiar pola w bajtach.
    """

    part_index: int
    field_name: str
    byte_offset: int
    size: int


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


def _sprite_ref_output(
    sprite_node: ast.AST,
    feature: str | None,
    layout: Node,
    all_nodes: list[Node],
    part_kind: str,
    image_paths: dict[str, str] | None = None,
    action1_index: list[_Action1Entry] | None = None,
) -> tuple[str | None, list[str], list[str]]:
    if not (
        isinstance(sprite_node, ast.Call)
        and isinstance(sprite_node.func, ast.Name)
        and sprite_node.func.id == "SpriteRef"
    ):
        return ast.unparse(sprite_node), [], []

    fields = _keyword_values(sprite_node)
    id_node = fields.get("id")
    if id_node is None:
        return None, [], ["SpriteRef is missing its id"]

    is_global_node = fields.get("is_global")
    if not (
        isinstance(is_global_node, ast.Constant)
        and type(is_global_node.value) is bool
    ):
        return None, [], ["SpriteRef has no decodable is_global flag"]
    is_global = is_global_node.value
    sprite_id = _integer_expression(id_node)
    if is_global:
        sprite = (
            GLOBAL_SPRITE_NAMES.get(
                sprite_id,
                _format_contextual_constant(
                    sprite_id, "ground_sprite", str(sprite_id)
                ),
            )
            if sprite_id is not None
            else ast.unparse(id_node)
        )
    else:
        if sprite_id is None:
            return None, [], [
                f"Cannot resolve non-global SpriteRef id {ast.unparse(id_node)!r}"
            ]
        sprite, error = _action1_sprite_reference(
            sprite_id,
            feature,
            layout,
            all_nodes,
            action1_index,
        )
        if error is not None:
            return None, [], [error]

    def boolean_field(name: str, default: bool) -> bool | None:
        value = fields.get(name)
        if value is None:
            return default
        if isinstance(value, ast.Constant) and type(value.value) is bool:
            return value.value
        return None

    use_recolour = boolean_field("use_recolour", False)
    always_transparent = boolean_field("always_transparent", False)
    no_transparent = boolean_field("no_transparent", False)
    if None in {use_recolour, always_transparent, no_transparent}:
        return None, [], ["SpriteRef has an undecodable transparency/recolour flag"]
    if use_recolour and always_transparent:
        return None, [], [
            "SpriteRef cannot request both remapping and transparent recolouring"
        ]

    properties = []
    if no_transparent and part_kind != "ground":
        properties.append("always_draw: 1;")
    if use_recolour or always_transparent:
        mode = (
            "RECOLOUR_TRANSPARENT"
            if always_transparent
            else "RECOLOUR_REMAP"
        )
        palette_node = fields.get("pal")
        palette_id = _integer_expression(palette_node) if palette_node is not None else 0
        palette = (
            SPRITE_PALETTE_NAMES.get(
                palette_id,
                _format_contextual_constant(
                    palette_id, "palette", str(palette_id)
                ),
            )
            if palette_id is not None
            else ast.unparse(palette_node)
        )
        properties.extend(
            [
                f"recolour_mode: {mode};",
                f"palette: {palette};",
            ]
        )

    supported_fields = {
        "id",
        "pal",
        "is_global",
        "use_recolour",
        "always_transparent",
        "no_transparent",
    }
    warnings = [
        f"Unsupported SpriteRef option {name!r}"
        for name in fields
        if name not in supported_fields
    ]
    return sprite, properties, warnings


def _layout_fields(node: ast.AST) -> dict[str, ast.AST] | None:
    fields = _dict_values(node)
    if fields is not None:
        return fields
    if (
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id == "SpriteRef"
    ):
        return {"sprite": node}
    return None


def _calculate_extended_layout_fields(node: Node) -> list[_LayoutField]:
    """Oblicza offsety pól modyfikowalnych w ExtendedSpriteLayout.

    Przechodzi przez wszystkie buildingi po kolei, wyliczając rzeczywisty
    początek następnego wpisu. Nie zakłada, że wszystkie buildingi mają
    ten sam rozmiar. Ground sprite zawsze zajmuje 4 bajty od offsetu 4.
    """
    arguments = _keyword_values(node.call)
    fields: list[_LayoutField] = []

    # Nagłówek: offsety 0-3 (Action 02, feature, set ID, liczba sprite'ów).
    # Ground sprite: offsety 4-7 (4 bajty).
    ground_node = arguments.get("ground")
    if ground_node is not None:
        fields.append(
            _LayoutField(part_index=-1, field_name="sprite", byte_offset=4, size=4)
        )

    # Buildingi zaczynają się od offsetu 8.
    current_offset = 8
    buildings_node = arguments.get("buildings")
    if isinstance(buildings_node, (ast.List, ast.Tuple)):
        for building_index, building_node in enumerate(buildings_node.elts):
            building_fields = _layout_fields(building_node)
            if building_fields is None or "sprite" not in building_fields:
                current_offset += 10
                continue

            # Pole sprite: 4 bajty od current_offset.
            fields.append(
                _LayoutField(
                    part_index=building_index,
                    field_name="sprite",
                    byte_offset=current_offset,
                    size=4,
                )
            )

            if "pixel_offset" in building_fields:
                # Wariant B: sprite(4) + x_pixel(1) + y_pixel(1) + 0x80(1) = 7 bajtów.
                # Pixel offsety mapują się na xoffset/yoffset w NML.
                fields.append(
                    _LayoutField(
                        part_index=building_index,
                        field_name="xoffset",
                        byte_offset=current_offset + 4,
                        size=1,
                    )
                )
                fields.append(
                    _LayoutField(
                        part_index=building_index,
                        field_name="yoffset",
                        byte_offset=current_offset + 5,
                        size=1,
                    )
                )
                current_offset += 7
            else:
                # Wariant A: sprite(4) + x(1) + y(1) + z(1) + xext(1) + yext(1) + zext(1) = 10 bajtów.
                fields.append(
                    _LayoutField(
                        part_index=building_index,
                        field_name="xoffset",
                        byte_offset=current_offset + 4,
                        size=1,
                    )
                )
                fields.append(
                    _LayoutField(
                        part_index=building_index,
                        field_name="yoffset",
                        byte_offset=current_offset + 5,
                        size=1,
                    )
                )
                fields.append(
                    _LayoutField(
                        part_index=building_index,
                        field_name="zoffset",
                        byte_offset=current_offset + 6,
                        size=1,
                    )
                )
                # Extenty przy +7, +8, +9 nie są modyfikowalne (muszą być
                # stałymi znanymi w czasie kompilacji).
                current_offset += 10

    return fields


def _modify_field_expression(
    field_name: str,
    modification: dict,
    original_value: str | None = None,
) -> str | None:
    """Wygeneruj wyrażenie NML dla zmodyfikowanego pola.

    Zwraca None, gdy modyfikacja nie może być bezpiecznie odwzorowana.
    """

    num = modification.get("num")
    size = modification.get("size", 0)
    is_add = bool(size & 0x80)
    actual_size = size & 0x7F

    if not isinstance(num, int) or isinstance(num, bool):
        return None

    param_ref = f"param[0x{num:02X}]"

    # Pole sprite ma 4 bajty, ale dolne 16 bitów to numer sprite'a
    # (bity 0-13) oraz flagi trybu rysowania (bity 14-15). Ponieważ
    # numery sprite'ów są mniejsze niż 0x4000, bity 14-15 pozostają
    # zerowe, więc modyfikacja 2-bajtowa (dolne 16 bitów) jest bezpieczna.
    if field_name == "sprite":
        if actual_size == 4:
            if is_add:
                return None
            return param_ref
        if actual_size == 2:
            if is_add:
                if original_value is None:
                    return None
                return f"{original_value} + {param_ref}"
            return param_ref
        return None

    # Pola offset/pixel mają 1 bajt. Pixel offsety z wariantu B mapują się
    # na xoffset/yoffset w NML, więc są obsługiwane pod tymi samymi kluczami.
    if field_name in {"xoffset", "yoffset", "zoffset"}:
        if actual_size != 1:
            return None
        if is_add:
            if original_value is None:
                return None
            return f"({original_value}) + {param_ref}"
        return param_ref

    return None


def _layout_tuple(node: ast.AST, count: int) -> list[str] | None:
    if not isinstance(node, (ast.Tuple, ast.List)) or len(node.elts) != count:
        return None
    if any(
        isinstance(value, ast.Constant) and value.value is None
        for value in node.elts
    ):
        return None
    return [ast.unparse(value) for value in node.elts]


def _render_layout_part(
    part_kind: str,
    part_node: ast.AST,
    feature: str | None,
    layout: Node,
    all_nodes: list[Node],
    warnings: list[str],
    image_paths: dict[str, str] | None = None,
    action1_index: list[_Action1Entry] | None = None,
    field_mods: dict[str, dict] | None = None,
) -> list[str] | None:
    fields = _layout_fields(part_node)
    if fields is None:
        warnings.append(f"Cannot decode {part_kind} sprite definition")
        return None

    sprite_node = fields.get("sprite")
    if sprite_node is None:
        warnings.append(f"{part_kind} sprite definition has no sprite")
        return None
    sprite, sprite_properties, sprite_warnings = _sprite_ref_output(
        sprite_node,
        feature,
        layout,
        all_nodes,
        part_kind,
        image_paths,
        action1_index,
    )
    warnings.extend(sprite_warnings)
    if sprite is None:
        return None

    # Apply sprite modification if present and supported.
    sprite_mod = field_mods.get("sprite") if field_mods else None
    sprite_override: str | None = None
    if sprite_mod is not None:
        sprite_override = _modify_field_expression("sprite", sprite_mod, sprite)
        if sprite_override is None:
            warnings.append(
                f"ModifySprites: unsupported sprite modification at "
                f"line {layout.line}"
            )

    if sprite_override is not None:
        lines = [f"    {part_kind} {{", f"        sprite: {sprite_override};"]
        sprite_properties = []
    else:
        lines = [f"    {part_kind} {{", f"        sprite: {sprite};"]
    coordinate_fields = {
        "offset": ("xoffset", "yoffset", "zoffset"),
        "extent": ("xextent", "yextent", "zextent"),
        "pixel_offset": ("xoffset", "yoffset"),
    }
    allowed_fields = {"sprite"}
    for source_name, target_names in coordinate_fields.items():
        values_node = fields.get(source_name)
        if values_node is None:
            continue
        allowed_fields.add(source_name)
        if source_name == "pixel_offset" and part_kind != "childsprite":
            warnings.append(
                f"pixel_offset is only supported for child sprites (line {layout.line})"
            )
            return None
        if source_name in {"offset", "extent"} and part_kind != "building":
            warnings.append(
                f"{source_name} is only supported for building sprites "
                f"(line {layout.line})"
            )
            return None
        values = _layout_tuple(values_node, len(target_names))
        if values is None:
            warnings.append(
                f"Cannot decode {source_name} for {part_kind} sprite "
                f"(line {layout.line})"
            )
            return None
        if source_name == "offset":
            signed_values = []
            for index, (value_node, value) in enumerate(
                zip(values_node.elts, values)
            ):
                if index < 2:
                    integer = _integer_expression(value_node)
                    if integer is not None:
                        value = str(_signed_byte(integer))
                signed_values.append(value)
            values = signed_values
        for target_name, value in zip(target_names, values):
            field_mod = field_mods.get(target_name) if field_mods else None
            override: str | None = None
            if field_mod is not None:
                override = _modify_field_expression(
                    target_name, field_mod, value
                )
                if override is None:
                    warnings.append(
                        f"ModifySprites: unsupported {target_name} "
                        f"modification at line {layout.line}"
                    )
            lines.append(
                f"        {target_name}: {override if override is not None else value};"
            )

    for name in fields:
        if name not in allowed_fields:
            warnings.append(
                f"Unsupported {part_kind} sprite option {name!r} "
                f"(line {layout.line})"
            )
    lines.extend(f"        {prop}" for prop in sprite_properties)
    lines.append("    }")
    return lines


def _is_empty_basic_building(part_node: ast.AST) -> bool:
    fields = _layout_fields(part_node)
    if fields is None or "sprite" not in fields:
        return False
    sprite_node = fields["sprite"]
    if not (
        isinstance(sprite_node, ast.Call)
        and isinstance(sprite_node.func, ast.Name)
        and sprite_node.func.id == "SpriteRef"
    ):
        return False
    sprite_fields = _keyword_values(sprite_node)
    sprite_id = _integer_expression(sprite_fields.get("id", ast.Constant(None)))
    is_global = sprite_fields.get("is_global")
    return (
        sprite_id == 0
        and isinstance(is_global, ast.Constant)
        and is_global.value is True
    )


def generate_action1(node: Node, all_nodes: list[Node]) -> str:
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


def _sprite_helper_is_consumed(node: Node, all_nodes: list[Node]) -> bool:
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


def generate_sprite_layout(
    node: Node,
    all_nodes: list[Node],
    object_new_names: dict[str, str] | None = None,
    modify_sprites: list[dict] | None = None,
) -> str:
    arguments = _keyword_values(node.call)
    feature_node = arguments.get("feature")
    feature = ast.unparse(feature_node) if feature_node is not None else None
    if node.name is not None:
        layout_name = node.name
    else:
        ref_id = arguments.get("ref_id")
        suffix = ast.unparse(ref_id) if ref_id is not None else str(node.line)
        safe_suffix = re.sub(r"\W", "_", suffix)
        layout_name = f"sprite_layout_{safe_suffix}"
        if layout_name[-1].isdigit() and not layout_name[0].isalpha():
            layout_name = f"_{layout_name}"

    if object_new_names and node.name is not None and node.name in object_new_names:
        layout_name = object_new_names[node.name]

    warnings = []
    image_paths = _image_file_paths(all_nodes)
    action1_index = _build_action1_index(all_nodes, image_paths)
    ground_node = arguments.get("ground")
    if ground_node is None:
        return f"/// TODO: Sprite layout {layout_name} has no ground sprite"

    # Oblicz offsety pól dla ExtendedSpriteLayout i dopasuj modyfikacje.
    ground_mods: dict[str, dict] = {}
    building_mods: dict[int, dict[str, dict]] = {}
    unmatched_offsets: list[int] = []

    if (
        node.kind == "ExtendedSpriteLayout"
        and modify_sprites
    ):
        layout_fields = _calculate_extended_layout_fields(node)
        for mod in modify_sprites:
            offset = mod.get("offset")
            if not isinstance(offset, int) or isinstance(offset, bool):
                continue
            matching_field = None
            for field in layout_fields:
                if field.byte_offset == offset:
                    matching_field = field
                    break
            if matching_field is None:
                unmatched_offsets.append(offset)
                continue
            if matching_field.part_index == -1:
                ground_mods[matching_field.field_name] = mod
            else:
                building_mods.setdefault(
                    matching_field.part_index, {}
                )[matching_field.field_name] = mod

    for offset in unmatched_offsets:
        warnings.append(
            f"ModifySprites: offset {offset} does not match any field in "
            f"ExtendedSpriteLayout (line {node.line})"
        )

    ground = _render_layout_part(
        "ground",
        ground_node,
        feature,
        node,
        all_nodes,
        warnings,
        image_paths,
        action1_index,
        field_mods=ground_mods or None,
    )
    if ground is None:
        return "\n".join(f"/// TODO: {warning}" for warning in warnings)

    parts = [ground]
    if node.kind == "BasicSpriteLayout":
        building_node = arguments.get("building")
        if (
            building_node is not None
            and not (
                isinstance(building_node, ast.Constant)
                and building_node.value is None
            )
            and not _is_empty_basic_building(building_node)
        ):
            building = _render_layout_part(
                "building",
                building_node,
                feature,
                node,
                all_nodes,
                warnings,
                image_paths,
                action1_index,
            )
            if building is not None:
                parts.append(building)
    else:
        buildings_node = arguments.get("buildings")
        if isinstance(buildings_node, (ast.List, ast.Tuple)):
            building_list = list(buildings_node.elts)
            logger.debug(
                "SpriteLayout %s: processing %d buildings",
                layout_name,
                len(building_list),
            )
            for building_index, building_node in enumerate(building_list):
                fields = _layout_fields(building_node)
                if fields is None:
                    warnings.append(
                        f"Cannot decode extended building sprite (line {node.line})"
                    )
                    continue
                part_kind = (
                    "childsprite" if "pixel_offset" in fields else "building"
                )
                mods = building_mods.get(building_index)
                building = _render_layout_part(
                    part_kind,
                    building_node,
                    feature,
                    node,
                    all_nodes,
                    warnings,
                    image_paths,
                    action1_index,
                    field_mods=mods or None,
                )
                if building is not None:
                    parts.append(building)
        elif buildings_node is not None:
            warnings.append(
                f"Cannot decode extended building sprites (line {node.line})"
            )

    supported_arguments = {
        "feature",
        "ref_id",
        "ground",
        "building",
        "buildings",
    }
    warnings.extend(
        f"Unsupported {node.kind} option {name!r} (line {node.line})"
        for name in arguments
        if name not in supported_arguments
    )
    lines = [f"spritelayout {layout_name} {{"]
    for part in parts:
        lines.extend(part)
    lines.append("}")
    return _mark_generator_comments(
        "\n".join(
            [*(f"/// TODO: {warning}" for warning in warnings), *lines]
        )
    )


def generate_replace_old_sprites(
    node: Node,
    all_nodes: list[Node],
    first_sprite_override: str | None = None,
) -> str:
    sets = get_arguments(node).get("sets")
    if not isinstance(sets, (list, tuple)) or not sets:
        return "/// TODO: ReplaceOldSprites has no decodable sprite sets"

    valid_sets = []
    lines = ["/// NFO Action A sprite replacements."]
    for set_index, entry in enumerate(sets):
        first_sprite = entry[0]
        if first_sprite_override is not None and set_index == 0:
            first_sprite = first_sprite_override
        entry = (first_sprite, entry[1])
        if (
            not isinstance(entry, (list, tuple))
            or len(entry) != 2
            or any(
                not isinstance(value, (int, str)) or isinstance(value, bool)
                for value in entry
            )
            or (
                isinstance(entry[0], int)
                and (entry[0] <= 0 or isinstance(entry[0], bool))
            )
            or not isinstance(entry[1], int)
            or entry[1] < 0
        ):
            lines.append(f"/// TODO: Invalid Action A sprite set {entry!r}")
            continue
        first_sprite, count = entry
        valid_sets.append((first_sprite, count))

    if not valid_sets:
        return "\n".join(lines)

    helpers = _sprite_helpers(node, all_nodes)
    image_paths = _image_file_paths(all_nodes)
    zoom_groups: dict[tuple[str | None, str], list[FileSpriteInfo]] = {}
    logger.debug(
        "ReplaceOldSprites %s: processing %d helpers, %d valid sets",
        node.line,
        len(helpers),
        len(valid_sets),
    )
    for helper_index, helper in enumerate(helpers, start=1):
        if helper.kind != "FileSprite":
            continue
        sprite, warnings = _file_sprite_info(helper, image_paths)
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
        sprite_set = list(base_sprites[sprite_offset:sprite_offset + count])
        sprite_offset += count
        if len(sprite_set) < count:
            lines.append(
                f"/// TODO: Action A set starting at {first_sprite} is missing "
                f"{count - len(sprite_set)} normal 8bpp FileSprite entries; "
                "missing replacements were omitted."
            )
        if _generate_old_sprite_set(
            f"old_sprites_{node.line}_{set_index}",
            first_sprite,
            sprite_set,
            None,
            "BIT_DEPTH_8BPP",
            lines,
        ) and len(sprite_set) == count:
            complete_base_sets.add(set_index)

    for (zoom, bit_depth), sprites in zoom_groups.items():
        if (zoom, bit_depth) == base_key:
            continue
        sprite_offset = 0
        for set_index, (_, count) in enumerate(valid_sets):
            sprite_set = list(sprites[sprite_offset:sprite_offset + count])
            sprite_offset += count
            if len(sprite_set) != count:
                lines.append(
                    f"/// TODO: Skipping incomplete alternative sprite set "
                    f"{set_index} for {zoom or 'ZOOM_NORMAL'}/{bit_depth}."
                )
                continue
            if set_index not in complete_base_sets:
                lines.append(
                    f"/// TODO: Cannot attach alternative sprites for set "
                    f"{set_index} without a complete normal 8bpp replacement."
                )
                continue
            _generate_old_sprite_set(
                f"old_sprites_{node.line}_{set_index}",
                valid_sets[set_index][0],
                sprite_set,
                zoom,
                bit_depth,
                lines,
            )

    return _mark_generator_comments("\n".join(lines))


def _build_spriteset_index(
    all_nodes: list[Node],
    before_index: int | None = None,
) -> dict[tuple[str, int], list[FileSpriteInfo]]:
    """Buduje indeks sprite'ów z poprzednich definicji SpriteSet.

    Zwraca mapowanie (feature, count) -> lista FileSpriteInfo.
    Domyślnie używa wszystkich węzłów, ale można ograniczyć do
    węzłów przed wskazanym indeksem.
    """
    if before_index is None:
        before_index = len(all_nodes)

    index: dict[tuple[str, int], list[FileSpriteInfo]] = {}
    image_paths = _image_file_paths(all_nodes)
    for position, node in enumerate(all_nodes[:before_index]):
        if node.kind != "SpriteSet":
            continue
        args = get_arguments(node)
        feature_node = args.get("feature", "UNKNOWN")
        feature = _feature(feature_node) if feature_node is not None else "UNKNOWN"
        count = args.get("count", 0)
        key = (feature, count)
        index[key] = []
        helpers = _sprite_helpers(node, all_nodes)
        for helper in helpers:
            if helper.kind != "FileSprite":
                continue
            sprite, _ = _file_sprite_info(helper, image_paths)
            if sprite is not None:
                index[key].append(sprite)
    return index


def generate_spriteset_for_layout(
    node: Node,
    all_nodes: list[Node],
    position: int | None = None,
) -> str:
    """Generuje blok spriteset dla GenericSpriteLayout na podstawie
    poprzedniej definicji SpriteSet dla tego samego feature."""
    args = get_arguments(node)
    feature_node = args.get("feature")
    feature = _feature(feature_node) if feature_node is not None else None
    ref_id = args.get("ref_id", 0)

    if feature is None:
        return "// TODO: GenericSpriteLayout has no decodable feature"

    if position is None:
        try:
            position = all_nodes.index(node)
        except ValueError:
            position = len(all_nodes)

    index = _build_spriteset_index(all_nodes, before_index=position)

    # Szukamy ostatniego SpriteSet dla tego feature.
    matching_key = None
    for key in index:
        if key[0] == feature:
            matching_key = key

    if matching_key is None:
        return f"/// TODO: No preceding SpriteSet for feature {feature}"

    sprites = index[matching_key]
    if not sprites:
        return f"/// TODO: SpriteSet for feature {feature} has no FileSprite entries"

    filenames = {sprite.filename for sprite in sprites}
    default_filename = next(iter(filenames)) if len(filenames) == 1 else None
    layout_name = node.name or f"spriteset_{ref_id}"

    x_width = max(len(sprite.coordinates[0]) for sprite in sprites)
    offset_width = max(
        max(len(sprite.xofs), len(sprite.yofs)) for sprite in sprites
    )
    lines = [f'spriteset({layout_name}) {{']
    if default_filename is not None:
        lines[0] = f'spriteset({layout_name}, {json.dumps(default_filename)}) {{'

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
