"""Generowanie i formatowanie sprite layoutów."""

import ast
import json
import re
from dataclasses import dataclass

from .comments import _mark_generator_comments, _feature
from ..parser import Node, NodeArguments
from .node_args import SpriteLayoutArgs, SpriteSetArgs
from .ast_helpers import _integer_expression, _expression_value, _ast_integer, _signed_byte
from .constants import GLOBAL_SPRITE_NAMES, SOURCE_ZOOM_LEVELS, SPRITE_PALETTE_NAMES
from .expressions import _format_contextual_constant
from .sprite_action1 import _action1_sprite_reference, _build_action1_index, _render_spriteset_sprite
from .sprite_files import (
    FileSpriteInfo,
    _file_sprite_info,
    _image_file_paths,
    _sprite_helpers,
)


@dataclass(frozen=True)
class _LayoutField:
    part_index: int
    field_name: str
    byte_offset: int
    size: int


def _dict_values(node):
    if not isinstance(node, ast.Dict):
        return None
    result = {}
    for key, value in zip(node.keys, node.values):
        if isinstance(key, ast.Constant) and isinstance(key.value, str):
            result[key.value] = value
    return result


def _sprite_ref_output(
    sprite_node,
    feature,
    layout,
    all_nodes,
    part_kind,
    image_paths=None,
    action1_index=None,
):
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

    def boolean_field(name, default):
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


def _keyword_values(call):
    return {
        keyword.arg: keyword.value
        for keyword in call.keywords
        if keyword.arg is not None
    }


def _layout_fields(node):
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


def _calculate_extended_layout_fields(node):
    """Oblicza offsety pól modyfikowalnych w ExtendedSpriteLayout.

    Przechodzi przez wszystkie buildingi po kolei, wyliczając rzeczywisty
    początek następnego wpisu. Nie zakłada, że wszystkie buildingi mają
    ten sam rozmiar. Ground sprite zawsze zajmuje 4 bajty od offsetu 4.
    """
    arguments = _keyword_values(node.call)
    fields: list[_LayoutField] = []

    ground_node = arguments.get("ground")
    if ground_node is not None:
        fields.append(
            _LayoutField(part_index=-1, field_name="sprite", byte_offset=4, size=4)
        )

    current_offset = 8
    buildings_node = arguments.get("buildings")
    if isinstance(buildings_node, (ast.List, ast.Tuple)):
        for building_index, building_node in enumerate(buildings_node.elts):
            building_fields = _layout_fields(building_node)
            if building_fields is None or "sprite" not in building_fields:
                current_offset += 10
                continue

            fields.append(
                _LayoutField(
                    part_index=building_index,
                    field_name="sprite",
                    byte_offset=current_offset,
                    size=4,
                )
            )

            if "pixel_offset" in building_fields:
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
                current_offset += 10

    return fields


def _modify_field_expression(
    field_name,
    modification,
    original_value=None,
):
    num = modification.get("num")
    size = modification.get("size", 0)
    is_add = bool(size & 0x80)
    actual_size = size & 0x7F

    if not isinstance(num, int) or isinstance(num, bool):
        return None

    param_ref = f"param[0x{num:02X}]"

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

    if field_name in {"xoffset", "yoffset", "zoffset"}:
        if actual_size != 1:
            return None
        if is_add:
            if original_value is None:
                return None
            return f"({original_value}) + {param_ref}"
        return param_ref

    return None


def _layout_tuple(node, count):
    if not isinstance(node, (ast.Tuple, ast.List)) or len(node.elts) != count:
        return None
    if any(
        isinstance(value, ast.Constant) and value.value is None
        for value in node.elts
    ):
        return None
    return [ast.unparse(value) for value in node.elts]


def _render_coordinate_fields(
    part_kind,
    fields,
    field_mods,
    warnings,
    lines,
    layout_line,
):
    """Renderuje pola współrzędnych (offset/extent/pixel_offset).

    Zwraca True przy sukcesie, False gdy należy przerwać generację partu.
    """
    coordinate_fields = {
        "offset": ("xoffset", "yoffset", "zoffset"),
        "extent": ("xextent", "yextent", "zextent"),
        "pixel_offset": ("xoffset", "yoffset"),
    }
    for source_name, target_names in coordinate_fields.items():
        values_node = fields.get(source_name)
        if values_node is None:
            continue
        if source_name == "pixel_offset" and part_kind != "childsprite":
            warnings.append(
                f"pixel_offset is only supported for child sprites (line {layout_line})"
            )
            return False
        if source_name in {"offset", "extent"} and part_kind != "building":
            warnings.append(
                f"{source_name} is only supported for building sprites "
                f"(line {layout_line})"
            )
            return False
        values = _layout_tuple(values_node, len(target_names))
        if values is None:
            warnings.append(
                f"Cannot decode {source_name} for {part_kind} sprite "
                f"(line {layout_line})"
            )
            return False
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
            override = None
            if field_mod is not None:
                override = _modify_field_expression(
                    target_name, field_mod, value
                )
                if override is None:
                    warnings.append(
                        f"ModifySprites: unsupported {target_name} "
                        f"modification at line {layout_line}"
                    )
            lines.append(
                f"        {target_name}: {override if override is not None else value};"
            )
    return True


def _render_layout_part(
    part_kind,
    part_node,
    feature,
    layout,
    all_nodes,
    warnings,
    image_paths=None,
    action1_index=None,
    field_mods=None,
):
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

    sprite_mod = field_mods.get("sprite") if field_mods else None
    sprite_override = None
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
    allowed_fields = {"sprite"}
    for source_name in ("offset", "extent", "pixel_offset"):
        if source_name in fields:
            allowed_fields.add(source_name)
    if not _render_coordinate_fields(
        part_kind, fields, field_mods, warnings, lines, layout.line
    ):
        return None

    for name in fields:
        if name not in allowed_fields:
            warnings.append(
                f"Unsupported {part_kind} sprite option {name!r} "
                f"(line {layout.line})"
            )
    lines.extend(f"        {prop}" for prop in sprite_properties)
    lines.append("    }")
    return lines


def _is_empty_basic_building(part_node):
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


def generate_sprite_layout(
    node,
    all_nodes,
    object_new_names=None,
    modify_sprites=None,
):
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

    ground_mods = {}
    building_mods = {}
    unmatched_offsets = []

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


def _build_spriteset_index(
    all_nodes,
    before_index=None,
):
    """Buduje indeks sprite'ów z poprzednich definicji SpriteSet.

    Zwraca mapowanie (feature, count) -> lista FileSpriteInfo.
    Domyślnie używa wszystkich węzłów, ale można ograniczyć do
    węzłów przed wskazanym indeksem.
    """
    if before_index is None:
        before_index = len(all_nodes)

    index = {}
    image_paths = _image_file_paths(all_nodes)
    for position, node in enumerate(all_nodes[:before_index]):
        if node.kind != "SpriteSet":
            continue
        args: SpriteSetArgs = NodeArguments(node).normalized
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
    node,
    all_nodes,
    position=None,
):
    """Generuje blok spriteset dla GenericSpriteLayout na podstawie
    poprzedniej definicji SpriteSet dla tego samego feature."""
    args: SpriteLayoutArgs = NodeArguments(node).normalized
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
