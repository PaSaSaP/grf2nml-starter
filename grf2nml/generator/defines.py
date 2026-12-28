"""Generowanie bloków item/property dla konstrukcji Define (NML)."""

import ast
import json
import logging
from typing import Mapping

from ..cargotable import CargoTable, _coerce_cargo_table, resolve_cargo_label
from .ast_helpers import _integer_expression, _expression_value, _ast_integer, _format_register_address
from .bitmask import _format_bitmask, _decode_random_sounds
from .comments import _mark_generator_comments, _feature
from .constants import (
    BITMASK_PROPERTIES,
    CARGO_ACCEPTANCE_PROPERTIES,
    CARGO_CLASS_FLAGS,
    CARGO_PROPERTY_MAP,
    CARGO_TOWN_GROWTH_EFFECTS,
    CARGO_TOWN_PRODUCTION_EFFECTS,
    DEFINE_PROPERTY_MAP,
    HOUSE_CALLBACK_FLAGS,
    INDUSTRY_CALLBACK_FLAGS,
    INDUSTRY_CARGO_PROPERTIES,
    INDUSTRY_EXTRA_CALLBACK_FLAGS,
    INDUSTRY_PROPERTY_MAP,
    INDUSTRY_SPECIAL_FLAGS,
    INDUSTRY_TEXT_PROPERTIES,
    INDUSTRY_TILE_ANIMATION_TRIGGERS,
    INDUSTRY_TILE_CALLBACK_FLAGS,
    INDUSTRY_TILE_SPECIAL_FLAGS,
    LAND_SHAPE_FLAGS,
)
from .expressions import _format_contextual_constant, _global_constant_name
from .loader import GLOBAL_CONSTANT_NUMBERS, GLOBAL_CONSTANT_NUMERIC_NAMES
from ..project_logging import get_logger
from ..parser import Node, get_arguments

from .defines_compute import (
    _COMPUTE_PARAMETER_OPERATIONS,
    _GRM_FEATURES,
    _GRM_OP_NAMES,
    _PATCH_VAR_NAMES,
    _PATCH_VAR_NML,
    _format_cp_source_nml,
    _format_cp_value_int,
    _format_grfid,
    _generate_cp_grm,
    _generate_cp_other_grf,
    _generate_cp_patch_var,
    _generate_cp_special_access,
    _get_cp_data_bytes,
    generate_compute_parameters,
)

logger = get_logger("defines")


def _define_properties(node: Node, fallback) -> list[tuple[str, object]] | None:
    props_node = next(
        (keyword.value for keyword in node.call.keywords if keyword.arg == "props"),
        None,
    )
    if isinstance(props_node, ast.Dict):
        properties = []
        for key_node, value_node in zip(props_node.keys, props_node.values):
            if key_node is None:
                properties.append(("**" + ast.unparse(value_node), None))
                continue
            try:
                key = ast.literal_eval(key_node)
            except (ValueError, TypeError):
                key = ast.unparse(key_node)
            try:
                value = ast.literal_eval(value_node)
            except (ValueError, TypeError):
                value = (
                    _integer_expression(value_node)
                    if key in BITMASK_PROPERTIES
                    else None
                )
                if value is None:
                    if key == "layouts":
                        layouts = _parse_layouts(value_node)
                        value = layouts if layouts is not None else ast.unparse(value_node)
                    elif key in CARGO_ACCEPTANCE_PROPERTIES and isinstance(
                        value_node, (ast.List, ast.Tuple)
                    ):
                        value = tuple(
                            _expression_value(element)
                            for element in value_node.elts
                        )
                    else:
                        value = ast.unparse(value_node)
            properties.append((str(key), value))
        return properties
    if isinstance(fallback, dict):
        return list(fallback.items())
    return None


def _decode_tile_acceptance(value: object) -> list[tuple[object, int]] | None:
    if isinstance(value, int) and not isinstance(value, bool):
        if not 0 <= value <= 0xFFFF:
            return None
        cargo_id = value & 0xFF
        amount = (value >> 8) & 0xFF
    elif isinstance(value, (tuple, list)) and len(value) == 2:
        cargo_id, amount = value
        if not isinstance(amount, int) or isinstance(amount, bool):
            return None
        if isinstance(cargo_id, bool) or not isinstance(cargo_id, (int, str)):
            return None
        if isinstance(cargo_id, int) and not 0 <= cargo_id <= 0xFF:
            return None
        if isinstance(cargo_id, str) and not cargo_id.strip():
            return None
    else:
        return None

    if amount == 0:
        return []
    if not 0 < amount <= 0xFF:
        return None
    return [(cargo_id, amount)]


def _format_animation_info(value: object) -> tuple[str | None, str | None]:
    if not isinstance(value, int) or isinstance(value, bool):
        return None, "// TODO: Cannot decode anim_info into animation_info"
    if value == 0xFFFF:
        return None, None
    if not 0 <= value <= 0xFFFF:
        return None, "// TODO: anim_info must be a 16-bit value"

    mode, frames_minus_one = value >> 8, value & 0xFF
    if mode not in (0, 1):
        return None, f"// TODO: Reserved anim_info mode 0x{mode:02X}"
    source_frames = frames_minus_one + 1
    frames = min(source_frames, 253)

    animation_mode = (
        "ANIMATION_LOOPING" if mode == 1 else "ANIMATION_NON_LOOPING"
    )
    warning = (
        f"// WARNING: animation_info frame count clamped from "
        f"{source_frames} to 253; counts above 253 may cause problems"
        if source_frames > 253
        else None
    )
    return f"[{animation_mode}, {frames}]", warning


def _decode_industry_cargos(
    value: object, byte_count: int, cargo_count: int
) -> list[int] | None:
    if isinstance(value, int) and not isinstance(value, bool):
        if not 0 <= value < 1 << (byte_count * 8):
            return None
        cargos = [
            (value >> (8 * byte_index)) & 0xFF
            for byte_index in range(byte_count)
        ]
    elif isinstance(value, (tuple, list)):
        cargos = list(value)
        if len(cargos) != byte_count or any(
            not isinstance(cargo, int)
            or isinstance(cargo, bool)
            or not 0 <= cargo <= 0xFF
            for cargo in cargos
        ):
            return None
    else:
        return None

    return [cargo for cargo in cargos[:cargo_count] if cargo != 0xFF]


def _format_text_id_placeholder(prefix: str, value: object) -> str | None:
    if not isinstance(value, int) or isinstance(value, bool):
        return None
    if not 0 <= value <= 0xFFFF or value == 0xFFFF:
        return None
    return f"string(STR_{prefix}_{value:04X})"


def _format_industry_text_id(value: object) -> str | None:
    if not isinstance(value, int) or isinstance(value, bool):
        return None
    if not 0 <= value <= 0xFFFF or value == 0xFFFF:
        return None
    text_constant = _global_constant_name(value, "text_string")
    if text_constant is not None:
        return text_constant
    return _format_text_id_placeholder("INDUSTRY", value)


def _parse_layout_tile(value_node: ast.AST) -> tuple[str, int, int, object] | None:
    if not isinstance(value_node, ast.Call):
        return None
    if not isinstance(value_node.func, ast.Attribute):
        return None
    kind = value_node.func.attr
    keyword_values = {
        keyword.arg: _expression_value(keyword.value)
        for keyword in value_node.keywords
        if keyword.arg is not None
    }
    xofs = keyword_values.get("xofs")
    yofs = keyword_values.get("yofs")
    if not isinstance(xofs, int) or not isinstance(yofs, int):
        return None
    xofs = _signed_byte(xofs)
    yofs = _signed_byte(yofs)
    if kind == "OldTile":
        tile_id = keyword_values.get("id")
        if not isinstance(tile_id, int):
            return None
        return ("old", xofs, yofs, tile_id)
    if kind == "NewTile":
        tile_id = keyword_values.get("id")
        if not isinstance(tile_id, int):
            return None
        return ("new", xofs, yofs, tile_id)
    if kind == "Clear":
        return ("clear", xofs, yofs, None)
    return None


def _parse_layouts(value: ast.AST) -> list[list[tuple[str, int, int, object]]] | None:
    if not isinstance(value, ast.List):
        return None
    layouts = []
    for layout_node in value.elts:
        if not isinstance(layout_node, ast.List):
            return None
        layout = []
        for tile_node in layout_node.elts:
            parsed = _parse_layout_tile(tile_node)
            if parsed is None:
                return None
            layout.append(parsed)
        layouts.append(layout)
    return layouts


def _signed_byte(value: int) -> int:
    if 0x80 <= value <= 0xFF:
        return value - 0x100
    return value


def _format_industry_layouts(
    industry_id: object,
    layouts: object,
) -> tuple[str | None, str | None]:
    if not isinstance(layouts, list):
        return None, "// TODO: Cannot decode industry layouts"

    blocks = []
    layout_names = []
    for layout_index, layout in enumerate(layouts):
        layout_name = f"industry_layout_{industry_id}_{layout_index}"
        layout_names.append(layout_name)
        block = [f"tilelayout {layout_name} {{"]
        for tile_kind, xofs, yofs, tile_id in layout:
            if tile_kind == "old":
                tile = str(tile_id)
            elif tile_kind == "new":
                tile = f"industry_tile_{tile_id}"
            else:
                tile = "clear"
            block.append(f"    {xofs}, {yofs}: {tile};")
        block.append("}")
        blocks.append("\n".join(block))

    layouts_property = f"layouts: [{', '.join(layout_names)}];"
    return layouts_property, "\n".join(blocks)


def _format_cargo_id(
    cargo_id: object,
    cargo_labels: CargoTable | None,
    *,
    quoted: bool,
    fallback: str,
    missing: list[int] | None = None,
) -> str:
    if isinstance(cargo_id, str):
        return cargo_id
    if not isinstance(cargo_id, int) or isinstance(cargo_id, bool):
        return str(cargo_id)
    if cargo_labels is None:
        return fallback
    text, replaced = resolve_cargo_label(
        cargo_labels, cargo_id, quoted=quoted, fallback=fallback
    )
    if not replaced and missing is not None and cargo_id not in missing:
        missing.append(cargo_id)
    return text


def _cargo_nml_label(
    cargo_id: int,
    cargo_labels: CargoTable | Mapping[int, str] | None = None,
    *,
    quoted: bool = False,
) -> str:
    fallback = f"CARGO_0x{cargo_id:02X}"
    if cargo_labels is None:
        return fallback
    return resolve_cargo_label(
        cargo_labels, cargo_id, quoted=quoted, fallback=fallback
    )[0]


def _format_factor_256(value: int) -> str:
    if value % 256 == 0:
        return str(value // 256)
    return f"{value / 256:.4f}".rstrip("0").rstrip(".")


def _industry_cargo_types(
    produced_cargos: list[int],
    accepted_cargos: list[int],
    production_multipliers: object,
    input_multipliers: object,
    cargo_labels: CargoTable | Mapping[int, str] | None = None,
) -> tuple[list[str], str | None]:
    table = _coerce_cargo_table(cargo_labels)
    missing: list[int] = []

    def cargo_entry(cargo_id: int, *, quoted: bool) -> str:
        fallback = f"CARGO_0x{cargo_id:02X}"
        if table is None:
            return fallback
        text, replaced = resolve_cargo_label(
            table, cargo_id, quoted=quoted, fallback=fallback
        )
        if not replaced and cargo_id not in missing:
            missing.append(cargo_id)
        return text

    entries: list[str] = []
    for cargo_id in produced_cargos:
        rate = 0
        if isinstance(production_multipliers, (tuple, list)):
            index = produced_cargos.index(cargo_id)
            if index < len(production_multipliers):
                candidate = production_multipliers[index]
                if isinstance(candidate, int) and not isinstance(candidate, bool):
                    rate = candidate & 0xFF
        elif isinstance(production_multipliers, int) and not isinstance(
            production_multipliers, bool
        ):
            index = produced_cargos.index(cargo_id)
            rate = (production_multipliers >> (8 * index)) & 0xFF
        entries.append(
            f"produce_cargo({cargo_entry(cargo_id, quoted=True)}, {rate})"
        )

    for input_index, cargo_id in enumerate(accepted_cargos[:3]):
        matrix_entry = None
        if isinstance(input_multipliers, (tuple, list)):
            if input_index < len(input_multipliers):
                matrix_entry = input_multipliers[input_index]
        elif isinstance(input_multipliers, dict):

            matrix_entry = input_multipliers.get(f"input_mult{input_index + 1}")

        if isinstance(matrix_entry, int) and not isinstance(matrix_entry, bool):
            low = matrix_entry & 0xFFFF
            high = (matrix_entry >> 16) & 0xFFFF
            outputs = []
            for output_index, output_cargo_id in enumerate(produced_cargos[:2]):
                factor = low if output_index == 0 else high
                if factor:
                    outputs.append(
                        f"produce_cargo({cargo_entry(output_cargo_id, quoted=True)}, "
                        f"{_format_factor_256(factor)})"
                    )
            if outputs:
                entries.append(
                    f"accept_cargo({cargo_entry(cargo_id, quoted=True)}, "
                    f"{', '.join(outputs)})"
                )
            else:
                entries.append(
                    f"accept_cargo({cargo_entry(cargo_id, quoted=True)})"
                )
        else:
            entries.append(
                f"accept_cargo({cargo_entry(cargo_id, quoted=True)})"
            )

    if table is None:
        warning = (
            "// TODO: Cargo labels CARGO_0xXX are placeholders; replace them "
            "with cargo labels from the cargo translation table."
            if produced_cargos or accepted_cargos
            else None
        )
    elif missing:
        indices = ", ".join(f"0x{cargo_id:02X}" for cargo_id in missing)
        warning = (
            f"// WARNING: cargo index/indices {indices} not found in cargotable; "
            "kept CARGO_0xXX placeholder(s)."
        )
    else:
        warning = None
    return entries, warning


def _format_item_header(
    feature: str,
    item_name: str,
    item_id: object,
    declared_items: set[tuple[str, str]] | None = None,
) -> str:
    item_key = (feature, str(item_id))
    if declared_items is not None:
        if item_key in declared_items:
            return f"item({feature}, {item_name}) {{"
        declared_items.add(item_key)
    return f"item({feature}, {item_name}, {item_id}) {{"


def _prior_declared_items(
    node: Node,
    all_nodes: list[Node],
) -> set[tuple[str, str]]:
    declared: set[tuple[str, str]] = set()
    for candidate in all_nodes:
        if candidate is node:
            break
        if candidate.kind == "Define":
            args = get_arguments(candidate)
            feature = _feature(args.get("feature", "UNKNOWN"))
            item_id = args.get("id")
            if item_id is not None:
                declared.add((feature, str(item_id)))
        elif candidate.kind == "Action3":
            args = get_arguments(candidate)
            feature = _feature(args.get("feature", "UNKNOWN"))
            ids = args.get("ids", [])
            if isinstance(ids, (list, tuple)):
                for item_id in ids:
                    if isinstance(item_id, int) and not isinstance(item_id, bool):
                        declared.add((feature, str(item_id)))
    return declared


def _prepare_industry_definition(
    industry_id: object,
    props: list[tuple[str, object]],
    declared_items: set[tuple[str, str]] | None = None,
    cargo_labels: CargoTable | Mapping[int, str] | None = None,
) -> dict[str, object]:
    """Przygotowuje dane wejściowe i kontekst dla definicji przemysłu.

    Zwraca słownik z: prop_values, table, layout_blocks, layouts_property,
    produced_cargos, accepted_cargos, production_multipliers,
    input_multipliers, cargo_types, cargo_warning.
    """
    props = sorted(props, key=lambda prop: prop[0] != "substitute_type")
    prop_values = dict(props)
    table = _coerce_cargo_table(cargo_labels)

    layout_blocks = None
    layouts_property = None
    if "layouts" in prop_values:
        layouts_property, layout_blocks = _format_industry_layouts(
            industry_id, prop_values["layouts"]
        )

    production_value = prop_values.get("production_cargo")
    acceptance_value = prop_values.get("acceptance_cargo")
    produced_cargos = (
        _decode_industry_cargos(production_value, 2, 2)
        if production_value is not None
        else []
    ) or []
    accepted_cargos = (
        _decode_industry_cargos(acceptance_value, 4, 3)
        if acceptance_value is not None
        else []
    ) or []
    production_multipliers = prop_values.get("production_multipliers")
    if production_multipliers is None:
        production_multipliers = prop_values.get("produciton_multipliers")
    input_multipliers = {
        source_name: prop_values[source_name]
        for source_name in ("input_mult1", "input_mult2", "input_mult3")
        if source_name in prop_values
    }
    cargo_types, cargo_warning = _industry_cargo_types(
        produced_cargos,
        accepted_cargos,
        production_multipliers,
        input_multipliers,
        table,
    )

    return {
        "prop_values": prop_values,
        "table": table,
        "layout_blocks": layout_blocks,
        "layouts_property": layouts_property,
        "produced_cargos": produced_cargos,
        "accepted_cargos": accepted_cargos,
        "production_multipliers": production_multipliers,
        "input_multipliers": input_multipliers,
        "cargo_types": cargo_types,
        "cargo_warning": cargo_warning,
    }


def _emit_industry_layouts(
    lines: list[str],
    ctx: dict[str, object],
    industry_id: object,
    source_name: str,
    value: object,
) -> bool:
    """Emituje właściwość layouts (blok tilelayout + lista).

    Zwraca True gdy właściwość została obsłużona.
    """
    if source_name != "layouts":
        return False
    layouts_property = ctx["layouts_property"]
    layout_blocks = ctx["layout_blocks"]
    if layouts_property is not None:
        if layout_blocks:
            lines.insert(0, layout_blocks)
            lines.insert(1, "")
        lines.append(f"        {layouts_property}")
    else:
        lines.append(
            f"        // TODO: Cannot decode industry layouts: {value!r}"
        )
    return True


def _emit_industry_cargo_list(
    lines: list[str],
    source_name: str,
    value: object,
) -> bool:
    """Emituje właściwość listy cargo (np. accepted_cargos z INDUSTRY_CARGO_PROPERTIES).

    Zwraca True gdy właściwość została obsłużona.
    """
    cargo_property = INDUSTRY_CARGO_PROPERTIES.get(source_name)
    if cargo_property is None:
        return False
    target_name, byte_count, cargo_count = cargo_property
    cargos = _decode_industry_cargos(value, byte_count, cargo_count)
    if cargos is None:
        lines.append(
            f"        // TODO: Cannot decode {source_name} cargo list: "
            f"{value!r}"
        )
    else:
        if cargos:
            lines.append(
                "        // TODO: Verify numeric cargo IDs against the "
                "GRF version and cargo translation table."
            )
        lines.append(
            f"        {target_name}: "
            f"[{', '.join(str(cargo) for cargo in cargos)}];"
        )
    return True


def _emit_industry_text_property(
    lines: list[str],
    source_name: str,
    value: object,
) -> bool:
    """Emituje właściwość tekstową (text_id) przemysłu.

    Zwraca True gdy właściwość została obsłużona.
    """
    target_name = INDUSTRY_TEXT_PROPERTIES.get(source_name)
    if target_name is None:
        return False
    string_value = _format_industry_text_id(value)
    if string_value is None:
        lines.append(
            f"        // TODO: Cannot create string stub for "
            f"{source_name}: {value!r}"
        )
    else:
        lines.append(f"        {target_name}: {string_value};")
    return True


def _emit_industry_special_flags(
    lines: list[str],
    source_name: str,
    value: object,
) -> bool:
    """Emituje spec_flags (bitmask special_flags).

    Zwraca True gdy właściwość została obsłużona.
    """
    if source_name != "special_flags":
        return False
    formatted_value, todo = _format_bitmask(
        value,
        INDUSTRY_SPECIAL_FLAGS,
        source_name,
        nml_bitmask=True,
    )
    if todo is not None:
        lines.append(f"        {todo}")
    lines.append(f"        spec_flags: {formatted_value};")
    return True


def _emit_industry_random_sound(
    lines: list[str],
    source_name: str,
    value: object,
) -> bool:
    """Emituje random_sound_effects.

    Zwraca True gdy właściwość została obsłużona.
    """
    if source_name != "random_sound":
        return False
    sounds = _decode_random_sounds(value)
    if sounds is None:
        lines.append(
            f"        // TODO: Cannot decode random_sound: {value!r}"
        )
    else:
        formatted_sounds = ", ".join(
            _format_contextual_constant(
                sound, "sound_effect", f"0x{sound:02X}"
            )
            for sound in sounds
        )
        lines.append(f"        random_sound_effects: [{formatted_sounds}];")
    return True


def _emit_industry_conflicting_indtypes(
    lines: list[str],
    source_name: str,
    value: object,
) -> bool:
    """Emituje conflicting_ind_types.

    Zwraca True gdy właściwość została obsłużona.
    """
    if source_name != "conflicting_indtypes":
        return False
    if isinstance(value, (tuple, list)) and all(
        isinstance(industry, int)
        and not isinstance(industry, bool)
        and 0 <= industry <= 0xFF
        for industry in value
    ):
        conflicts = [industry for industry in value if industry != 0xFF]
        formatted_conflicts = ", ".join(
            _format_contextual_constant(
                industry, "industry_type", f"0x{industry:02X}"
            )
            for industry in conflicts
        )
        lines.append(
            f"        conflicting_ind_types: [{formatted_conflicts}];"
        )
    else:
        lines.append(
            f"        // TODO: Cannot decode conflicting_indtypes: "
            f"{value!r}"
        )
    return True


def _emit_industry_prospecting_chance(
    lines: list[str],
    source_name: str,
    value: object,
) -> bool:
    """Emituje prospect_chance z prospecting_chance.

    Zwraca True gdy właściwość została obsłużona.
    """
    if source_name != "prospecting_chance":
        return False
    if (
        isinstance(value, int)
        and not isinstance(value, bool)
        and 0 <= value <= 0xFFFFFFFF
    ):
        percentage = (value * 100 + 0x7FFFFFFF) // 0xFFFFFFFF
        lines.append(
            f"        // Converted from 32-bit NFO chance "
            f"0x{value:08X} to {percentage}%"
        )
        lines.append(f"        prospect_chance: {percentage / 100};")
    else:
        lines.append(
            f"        // TODO: Cannot decode prospecting_chance: "
            f"{value!r}"
        )
    return True


def _emit_industry_callback_flags(
    lines: list[str],
    source_name: str,
    value: object,
    flag_kind: str,
    flag_map: dict,
    prefix: str = "Legacy callback flags",
) -> bool:
    """Emituje cb_flags lub extra_cb_flags (bitmask z notatką legacy).

    Zwraca True gdy właściwość została obsłużona.
    """
    if source_name != flag_kind:
        return False
    formatted_value, todo = _format_bitmask(
        value, flag_map, source_name
    )
    if todo is not None:
        lines.append(f"        {todo}")
    lines.append(f"        // {prefix}: {formatted_value}")
    if flag_kind == "cb_flags" and isinstance(value, int) and value & 0x06:
        lines.append(
            "        // Cargo arrival/256-tick callbacks require "
            "produce blocks in graphics {}."
        )
    return True


def _emit_industry_legacy_multipliers(
    lines: list[str],
    source_name: str,
    value: object,
) -> bool:
    """Emituje NOTE/TODO dla legacy production_multipliers / input_mult.*.

    Zwraca True gdy właściwość została obsłużona.
    """
    if source_name in {
        "production_multipliers",
        "produciton_multipliers",
    }:
        if value == 0:
            lines.append(
                "        // Legacy production multipliers are zero; "
                "there is no periodic cargo production."
            )
        else:
            lines.append(
                f"        // TODO: Convert legacy production_multipliers="
                f"{value!r} to cargo_types produce_cargo(..., rate)"
            )
        return True
    if source_name == "acceptance_multipliers":
        lines.append(
            f"        // This is not an NFO industry property: "
            f"acceptance_multipliers={value!r}"
        )
        return True
    if source_name in {"input_mult1", "input_mult2", "input_mult3"}:
        input_index = int(source_name[-1])
        low = (
            value & 0xFFFF
            if isinstance(value, int) and not isinstance(value, bool)
            else None
        )
        high = (
            (value >> 16) & 0xFFFF
            if isinstance(value, int) and not isinstance(value, bool)
            else None
        )
        if low == 0 and high == 0:
            lines.append(
                f"        // input_mult{input_index} is zero; "
                "the input produces no cargo."
            )
        elif low is not None and high is not None:
            low_factor = low / 256
            high_factor = high / 256
            lines.append(
                f"        // TODO: Convert input_mult{input_index} "
                f"0x{value:08X} to accept_cargo input-to-output "
                f"factors {low_factor:g}/256 and {high_factor:g}/256"
            )
        else:
            lines.append(
                f"        // TODO: Convert legacy input_mult{input_index}: "
                f"{value!r}"
            )
        return True
    return False


def _emit_industry_production_flags(
    lines: list[str],
    source_name: str,
    value: object,
) -> bool:
    """Emituje life_type z production_flags.

    Zwraca True gdy właściwość została obsłużona.
    """
    if source_name != "production_flags":
        return False
    if value not in (0, 1, 2, 4):
        lines.append(
            f"        // TODO: Reserved production_flags value: {value!r}"
        )
        return True
    life_types = {
        0: "IND_LIFE_TYPE_BLACK_HOLE",
        1: "IND_LIFE_TYPE_EXTRACTIVE",
        2: "IND_LIFE_TYPE_ORGANIC",
        4: "IND_LIFE_TYPE_PROCESSING",
    }
    lines.append(f"        life_type: {life_types[value]};")
    return True


def _emit_industry_fund_cost(
    lines: list[str],
    source_name: str,
    value: object,
) -> bool:
    """Emituje fund_cost lub NOTE przy nieprawidłowej wartości.

    Zwraca True gdy właściwość została obsłużona.
    """
    if source_name != "fund_cost":
        return False
    target_name = INDUSTRY_PROPERTY_MAP.get(source_name, source_name)
    if (
        not isinstance(value, int)
        or isinstance(value, bool)
        or not 0 <= value <= 0xFF
    ):
        lines.append(f"        // TODO: Invalid fund_cost multiplier: {value!r}")
        return True
    lines.append(f"        {target_name}: {value};")
    return True


def _emit_industry_default_property(
    lines: list[str],
    source_name: str,
    value: object,
) -> bool:
    """Emituje właściwość przez DEFINE_PROPERTY_MAP lub NOTE.

    Zwraca True gdy właściwość została obsłużona.
    """
    target_name = INDUSTRY_PROPERTY_MAP.get(source_name)
    if target_name is None:
        lines.append(
            f"        // TODO: Unsupported industry property "
            f"{source_name!r}: {value!r}"
        )
        return True
    if source_name in {"production_flags", "fund_cost"}:
        return True  # obsługiwane przez wyspecjalizowane handlery
    lines.append(f"        {target_name}: {value};")
    return True


def _emit_industry_properties(
    lines: list[str],
    ctx: dict[str, object],
    props: list[tuple[str, object]],
    cargo_types_emitted: list[bool],
) -> None:
    """Koordynuje emisję właściwości przemysłu w ustalonej kolejności."""
    table = ctx["table"]
    cargo_warning = ctx["cargo_warning"]

    cargo_skip_names = {
        "production_cargo",
        "acceptance_cargo",
        "production_multipliers",
        "produciton_multipliers",
        "acceptance_multipliers",
        "input_mult1",
        "input_mult2",
        "input_mult3",
    }

    for source_name, value in props:
        if source_name == "layouts":
            _emit_industry_layouts(
                lines, ctx, None, source_name, value
            )
            continue

        if source_name in cargo_skip_names:
            if not cargo_types_emitted[0]:
                if cargo_warning:
                    lines.append(f"        {cargo_warning}")
                lines.append("        cargo_types: [")
                for entry in ctx["cargo_types"]:
                    lines.append(f"            {entry},")
                lines.append("        ];")
                cargo_types_emitted[0] = True
            continue

        if _emit_industry_cargo_list(lines, source_name, value):
            continue
        if _emit_industry_text_property(lines, source_name, value):
            continue
        if _emit_industry_special_flags(lines, source_name, value):
            continue
        if _emit_industry_random_sound(lines, source_name, value):
            continue
        if _emit_industry_conflicting_indtypes(lines, source_name, value):
            continue
        if _emit_industry_prospecting_chance(lines, source_name, value):
            continue
        if _emit_industry_callback_flags(
            lines, source_name, value, "cb_flags", INDUSTRY_CALLBACK_FLAGS
        ):
            continue
        if _emit_industry_callback_flags(
            lines,
            source_name,
            value,
            "extra_cb_flags",
            INDUSTRY_EXTRA_CALLBACK_FLAGS,
            prefix="Legacy extra callback flags",
        ):
            continue
        if _emit_industry_legacy_multipliers(lines, source_name, value):
            continue
        if _emit_industry_production_flags(lines, source_name, value):
            continue
        if _emit_industry_fund_cost(lines, source_name, value):
            continue
        if _emit_industry_default_property(lines, source_name, value):
            continue


def _generate_industry_define(
    industry_id: object,
    props: list[tuple[str, object]],
    declared_items: set[tuple[str, str]] | None = None,
    cargo_labels: CargoTable | Mapping[int, str] | None = None,
) -> str:
    ctx = _prepare_industry_definition(
        industry_id, props, declared_items, cargo_labels
    )
    prop_values = ctx["prop_values"]
    table = ctx["table"]
    layout_blocks = ctx["layout_blocks"]
    layouts_property = ctx["layouts_property"]

    prefix = ""
    if layout_blocks:
        prefix = layout_blocks + "\n\n"

    logger.debug(
        "Industry define %s: %d props, layouts=%s",
        industry_id,
        len(prop_values),
        layouts_property is not None,
    )

    lines = [
        _format_item_header(
            "FEAT_INDUSTRIES",
            f"industry_{industry_id}",
            industry_id,
            declared_items,
        ),
        "    property {",
    ]

    cargo_types_emitted = [not ctx["cargo_types"]]

    _emit_industry_properties(
        lines, ctx, list(prop_values.items()), cargo_types_emitted
    )

    lines.extend(["    }", "}"])
    item = "\n".join(lines)
    return prefix + item if prefix else item


def _format_house_callback_flags(value: object) -> tuple[str | None, str | None]:
    if not isinstance(value, int) or isinstance(value, bool) or value < 0:
        return None, f"// TODO: Cannot decode house callback flags: {value!r}"
    if value == 0:
        return "0", None
    return _format_bitmask(value, HOUSE_CALLBACK_FLAGS, "callback_flags", nml_bitmask=True)


def _format_house_building_flags(
    flags: object, extra_flags: object
) -> tuple[str | None, str | None]:
    if (
        flags is not None
        and (not isinstance(flags, int) or isinstance(flags, bool))
    ) or (
        extra_flags is not None
        and (not isinstance(extra_flags, int) or isinstance(extra_flags, bool))
    ):
        return None, "// TODO: Cannot decode house building flags"
    flag_value = (
        flags if isinstance(flags, int) and not isinstance(flags, bool) else 0
    )
    extra_value = (
        extra_flags
        if isinstance(extra_flags, int) and not isinstance(extra_flags, bool)
        else 0
    )
    unknown_flags = flag_value & ~0xFF
    unknown_extra = extra_value & ~0x0F
    if unknown_flags:
        return None, f"// TODO: Unknown house flags bits: 0x{unknown_flags:02X}"
    if unknown_extra:
        return None, f"// TODO: Unknown house extra_flags bits: 0x{unknown_extra:02X}"
    if extra_value & 0x01:
        return None, "// TODO: Unsupported house extra_flags bit 0x01 (generation only)"
    parts = []
    if flag_value & 0x02:
        parts.append("HOUSE_FLAG_NOT_SLOPED")
    if flag_value & 0x20:
        parts.append("HOUSE_FLAG_ANIMATE")
    if flag_value & 0x40:
        parts.append("HOUSE_FLAG_CHURCH")
    if flag_value & 0x80:
        parts.append("HOUSE_FLAG_STADIUM")
    if extra_value & 0x02:
        parts.append("HOUSE_FLAG_PROTECTED")
    if extra_value & 0x04:
        parts.append("HOUSE_FLAG_SYNC_CALLBACK")
    if extra_value & 0x08:
        parts.append("HOUSE_FLAG_RANDOM_ANIMATION")
    if not parts:
        return None, None
    return f"bitmask({', '.join(parts)})", None


def _format_house_availability_mask(value: object) -> tuple[str | None, str | None]:
    if not isinstance(value, int) or isinstance(value, bool) or not 0 <= value <= 0xFFFF:
        return None, f"// TODO: Cannot decode availability_mask: {value!r}"
    towns = [
        name
        for mask, name in (
            (0x01, "TOWNZONE_EDGE"),
            (0x02, "TOWNZONE_OUTSKIRT"),
            (0x04, "TOWNZONE_OUTER_SUBURB"),
            (0x08, "TOWNZONE_INNER_SUBURB"),
            (0x10, "TOWNZONE_CENTRE"),
        )
        if value & mask
    ]
    climates = [
        name
        for mask, name in (
            (0x1000, "CLIMATE_TEMPERATE"),
            (0x2000, "CLIMATE_ARCTIC"),
            (0x4000, "CLIMATE_TROPIC"),
            (0x8000, "CLIMATE_TOYLAND"),
        )
        if value & mask
    ]
    if value & 0x0800:
        climates.append("ABOVE_SNOWLINE")
    town_part = f"bitmask({', '.join(towns)})" if towns else "0"
    climate_part = f"bitmask({', '.join(climates)})" if climates else "0"
    return f"[{town_part}, {climate_part}]", None


def _format_house_years_available(
    prop_a: object, min_year: object, max_year: object
) -> tuple[str | None, str | None]:
    if prop_a is None and min_year is None and max_year is None:
        return None, None
    default_min = None
    default_max = None
    if isinstance(prop_a, int) and not isinstance(prop_a, bool) and 0 <= prop_a <= 0xFFFF:
        default_min = 1920 + (prop_a & 0xFF)
        default_max = 1920 + ((prop_a >> 8) & 0xFF)
    elif prop_a is not None:
        return None, f"// TODO: Cannot decode availability_years: {prop_a!r}"
    min_value = (
        min_year
        if isinstance(min_year, int) and not isinstance(min_year, bool)
        else default_min
    )
    max_value = (
        max_year
        if isinstance(max_year, int) and not isinstance(max_year, bool)
        else default_max
    )
    if min_value is None or max_value is None:
        return None, "// TODO: Cannot decode availability years"
    if not (0 <= min_value <= 0xFFFF and 0 <= max_value <= 0xFFFF):
        return None, "// TODO: availability years out of range"
    return f"[{min_value}, {max_value}]", None


def _format_house_random_colours(value: object) -> tuple[str | None, str | None]:
    if isinstance(value, int) and not isinstance(value, bool):
        colours = [(value >> (8 * index)) & 0xFF for index in range(4)]
    elif isinstance(value, bytes) and len(value) == 4:
        colours = list(value)
    elif (
        isinstance(value, (list, tuple))
        and len(value) == 4
        and all(
            isinstance(colour, int) and not isinstance(colour, bool)
            for colour in value
        )
    ):
        colours = list(value)
    else:
        return None, f"// TODO: Cannot decode random_colours: {value!r}"
    if any(colour > 0xFF for colour in colours):
        return None, "// TODO: random_colours bytes out of range"
    formatted = []
    for colour in colours:
        name = _global_constant_name(colour, "colour")
        formatted.append(name if name is not None else str(colour))
    return "[" + ", ".join(formatted) + "]", None


def _format_house_animation_frames(value: object) -> tuple[str | None, str | None]:
    if not isinstance(value, int) or isinstance(value, bool):
        return None, f"// TODO: Cannot decode animation_frames: {value!r}"
    frames = (value & 0x7F) + 1
    if frames > 128:
        return None, "// TODO: animation_frames too large"
    mode = "ANIMATION_LOOPING" if value & 0x80 else "ANIMATION_NON_LOOPING"
    return f"[{mode}, {frames}]", None


def _format_house_text_id(value: object) -> str | None:
    return _format_text_id_placeholder("HOUSE", value)


def _format_house_probability(value: object) -> tuple[str | None, str | None]:
    if (
        not isinstance(value, int)
        or isinstance(value, bool)
        or not 0 <= value <= 0xFF
    ):
        return None, f"// TODO: Cannot decode probability: {value!r}"
    nml = value / 16.0
    return str(nml), None


def _format_house_watched_cargo_types(
    value: object,
    table: CargoTable | Mapping[int, str] | None,
    missing: list[int],
) -> tuple[str | None, str | None]:
    if isinstance(value, bytes):
        if not value:
            ids: list[object] = []
        else:
            length = value[0]
            ids = list(value[1:1 + length])
            if len(ids) != length or len(value) != 1 + length:
                return None, "// TODO: watched_cargo_types length mismatch"
    elif isinstance(value, (list, tuple)):
        ids = list(value)
    else:
        return None, f"// TODO: Cannot decode watched_cargo_types: {value!r}"
    labels = []
    for cargo_id in ids:
        if isinstance(cargo_id, bool) or not isinstance(cargo_id, (int, str)):
            return None, f"// TODO: Cannot decode watched_cargo_types entry: {cargo_id!r}"
        if isinstance(cargo_id, int) and not 0 <= cargo_id <= 0xFF:
            return None, f"// TODO: watched_cargo_types cargo out of range: 0x{cargo_id:04X}"
        fallback = (
            f"CARGO_0x{cargo_id:02X}"
            if isinstance(cargo_id, int)
            else "CARGO_0x00"
        )
        labels.append(
            _format_cargo_id(
                cargo_id,
                table,
                quoted=False,
                fallback=fallback,
                missing=missing,
            )
        )
    return "[" + ", ".join(labels) + "]", None


def _format_house_tile_acceptance(
    value: object,
    table: CargoTable | Mapping[int, str] | None,
    missing: list[int],
) -> tuple[list[str] | None, str | None]:
    if isinstance(value, bytes):
        if not value:
            pairs: list[tuple[object, object]] = []
        else:
            count = value[0]
            if len(value) != 1 + 2 * count:
                return None, "// TODO: tile_acceptance length mismatch"
            pairs = [
                (value[1 + 2 * index], value[2 + 2 * index])
                for index in range(count)
            ]
    elif isinstance(value, (list, tuple)):
        if value and all(
            isinstance(pair, (list, tuple)) and len(pair) == 2
            for pair in value
        ):
            pairs = [(pair[0], pair[1]) for pair in value]
        elif len(value) % 2 == 0:
            pairs = [
                (value[index], value[index + 1])
                for index in range(0, len(value), 2)
            ]
        else:
            return None, "// TODO: Cannot decode tile_acceptance"
    else:
        return None, f"// TODO: Cannot decode tile_acceptance: {value!r}"

    entries = []
    for cargo_id, amount in pairs:
        if (
            isinstance(amount, bool)
            or not isinstance(amount, int)
            or not 0 <= amount <= 0xFF
        ):
            return None, f"// TODO: Cannot decode tile_acceptance amount: {amount!r}"
        if (
            isinstance(cargo_id, bool)
            or not isinstance(cargo_id, (int, str))
        ):
            return None, f"// TODO: Cannot decode tile_acceptance cargo: {cargo_id!r}"
        if isinstance(cargo_id, int) and not 0 <= cargo_id <= 0xFF:
            return None, f"// TODO: tile_acceptance cargo out of range: 0x{cargo_id:04X}"
        fallback = (
            f"CARGO_0x{cargo_id:02X}"
            if isinstance(cargo_id, int)
            else "CARGO_0x00"
        )
        label = _format_cargo_id(
            cargo_id,
            table,
            quoted=False,
            fallback=fallback,
            missing=missing,
        )
        entries.append(f"[{label}, {amount}]")
    return entries, None


def _format_house_accepted_cargo_lines(
    accepted_cargo: object,
    tile_acceptance: object,
    passengers_acceptance: object,
    mail_acceptance: object,
    goods_acceptance: object,
    table: CargoTable | Mapping[int, str] | None,
) -> list[str]:
    missing: list[int] = []
    notes: list[str] = []

    def amount(value: object) -> tuple[int | None, str | None]:
        if value is None:
            return 0, None
        if (
            not isinstance(value, int)
            or isinstance(value, bool)
            or not 0 <= value <= 0xFF
        ):
            return None, "// TODO: Cannot decode house acceptance amount"
        return value, None

    def build(ids: list[int]) -> tuple[str | None, str | None]:
        amounts = []
        for value in (
            passengers_acceptance,
            mail_acceptance,
            goods_acceptance,
        ):
            amount_value, todo = amount(value)
            if amount_value is None:
                return None, todo
            amounts.append(amount_value)
        entries = []
        for cargo_id, amount_value in zip(ids, amounts):
            label = _format_cargo_id(
                cargo_id,
                table,
                quoted=False,
                fallback=f"CARGO_0x{cargo_id:02X}",
                missing=missing,
            )
            entries.append(f"[{label}, {amount_value}]")
        return "[" + ", ".join(entries) + "]", None

    def lines_for(
        entries_text: str | None, todo: str | None
    ) -> list[str]:
        if entries_text is not None:
            if table is None:
                notes.append(
                    "// TODO: Replace CARGO_0xXX placeholders with cargo labels "
                    "from the cargo translation table."
                )
            elif missing:
                indices = ", ".join(
                    f"0x{cargo_id:02X}" for cargo_id in missing
                )
                notes.append(
                    f"// WARNING: cargo index/indices {indices} not found in "
                    "cargotable; kept CARGO_0xXX placeholder(s)."
                )
            result = [f"        {note}" for note in notes]
            result.append(f"        accepted_cargos: {entries_text};")
            return result
        return [
            f"        {todo}"
            if todo is not None
            else "        // TODO: Cannot decode house accepted cargos"
        ]

    if accepted_cargo is not None:
        if (
            isinstance(accepted_cargo, int)
            and not isinstance(accepted_cargo, bool)
            and 0 <= accepted_cargo <= 0xFFFFFFFF
        ):
            if accepted_cargo == 0xFFFFFFFF:
                ids = [0, 1, 2]
            else:
                ids = [
                    accepted_cargo & 0xFF,
                    (accepted_cargo >> 8) & 0xFF,
                    (accepted_cargo >> 16) & 0xFF,
                ]
            entries_text, todo = build(ids)
            return lines_for(entries_text, todo)
        if isinstance(accepted_cargo, bytes) and len(accepted_cargo) == 4:
            raw = int.from_bytes(accepted_cargo, "little")
            ids = (
                [0, 1, 2]
                if raw == 0xFFFFFFFF
                else [
                    raw & 0xFF,
                    (raw >> 8) & 0xFF,
                    (raw >> 16) & 0xFF,
                ]
            )
            entries_text, todo = build(ids)
            return lines_for(entries_text, todo)
        if (
            isinstance(accepted_cargo, (list, tuple))
            and len(accepted_cargo) in (3, 4)
            and all(
                isinstance(cargo_id, int)
                and not isinstance(cargo_id, bool)
                and 0 <= cargo_id <= 0xFF
                for cargo_id in accepted_cargo
            )
        ):
            entries_text, todo = build(
                [int(cargo_id) for cargo_id in accepted_cargo[:3]]
            )
            return lines_for(entries_text, todo)
        return [
            f"        // TODO: Cannot decode accepted_cargo: {accepted_cargo!r}"
        ]

    if tile_acceptance is not None:
        entries, todo = _format_house_tile_acceptance(
            tile_acceptance, table, missing
        )
        if entries is None:
            fallback = "        // TODO: Cannot decode tile_acceptance"
            return [f"        {todo}" if todo is not None else fallback]
        return lines_for("[" + ", ".join(entries) + "]", None)

    if all(
        value is None
        for value in (
            passengers_acceptance,
            mail_acceptance,
            goods_acceptance,
        )
    ):
        return []
    entries_text, todo = build([0, 1, 2])
    return lines_for(entries_text, todo)


# Substitute IDs that are additional tiles of multi-tile houses (old_houses).
# Key = size code (0 = 1x1 standalone, 2 = 2x1, 3 = 1x2, 4 = 2x2).
old_houses = {
    0: set(),  # 1x1 standalone houses
    2: {74, 76, 87},  # 2x1
    3: {7, 66, 68, 99},  # 1x2
    4: {20, 32, 40},  # 2x2
}

# Flat set of all additional-tile slave IDs (for quick membership test).
_OLD_HOUSE_ADDITIONAL_TILES = {
    slave_id
    for master_ids in old_houses.values()
    for master_id in master_ids
    for slave_id in range(master_id + 1, master_id + (4 if old_houses[4] and master_id in old_houses[4] else 2))
}

DEFAULT_HOUSE_SIZES = {
    "00": "HOUSE_SIZE_1X1",
    "01": "HOUSE_SIZE_1X1",
    "02": "HOUSE_SIZE_1X1",
    "03": "HOUSE_SIZE_1X1",
    "04": "HOUSE_SIZE_1X1",
    "05": "HOUSE_SIZE_1X1",
    "06": "HOUSE_SIZE_1X1",
    "07": "HOUSE_SIZE_1X2",
    "09": "HOUSE_SIZE_1X1",
    "10": "HOUSE_SIZE_1X1",
    "11": "HOUSE_SIZE_1X1",
    "12": "HOUSE_SIZE_1X1",
    "13": "HOUSE_SIZE_1X1",
    "14": "HOUSE_SIZE_1X1",
    "15": "HOUSE_SIZE_1X1",
    "16": "HOUSE_SIZE_1X1",
    "17": "HOUSE_SIZE_1X1",
    "18": "HOUSE_SIZE_1X1",
    "19": "HOUSE_SIZE_1X1",
    "20": "HOUSE_SIZE_2X2",
    "24": "HOUSE_SIZE_1X1",
    "25": "HOUSE_SIZE_1X1",
    "26": "HOUSE_SIZE_1X1",
    "27": "HOUSE_SIZE_1X1",
    "28": "HOUSE_SIZE_1X1",
    "29": "HOUSE_SIZE_1X1",
    "30": "HOUSE_SIZE_1X1",
    "31": "HOUSE_SIZE_1X1",
    "32": "HOUSE_SIZE_2X2",
    "36": "HOUSE_SIZE_1X1",
    "37": "HOUSE_SIZE_1X1",
    "38": "HOUSE_SIZE_1X1",
    "39": "HOUSE_SIZE_1X1",
    "40": "HOUSE_SIZE_2X2",
    "44": "HOUSE_SIZE_1X1",
    "45": "HOUSE_SIZE_1X1",
    "46": "HOUSE_SIZE_1X1",
    "47": "HOUSE_SIZE_1X1",
    "48": "HOUSE_SIZE_1X1",
    "49": "HOUSE_SIZE_1X1",
    "50": "HOUSE_SIZE_1X1",
    "51": "HOUSE_SIZE_1X1",
    "52": "HOUSE_SIZE_1X1",
    "53": "HOUSE_SIZE_1X1",
    "54": "HOUSE_SIZE_1X1",
    "55": "HOUSE_SIZE_1X1",
    "56": "HOUSE_SIZE_1X1",
    "57": "HOUSE_SIZE_1X1",
    "58": "HOUSE_SIZE_1X1",
    "59": "HOUSE_SIZE_1X1",
    "60": "HOUSE_SIZE_1X1",
    "61": "HOUSE_SIZE_1X1",
    "62": "HOUSE_SIZE_1X1",
    "63": "HOUSE_SIZE_1X1",
    "64": "HOUSE_SIZE_1X1",
    "65": "HOUSE_SIZE_1X1",
    "66": "HOUSE_SIZE_1X2",
    "68": "HOUSE_SIZE_1X2",
    "70": "HOUSE_SIZE_1X1",
    "71": "HOUSE_SIZE_1X1",
    "72": "HOUSE_SIZE_1X1",
    "73": "HOUSE_SIZE_1X1",
    "74": "HOUSE_SIZE_2X1",
    "76": "HOUSE_SIZE_2X1",
    "78": "HOUSE_SIZE_1X1",
    "79": "HOUSE_SIZE_1X1",
    "80": "HOUSE_SIZE_1X1",
    "81": "HOUSE_SIZE_1X1",
    "82": "HOUSE_SIZE_1X1",
    "83": "HOUSE_SIZE_1X1",
    "84": "HOUSE_SIZE_1X1",
    "85": "HOUSE_SIZE_1X1",
    "86": "HOUSE_SIZE_1X1",
    "87": "HOUSE_SIZE_2X1",
    "89": "HOUSE_SIZE_1X1",
    "90": "HOUSE_SIZE_1X1",
    "91": "HOUSE_SIZE_1X1",
    "92": "HOUSE_SIZE_1X1",
    "93": "HOUSE_SIZE_1X1",
    "94": "HOUSE_SIZE_1X1",
    "95": "HOUSE_SIZE_1X1",
    "96": "HOUSE_SIZE_1X1",
    "97": "HOUSE_SIZE_1X1",
    "98": "HOUSE_SIZE_1X1",
    "99": "HOUSE_SIZE_1X2",
}

# Master substitute IDs for multi-tile houses, derived from old_houses.
_HOUSE_MASTER_SUBSTITUTES = {
    master_id for master_ids in old_houses.values() for master_id in master_ids
}


def _build_house_slave_map(
    all_nodes: list[Node],
) -> dict[int, tuple[int, str]]:
    """Map FEAT_HOUSES slave item IDs to (master ID, graphics slot).

    Slave records are recognised with the same additional-tile substitute IDs
    as :func:`generate_define_multiple` uses. The master is the nearest
    preceding non-slave entry in the same DefineMultiple whose substitute is a
    known multi-tile master, so the relationship comes from the record order
    in the multi-tile house definition.
    """
    slaves: dict[int, tuple[int, str]] = {}
    for node in all_nodes:
        if node.kind != "DefineMultiple":
            continue
        args = get_arguments(node)
        if _feature(args.get("feature", "UNKNOWN")) != "FEAT_HOUSES":
            continue
        first_id = args.get("first_id")
        count = args.get("count")
        props = args.get("props", {})
        if not isinstance(first_id, int) or isinstance(first_id, bool):
            continue
        if not isinstance(count, int) or isinstance(count, bool) or count < 0:
            continue
        if not isinstance(props, dict):
            continue
        substitutes = props.get("substitute")
        if not isinstance(substitutes, list) or len(substitutes) != count:
            continue

        entries = [
            (first_id + index, substitutes[index])
            for index in range(count)
        ]
        for index, (item_id, substitute) in enumerate(entries):
            if not isinstance(substitute, int) or isinstance(substitute, bool):
                continue
            if substitute not in _OLD_HOUSE_ADDITIONAL_TILES:
                continue

            master_id = None
            master_substitute = None
            for back in range(index - 1, -1, -1):
                candidate_id, candidate_substitute = entries[back]
                if (
                    not isinstance(candidate_substitute, int)
                    or isinstance(candidate_substitute, bool)
                ):
                    continue
                if candidate_substitute in _OLD_HOUSE_ADDITIONAL_TILES:
                    continue
                if candidate_substitute not in _HOUSE_MASTER_SUBSTITUTES:
                    continue
                master_id = candidate_id
                master_substitute = candidate_substitute
                break
            if master_id is None:
                continue

            size = DEFAULT_HOUSE_SIZES.get(
                str(master_substitute).zfill(2)
            )
            slot = None
            if size == "HOUSE_SIZE_2X2":
                slot = {
                    1: "graphics_east",
                    2: "graphics_west",
                    3: "graphics_south",
                }.get(substitute - master_substitute)
            elif size in {"HOUSE_SIZE_1X2", "HOUSE_SIZE_2X1"}:
                if substitute - master_substitute == 1:
                    slot = "graphics_south"
            if slot is not None:
                slaves[item_id] = (master_id, slot)
    return slaves


def _build_house_header(
    item_id: object,
    substitute_value: object,
    declared_items: set[tuple[str, str]] | None,
) -> tuple[str, str | None]:
    """Przygotowuje nagłówek definicji domu.

    Zwraca (nagłówek, komentarz_todo_o_rozmiarze_lub_None).
    """
    size_constant = None
    if isinstance(substitute_value, int) and not isinstance(substitute_value, bool):
        size_constant = DEFAULT_HOUSE_SIZES.get(str(substitute_value).zfill(2))

    if size_constant is not None:
        header = f"item(FEAT_HOUSES, house_{item_id}, -1, {size_constant}) {{"
        size_todo_line: str | None = None
    elif isinstance(substitute_value, int) and not isinstance(substitute_value, bool):
        header = f"item(FEAT_HOUSES, house_{item_id}, -1) {{"
        size_todo_line = (
            f"        // TODO: Cannot determine house size for substitute {substitute_value}"
        )
    else:
        header = f"item(FEAT_HOUSES, house_{item_id}, -1) {{"
        size_todo_line = (
            "        // TODO: Cannot determine house size: substitute missing or invalid"
        )

    declared_key = ("FEAT_HOUSES", str(item_id))
    if declared_items is not None and declared_key in declared_items:
        header = f"item(FEAT_HOUSES, house_{item_id}) {{"

    if declared_items is not None:
        declared_items.add(declared_key)

    return header, size_todo_line


def _emit_building_flags(
    lines: list[str],
    emitted: dict[str, bool],
    building_flags: str | None,
    building_flags_todo: str | None,
) -> None:
    if not emitted["building_flags"]:
        if building_flags is not None:
            lines.append(f"        building_flags: {building_flags};")
        elif building_flags_todo is not None:
            lines.append(f"        {building_flags_todo}")
        emitted["building_flags"] = True


def _emit_extra_flags(lines: list[str], value: object) -> None:
    if isinstance(value, int) and not isinstance(value, bool):
        if value & 0x01:
            lines.append(
                "        // TODO: extra_flags bit 0 (generation only) "
                "has no NML equivalent"
            )
        unmapped = value & ~0x0F
        if unmapped:
            lines.append(
                f"        // TODO: Unmapped extra_flags bits: 0x{unmapped:X}"
            )
    else:
        lines.append(f"        // TODO: Cannot decode extra_flags: {value!r}")


def _emit_availability_mask(lines: list[str], value: object) -> None:
    formatted_mask, mask_todo = _format_house_availability_mask(value)
    if formatted_mask is not None:
        lines.append(f"        availability_mask: {formatted_mask};")
    else:
        lines.append(f"        {mask_todo}")


_STANDARD_HOUSE_PROPERTIES = {
    "population": "population",
    "mail_mult": "mail_multiplier",
    "authority_impact": "local_authority_impact",
    "removal_cost_mult": "removal_cost_multiplier",
    "override": "override",
    "refresh_multiplier": "refresh_multiplier",
    "animation_speed": "animation_speed",
    "building_class": "building_class",
    "min_life": "minimum_lifetime",
}


def _emit_standard_house_property(
    lines: list[str], source_name: str, value: object
) -> None:
    target_name = _STANDARD_HOUSE_PROPERTIES.get(source_name)
    if target_name is None:
        lines.append(
            f"        // TODO: Unsupported house property "
            f"{source_name!r}: {value!r}"
        )
        return
    if isinstance(value, int) and not isinstance(value, bool):
        lines.append(f"        {target_name}: {value};")
    else:
        lines.append(
            f"        // TODO: Cannot decode {source_name}: {value!r}"
        )


def _emit_house_properties(
    lines: list[str],
    prop_values: dict[str, object],
    table: CargoTable | Mapping[int, str] | None,
    missing: list[int],
    building_flags: str | None,
    building_flags_todo: str | None,
    years_lines: list[str],
    callback_lines: list[str],
    name_lines: list[str],
    accepted_lines: list[str],
    random_colours_lines: list[str],
    animation_lines: list[str],
    watched_lines: list[str],
    probability_lines: list[str],
    emitted: dict[str, bool],
    emit,
) -> None:
    """Iteruje po właściwościach domu i koordynuje ich emisję w ustalonej kolejności."""
    for source_name, value in prop_values.items():
        if source_name == "substitute":
            continue
        if source_name == "flags":
            _emit_building_flags(
                lines, emitted, building_flags, building_flags_todo
            )
            continue
        if source_name == "extra_flags":
            _emit_building_flags(
                lines, emitted, building_flags, building_flags_todo
            )
            _emit_extra_flags(lines, value)
            continue
        if source_name in ("availability_years", "min_year", "max_year"):
            if not emitted["years_available"]:
                lines.extend(years_lines)
                emitted["years_available"] = True
            continue
        if source_name in (
            "passengers_acceptance",
            "mail_acceptance",
            "goods_acceptance",
        ):
            continue
        if source_name in ("accepted_cargo", "tile_acceptance"):
            if not emitted["accepted_cargos"]:
                lines.extend(accepted_lines)
                emitted["accepted_cargos"] = True
            continue
        if source_name in ("cb_flags1", "cb_flags2"):
            if not emitted["callback_flags"]:
                lines.extend(callback_lines)
                emitted["callback_flags"] = True
            continue
        if source_name == "name":
            if not emitted["name"]:
                lines.extend(name_lines)
                emitted["name"] = True
            continue
        if source_name == "random_colours":
            if not emitted["random_colours"]:
                lines.extend(random_colours_lines)
                emitted["random_colours"] = True
            continue
        if source_name == "animation_frames":
            if not emitted["animation_info"]:
                lines.extend(animation_lines)
                emitted["animation_info"] = True
            continue
        if source_name == "watched_cargo_types":
            if not emitted["watched_cargo_types"]:
                lines.extend(watched_lines)
                emitted["watched_cargo_types"] = True
            continue
        if source_name == "probability":
            if not emitted["probability"]:
                lines.extend(probability_lines)
                emitted["probability"] = True
            continue
        if source_name == "availability_mask":
            _emit_availability_mask(lines, value)
            continue
        _emit_standard_house_property(lines, source_name, value)


def _generate_house_define(
    item_id: object,
    props: list[tuple[str, object]],
    declared_items: set[tuple[str, str]] | None = None,
    cargo_labels: CargoTable | Mapping[int, str] | None = None,
) -> str:
    prop_values = dict(props)
    table = _coerce_cargo_table(cargo_labels)
    missing: list[int] = []

    def get(name: str) -> object:
        return prop_values.get(name)

    def emit(name: str, value: object) -> None:
        lines.append(f"        {name}: {value};")

    flags = get("flags")
    extra_flags = get("extra_flags")
    building_flags, building_flags_todo = _format_house_building_flags(
        flags, extra_flags
    )

    years, years_todo = _format_house_years_available(
        get("availability_years"), get("min_year"), get("max_year")
    )
    years_lines: list[str] = []
    if years is not None:
        years_lines = [f"        years_available: {years};"]
    elif years_todo is not None:
        years_lines = [f"        {years_todo}"]

    cb1 = get("cb_flags1")
    cb2 = get("cb_flags2")
    callback_value = None
    callback_todo = None
    if cb1 is not None or cb2 is not None:
        if (
            (cb1 is None or (isinstance(cb1, int) and not isinstance(cb1, bool)))
            and (
                cb2 is None
                or (isinstance(cb2, int) and not isinstance(cb2, bool))
            )
        ):
            first = cb1 if isinstance(cb1, int) and not isinstance(cb1, bool) else 0
            second = (
                cb2 if isinstance(cb2, int) and not isinstance(cb2, bool) else 0
            )
            callback_value, callback_todo = _format_house_callback_flags(
                first | (second << 8)
            )
        else:
            callback_todo = "// TODO: Cannot decode house callback flags"
    callback_lines: list[str] = []
    if callback_value is not None:
        callback_lines = [
            f"        // TODO: callback_flags is deprecated (original value: "
            f"{callback_value}), manual verification required"
        ]
    elif callback_todo is not None:
        callback_lines = [f"        {callback_todo}"]

    name_value = get("name")
    name_str = (
        _format_house_text_id(name_value)
        if name_value is not None
        else None
    )
    name_todo = (
        "// TODO: Cannot decode house name"
        if name_value is not None and name_str is None
        else None
    )
    name_lines: list[str] = []
    if name_str is not None:
        name_lines = [f"        name: {name_str};"]
    elif name_todo is not None:
        name_lines = [f"        {name_todo}"]

    accepted_lines = _format_house_accepted_cargo_lines(
        get("accepted_cargo"),
        get("tile_acceptance"),
        get("passengers_acceptance"),
        get("mail_acceptance"),
        get("goods_acceptance"),
        table,
    )

    random_colours = get("random_colours")
    random_colours_value, random_colours_todo = (
        _format_house_random_colours(random_colours)
        if random_colours is not None
        else (None, None)
    )
    random_colours_lines: list[str] = []
    if random_colours_value is not None:
        random_colours_lines = [
            f"        random_colours: {random_colours_value};"
        ]
    elif random_colours_todo is not None:
        random_colours_lines = [f"        {random_colours_todo}"]

    animation_frames = get("animation_frames")
    animation_info, animation_todo = (
        _format_house_animation_frames(animation_frames)
        if animation_frames is not None
        else (None, None)
    )
    animation_lines: list[str] = []
    if animation_info is not None:
        animation_lines = [f"        animation_info: {animation_info};"]
    elif animation_todo is not None:
        animation_lines = [f"        {animation_todo}"]

    watched_cargo_types = get("watched_cargo_types")
    watched_value, watched_todo = (
        _format_house_watched_cargo_types(
            watched_cargo_types, table, missing
        )
        if watched_cargo_types is not None
        else (None, None)
    )
    watched_lines: list[str] = []
    if watched_value is not None:
        watched_lines = [
            f"        watched_cargo_types: {watched_value};"
        ]
        if table is None:
            watched_lines.append(
                "        // TODO: Replace CARGO_0xXX placeholders with cargo "
                "labels from the cargo translation table."
            )
    elif watched_todo is not None:
        watched_lines = [f"        {watched_todo}"]

    probability = get("probability")
    probability_value, probability_todo = (
        _format_house_probability(probability)
        if probability is not None
        else (None, None)
    )
    probability_lines: list[str] = []
    if probability_value is not None:
        probability_lines = [f"        probability: {probability_value};"]
    elif probability_todo is not None:
        probability_lines = [f"        {probability_todo}"]

    substitute_value = prop_values.get("substitute")
    header, size_todo_line = _build_house_header(
        item_id, substitute_value, declared_items
    )

    lines = [header, "    property {"] + (
        [size_todo_line] if size_todo_line is not None else []
    )

    if "substitute" in prop_values:
        value = prop_values["substitute"]
        if isinstance(value, int) and not isinstance(value, bool):
            emit("substitute", value)
        else:
            lines.append(f"        // TODO: Cannot decode substitute: {value!r}")

    emitted = {
        "building_flags": False,
        "years_available": False,
        "callback_flags": False,
        "name": False,
        "accepted_cargos": False,
        "random_colours": False,
        "animation_info": False,
        "watched_cargo_types": False,
        "probability": False,
    }

    _emit_house_properties(
        lines,
        prop_values,
        table,
        missing,
        building_flags,
        building_flags_todo,
        years_lines,
        callback_lines,
        name_lines,
        accepted_lines,
        random_colours_lines,
        animation_lines,
        watched_lines,
        probability_lines,
        emitted,
        emit,
    )

    lines.extend(["    }", "}"])
    return "\n".join(lines)


def _format_cargo_factor(value: int, divisor: int) -> str:
    result = value / divisor
    if result == int(result):
        return str(int(result))
    return f"{result:.4f}".rstrip("0").rstrip(".")


def _format_price_factor(base_price: int) -> str:
    return _format_cargo_factor(base_price * 25500, 1048576)


def _format_cargo_weight(weight: int) -> str:
    return _format_cargo_factor(weight, 16)


def _format_cargo_classes(value: object) -> tuple[str | None, str | None]:
    if not isinstance(value, int) or isinstance(value, bool):
        return None, f"// TODO: Cannot decode cargo_classes: {value!r}"
    flags = []
    missing = []
    for bit, name in CARGO_CLASS_FLAGS:
        if value & bit:
            flags.append(name)
    remaining = value
    for bit, _ in CARGO_CLASS_FLAGS:
        remaining &= ~bit
    if remaining:
        missing.append(f"0x{remaining:X}")
    if not flags:
        return "bitmask(NO_CARGO_CLASS)", None
    formatted = ", ".join(flags)
    if missing:
        formatted += f" | 0x{remaining:X}"
        todo = f"// TODO: Unmapped cargo class bits: {', '.join(missing)}"
    else:
        todo = None
    return f"bitmask({formatted})", todo


def _format_town_growth_effect(value: object) -> str | None:
    if not isinstance(value, int) or isinstance(value, bool):
        return None
    return CARGO_TOWN_GROWTH_EFFECTS.get(value)


def _format_town_production_effect(value: object) -> str | None:
    if not isinstance(value, int) or isinstance(value, bool):
        return None
    return CARGO_TOWN_PRODUCTION_EFFECTS.get(value)


def _find_cargo_action3(
    cargo_id: int, all_nodes: list[Node]
) -> tuple[str | None, str | None]:
    """Find an Action3 node for FEAT_CARGOS that references this cargo ID.

    Returns (default_target, error) where default_target is the resolved
    Action2 target name or None.
    """
    from .action3 import _action3_target
    from .references import build_action2_maps

    action2_nodes_by_name, action2_by_ref_id = build_action2_maps(all_nodes)
    nodes_by_name = action2_nodes_by_name

    for candidate in all_nodes:
        if candidate.kind != "Action3":
            continue
        args = get_arguments(candidate)
        feature = _feature(args.get("feature", "UNKNOWN"))
        if feature != "FEAT_CARGOS":
            continue
        ids = args.get("ids", [])
        if not isinstance(ids, (list, tuple)) or cargo_id not in ids:
            continue
        default_node = next(
            (
                keyword.value
                for keyword in candidate.call.keywords
                if keyword.arg == "default"
            ),
            None,
        )
        if default_node is None:
            return None, "// TODO: Cargo Action3 has no default target"
        target = _action3_target(
            default_node, nodes_by_name, action2_by_ref_id
        )
        if target.startswith("// TODO:"):
            return None, target
        return target, None
    return None, None


def _prepare_cargo_sprite(
    props: list[tuple[str, object]],
) -> tuple[str | None, object | None]:
    """Znajduje pierwszy proprietà sprite/icon_sprite i jego wartość."""
    sprite_source = None
    sprite_value = None
    for source_name, value in props:
        if source_name in {"icon_sprite", "sprite"}:
            sprite_source = source_name
            sprite_value = value
            break
    return sprite_source, sprite_value


def _prepare_cargo_action3(
    cargo_id: object,
    sprite_value: object | None,
    all_nodes: list[Node] | None,
) -> tuple[str | None, str | None]:
    """Znajduje cel Action3 dla nowego sprite'a cargo (0xFFFF)."""
    is_new_cargo_sprite = (
        isinstance(sprite_value, int)
        and not isinstance(sprite_value, bool)
        and sprite_value == 0xFFFF
    )
    if not is_new_cargo_sprite or all_nodes is None:
        return None, None
    cargo_id_int = (
        _ast_integer(cargo_id) if not isinstance(cargo_id, int) else cargo_id
    )
    return _find_cargo_action3(cargo_id_int, all_nodes)


def _emit_cargo_sprite_property(
    lines: list[str],
    source_name: str,
    value: object,
    sprite_value: object | None,
    cargo_action3_error: str | None,
) -> bool:
    """Emituje właściwość sprite/icon_sprite.

    Zwraca True gdy właściwość została obsłużona.
    """
    if source_name not in {"icon_sprite", "sprite"}:
        return False
    if not isinstance(sprite_value, int) or isinstance(sprite_value, bool):
        lines.append(f"        // TODO: Cannot decode {source_name}: {value!r}")
        return True
    if sprite_value == 0xFFFF:
        if cargo_action3_error is not None:
            lines.append(f"        {cargo_action3_error}")
        lines.append("        sprite: NEW_CARGO_SPRITE;")
    else:
        lines.append(f"        sprite: {value};")
    return True


def _emit_cargo_label_property(
    lines: list[str],
    source_name: str,
    value: object,
) -> bool:
    """Emituje właściwość cargo_label.

    Zwraca True gdy właściwość została obsłużona.
    """
    if source_name != "label":
        return False
    if isinstance(value, bytes):
        lines.append(
            f'        cargo_label: "{value.decode("latin-1")}";'
        )
    elif isinstance(value, str):
        lines.append(f'        cargo_label: "{value}";')
    else:
        lines.append(f"        cargo_label: {value};")
    return True


def _emit_cargo_weight(
    lines: list[str],
    source_name: str,
    value: object,
) -> bool:
    """Emituje właściwość weight.

    Zwraca True gdy właściwość została obsłużona.
    """
    if source_name != "weight":
        return False
    if isinstance(value, int) and not isinstance(value, bool):
        lines.append(f"        weight: {_format_cargo_weight(value)};")
    else:
        lines.append(f"        // TODO: Cannot decode weight: {value!r}")
    return True


def _emit_cargo_base_price(
    lines: list[str],
    source_name: str,
    value: object,
) -> bool:
    """Emituje właściwość base_price jako price_factor.

    Zwraca True gdy właściwość została obsłużona.
    """
    if source_name != "base_price":
        return False
    if isinstance(value, int) and not isinstance(value, bool):
        lines.append(
            f"        price_factor: {_format_price_factor(value)};"
        )
    else:
        lines.append(
            f"        // TODO: Cannot decode base_price: {value!r}"
        )
    return True


def _emit_cargo_cargo_classes(
    lines: list[str],
    source_name: str,
    value: object,
) -> bool:
    """Emituje właściwość cargo_classes.

    Zwraca True gdy właściwość została obsłużona.
    """
    if source_name != "cargo_classes":
        return False
    formatted, todo = _format_cargo_classes(value)
    if todo is not None:
        lines.append(f"        {todo}")
    lines.append(f"        cargo_classes: {formatted};")
    return True


def _emit_cargo_town_effect(
    lines: list[str],
    source_name: str,
    value: object,
    effect_formatter,
    nml_name: str,
) -> bool:
    """Emituje właściwość efektu miasta (town_growth_effect / town_production_effect).

    Zwraca True gdy właściwość została obsłużona.
    """
    if source_name not in {"town_growth_effect", "town_production_effect"}:
        return False
    effect = effect_formatter(value)
    if effect is not None:
        lines.append(f"        {nml_name}: {effect};")
    else:
        lines.append(
            f"        // TODO: Cannot decode {source_name}: {value!r}"
        )
    return True


def _emit_cargo_town_multiplier(
    lines: list[str],
    source_name: str,
    value: object,
    nml_name: str,
) -> bool:
    """Emituje mnożnik efektu miasta (town_growth_multiplier / town_production_multiplier).

    Zwraca True gdy właściwość została obsłużona.
    """
    if source_name not in {"town_growth_multiplier", "town_production_multiplier"}:
        return False
    if isinstance(value, int) and not isinstance(value, bool):
        lines.append(
            f"        {nml_name}: {_format_cargo_factor(value, 256)};"
        )
    else:
        lines.append(
            f"        // TODO: Cannot decode {source_name}: {value!r}"
        )
    return True


_TEXT_CARGO_PROPERTIES = frozenset(
    {
        "type_name",
        "unit_name",
        "one_text",
        "many_text",
        "units_of_cargo",
        "items_of_cargo",
        "type_abbreviation",
        "cargo_label",
    }
)


def _emit_cargo_text_property(
    lines: list[str],
    source_name: str,
    value: object,
    target_name: str,
) -> bool:
    """Emituje właściwość tekstową cargo (type_name, unit_name, itp.).

    Zwraca True gdy właściwość została obsłużona.
    """
    if source_name not in _TEXT_CARGO_PROPERTIES:
        return False
    if isinstance(value, int) and not isinstance(value, bool):
        text_constant = _format_contextual_constant(
            value, "text_string", f"0x{value:04X}"
        )
        lines.append(f"        {target_name}: {text_constant};")
    elif isinstance(value, str):
        lines.append(f"        {target_name}: {json.dumps(value)};")
    else:
        lines.append(
            f"        // TODO: Cannot decode {source_name}: {value!r}"
        )
    return True


_NUMERIC_CARGO_PROPERTIES = frozenset(
    {
        "bit_number",
        "number",
        "penalty_lowerbound",
        "single_penalty_length",
        "station_list_colour",
        "cargo_payment_list_colour",
        "is_freight",
        "callback_flags",
        "capacity_multiplier",
    }
)


def _emit_cargo_numeric_property(
    lines: list[str],
    source_name: str,
    value: object,
    target_name: str,
) -> bool:
    """Emituje właściwość numeryczną cargo.

    Zwraca True gdy właściwość została obsłużona.
    """
    if source_name not in _NUMERIC_CARGO_PROPERTIES:
        return False
    if isinstance(value, int) and not isinstance(value, bool):
        lines.append(f"        {target_name}: {value};")
    else:
        lines.append(
            f"        // TODO: Cannot decode {source_name}: {value!r}"
        )
    return True


def _emit_cargo_default_property(
    lines: list[str],
    source_name: str,
    value: object,
    target_name: str,
) -> bool:
    """Emituje właściwość cargo przez mapowanie lub NOTE.

    Zwraca True gdy właściwość została obsłużona.
    """
    if target_name is None:
        lines.append(
            f"        // TODO: Unsupported cargo property "
            f"{source_name!r}: {value!r}"
        )
        return True
    lines.append(f"        {target_name}: {value};")
    return True


def _emit_cargo_properties(
    lines: list[str],
    props: list[tuple[str, object]],
    sprite_value: object | None,
    cargo_action3_error: str | None,
    cargo_labels_table,
) -> None:
    """Koordynuje emisję właściwości cargo w ustalonej kolejności."""
    for source_name, value in props:
        target_name = CARGO_PROPERTY_MAP.get(source_name)

        if _emit_cargo_sprite_property(
            lines, source_name, value, sprite_value, cargo_action3_error
        ):
            continue
        if _emit_cargo_label_property(lines, source_name, value):
            continue
        if _emit_cargo_weight(lines, source_name, value):
            continue
        if _emit_cargo_base_price(lines, source_name, value):
            continue
        if _emit_cargo_cargo_classes(lines, source_name, value):
            continue
        if _emit_cargo_town_effect(
            lines, source_name, value, _format_town_growth_effect,
            "town_growth_effect",
        ):
            continue
        if _emit_cargo_town_effect(
            lines, source_name, value, _format_town_production_effect,
            "town_production_effect",
        ):
            continue
        if _emit_cargo_town_multiplier(
            lines, source_name, value, "town_growth_multiplier",
        ):
            continue
        if _emit_cargo_town_multiplier(
            lines, source_name, value, "town_production_multiplier",
        ):
            continue
        if source_name in _TEXT_CARGO_PROPERTIES:
            if _emit_cargo_text_property(lines, source_name, value, target_name):
                continue
        if source_name in _NUMERIC_CARGO_PROPERTIES:
            if _emit_cargo_numeric_property(lines, source_name, value, target_name):
                continue
        if _emit_cargo_default_property(lines, source_name, value, target_name):
            continue


def _build_cargo_definition(
    cargo_id: object,
    props: list[tuple[str, object]],
    declared_items: set[tuple[str, str]] | None = None,
    cargo_labels: object = None,
    all_nodes: list[Node] | None = None,
) -> str:
    """Buduje pełną definicję cargo jako ciąg NML."""
    prop_values = dict(props)

    lines = [
        _format_item_header(
            "FEAT_CARGOS",
            f"cargo_{cargo_id}",
            cargo_id,
            declared_items,
        ),
        "    property {",
    ]

    sprite_source, sprite_value = _prepare_cargo_sprite(props)
    cargo_action3_target, cargo_action3_error = _prepare_cargo_action3(
        cargo_id, sprite_value, all_nodes
    )

    _emit_cargo_properties(
        lines,
        list(prop_values.items()),
        sprite_value,
        cargo_action3_error,
        None,
    )

    lines.append("    }")

    is_new_cargo_sprite = (
        isinstance(sprite_value, int)
        and not isinstance(sprite_value, bool)
        and sprite_value == 0xFFFF
    )
    if is_new_cargo_sprite and cargo_action3_target is not None:
        lines.append("    graphics {")
        lines.append(f"        default: {cargo_action3_target}")
        lines.append("    }")

    lines.append("}")
    return _mark_generator_comments("\n".join(lines))


def _generate_cargo_define(
    cargo_id: object,
    props: list[tuple[str, object]],
    declared_items: set[tuple[str, str]] | None = None,
    cargo_labels: object = None,
    all_nodes: list[Node] | None = None,
) -> str:
    return _build_cargo_definition(
        cargo_id, props, declared_items, cargo_labels, all_nodes
    )

def _prepare_define(
    node: Node,
    declared_items: set[tuple[str, str]] | None,
    cargo_labels: CargoTable | Mapping[int, str] | None,
) -> tuple[str, object, list[tuple[str, object]] | None, CargoTable | None]:
    """Przygotowuje wspólne dane potrzebne do generowania definicji."""
    args = get_arguments(node)
    feature = _feature(args.get("feature", "UNKNOWN"))
    item_id = args.get("id", "UNKNOWN")
    props = _define_properties(node, args.get("props", {}))
    if cargo_labels is None and isinstance(declared_items, (CargoTable, Mapping)):
        cargo_labels = declared_items
        declared_items = None
    table = _coerce_cargo_table(cargo_labels)
    return feature, item_id, props, table


def _dispatch_define_feature(
    feature: str,
    item_id: object,
    props: list[tuple[str, object]],
    declared_items: set[tuple[str, str]] | None,
    table: CargoTable | None,
    all_nodes: list[Node] | None,
) -> str | None:
    """Wybiera generator właściwy dla danego feature.

    Zwraca sformatowany wynik lub None gdy feature nie ma dedykowanego
    generatora (obsługiwane jest potem przez ścieżkę ogólną).
    """
    if feature == "FEAT_INDUSTRIES":
        return _generate_industry_define(item_id, props, declared_items, table)
    if feature == "FEAT_HOUSES":
        return _generate_house_define(item_id, props, declared_items, table)
    if feature == "FEAT_CARGOS":
        return _generate_cargo_define(
            item_id, props, declared_items, table, all_nodes
        )
    if feature in {"GLOBAL_VAR", "FEAT_GLOBAL_VAR"}:
        return f"// TODO: GLOBAL_VAR definition (id={item_id}) is not supported"
    return None


def generate_define(
    node: Node,
    declared_items: set[tuple[str, str]] | None = None,
    cargo_labels: CargoTable | Mapping[int, str] | None = None,
    all_nodes: list[Node] | None = None,
) -> str:
    # Etap 1: przygotowanie wejścia i wspólnych danych.
    feature, item_id, props, table = _prepare_define(
        node, declared_items, cargo_labels
    )

    logger.debug(
        "Define %s (%s): %d properties", item_id, feature, len(props) if props else 0
    )

    if props is None:
        return _mark_generator_comments(
            f"// TODO: Cannot parse Define properties (line {node.line})\n"
            f"// {node.source.replace(chr(10), chr(10) + '// ')}"
        )

    # Etap 2: rozpoznanie feature i przekazanie sterowania.
    dispatched = _dispatch_define_feature(
        feature, item_id, props, declared_items, table, all_nodes
    )
    if dispatched is not None:
        return _mark_generator_comments(dispatched)

    # Etap 3: ścieżka ogólna (FEAT_INDUSTRYTILES i pozostałe feature).
    if feature == "FEAT_INDUSTRYTILES":
        item_name = f"industry_tile_{item_id}"
    else:
        item_name = f"item_{str(item_id).replace('-', '_')}"

    lines = [
        _format_item_header(feature, item_name, item_id, declared_items),
        "    property {",
    ]

    if feature == "FEAT_INDUSTRYTILES":
        props = sorted(props, key=lambda prop: prop[0] != "substitute_type")

    cargo_acceptance: list[tuple[object, int]] = []
    cargo_errors: dict[int, str] = {}
    cargo_property_indices = [
        index
        for index, (source_name, _) in enumerate(props)
        if source_name in CARGO_ACCEPTANCE_PROPERTIES
    ]
    for index in cargo_property_indices:
        source_name, value = props[index]
        decoded = _decode_tile_acceptance(value)
        if decoded is None:
            cargo_errors[index] = (
                f"// TODO: Cannot decode {source_name} as cargo acceptance"
            )
        else:
            cargo_acceptance.extend(decoded)

    first_cargo_property = (
        cargo_property_indices[0] if cargo_property_indices else None
    )

    for index, (source_name, value) in enumerate(props):
        if feature == "FEAT_INDUSTRYTILES":
            if source_name == "override_type":
                lines.append(f"        override: {value};")
                continue

            if source_name in {
                "tile_acceptance_list",
                "accepted_cargos",
            }:
                entries = []
                missing: list[int] = []
                if isinstance(value, (tuple, list)):
                    if source_name == "tile_acceptance_list":
                        pairs = [
                            (value[index], value[index + 1])
                            for index in range(0, len(value) - 1, 2)
                        ]
                    else:
                        pairs = [
                            pair
                            for pair in value
                            if isinstance(pair, (tuple, list)) and len(pair) == 2
                        ]
                    for cargo_id, amount in pairs:
                        if not isinstance(amount, int):
                            continue
                        if table is None:
                            if source_name == "tile_acceptance_list":
                                if not (
                                    isinstance(cargo_id, int)
                                    and not isinstance(cargo_id, bool)
                                ):
                                    continue
                                cargo_label = f"CARGO_0x{cargo_id:02X}"
                            else:
                                if not isinstance(cargo_id, (int, str)):
                                    continue
                                cargo_label = (
                                    f"CARGO_0x{cargo_id:02X}"
                                    if isinstance(cargo_id, int)
                                    else cargo_id
                                )
                        else:
                            if not isinstance(cargo_id, (int, str)):
                                continue
                            fallback = (
                                f"CARGO_0x{cargo_id:02X}"
                                if isinstance(cargo_id, int)
                                else "CARGO_0x00"
                            )
                            cargo_label = _format_cargo_id(
                                cargo_id,
                                table,
                                quoted=False,
                                fallback=fallback,
                                missing=missing,
                            )
                        entries.append(f"[{cargo_label}, {amount}]")
                if entries:
                    if table is None:
                        lines.append(
                            "        // TODO: Replace CARGO_0xXX placeholders "
                            "with cargo labels from the cargo translation table."
                        )
                    elif missing:
                        indices = ", ".join(
                            f"0x{cargo_id:02X}" for cargo_id in missing
                        )
                        lines.append(
                            f"        // WARNING: cargo index/indices {indices} "
                            "not found in cargotable; kept CARGO_0xXX "
                            "placeholder(s)."
                        )
                    lines.append(
                        f"        accepted_cargos: [{', '.join(entries)}];"
                    )
                else:
                    lines.append(
                        f"        // TODO: Cannot decode {source_name}: {value!r}"
                    )
                continue
            if source_name == "badges":
                if isinstance(value, (tuple, list)):
                    formatted_badges = ", ".join(
                        repr(badge) if isinstance(badge, str) else str(badge)
                        for badge in value
                    )
                    lines.append(
                            f"        badges: [{formatted_badges}];"
                    )
                else:
                    lines.append(f"        // TODO: Cannot decode badges: {value!r}")
                continue
            if source_name in CARGO_ACCEPTANCE_PROPERTIES:
                if index in cargo_errors:
                    lines.append(f"        {cargo_errors[index]}")
                if index == first_cargo_property and cargo_acceptance:
                    missing: list[int] = []
                    if table is None:
                        cargo_pairs = ", ".join(
                            f"[{cargo_id}, {amount}]"
                            for cargo_id, amount in cargo_acceptance
                        )
                    else:
                        formatted_pairs = []
                        for cargo_id, amount in cargo_acceptance:
                            if isinstance(cargo_id, int) and not isinstance(
                                cargo_id, bool
                            ):
                                cargo_label = _format_cargo_id(
                                    cargo_id,
                                    table,
                                    quoted=False,
                                    fallback=str(cargo_id),
                                    missing=missing,
                                )
                            else:
                                cargo_label = str(cargo_id)
                            formatted_pairs.append(
                                f"[{cargo_label}, {amount}]"
                            )
                        cargo_pairs = ", ".join(formatted_pairs)
                        if missing:
                            indices = ", ".join(
                                f"0x{cargo_id:02X}" for cargo_id in missing
                            )
                            lines.append(
                                f"        // WARNING: cargo index/indices "
                                f"{indices} not found in cargotable; kept "
                                "numeric value(s)."
                            )
                    lines.append(f"        accepted_cargos: [{cargo_pairs}];")
                continue
            if source_name == "cb_flags":
                formatted_value, todo = _format_bitmask(
                    value,
                    INDUSTRY_TILE_CALLBACK_FLAGS,
                    source_name,
                )
                if todo is not None:
                    lines.append(f"        {todo}")
                lines.append(
                    "        // Legacy callback flags are handled through "
                    "the modern callbacks block: "
                    f"{formatted_value}"
                )
                continue
            if source_name == "anim_info":
                animation_info, todo = _format_animation_info(value)
                if todo is not None:
                    lines.append(f"        {todo}")
                if animation_info is not None:
                    lines.append(f"        animation_info: {animation_info};")
                continue

        target_name = DEFINE_PROPERTY_MAP.get(source_name)
        if target_name is None:
            lines.append(
                f"        // TODO: Unsupported property {source_name!r}: {value!r}"
            )
            continue
        if feature == "FEAT_INDUSTRYTILES" and source_name in BITMASK_PROPERTIES:
            named_flags = ()
            if source_name == "land_shape_flags":
                named_flags = LAND_SHAPE_FLAGS
            elif source_name == "flags":
                named_flags = INDUSTRY_TILE_SPECIAL_FLAGS
            elif source_name == "cb25_triggers":
                named_flags = INDUSTRY_TILE_ANIMATION_TRIGGERS
            formatted_value, todo = _format_bitmask(
                value,
                named_flags,
                source_name,
                nml_bitmask=True,
            )
            if todo is not None:
                lines.append(f"        {todo}")
            value = formatted_value
        lines.append(f"        {target_name}: {value};")

    lines.extend(["    }", "}"])

    return _mark_generator_comments("\n".join(lines))


def _format_callback_amount(value: object) -> str:
    if isinstance(value, bool):
        return "1" if value else "0"
    if isinstance(value, int):
        return str(value)
    if isinstance(value, str):
        return value
    return "0"


def _format_callback_register_amount(register: object) -> str | None:
    if isinstance(register, bool):
        return None
    if isinstance(register, int):
        return f"LOAD_TEMP({_format_register_address(str(register))})"
    if isinstance(register, str):
        return register
    return None


def _format_callback_register_pair(
    prefix: str, index: int, register: object
) -> str | None:
    amount = _format_callback_register_amount(register)
    if amount is None:
        return None
    return f"{prefix}_{index}: {amount};"


def _format_produce_call(
    callback_name: str,
    consume_pairs: list[str],
    produce_pairs: list[str],
    run_again: str | None = None,
) -> str:
    lines = [f"produce({callback_name},"]
    lines.append(
        "    [" + " ".join(consume_pairs) + "],"
        if consume_pairs
        else "    [],"
    )
    if run_again is not None:
        lines.append("    [" + " ".join(produce_pairs) + "],")
        lines.append(f"    {run_again})")
    else:
        lines.append("    [" + " ".join(produce_pairs) + "]")
        lines.append(")")
    return _mark_generator_comments("\n".join(lines))


def _format_callback_path(path: object) -> str:
    if isinstance(path, (list, tuple)):
        return "[" + ", ".join(str(part) for part in path) + "]"
    return str(path)


def _format_callback_ref(
    callback_name: str,
    diagnostics: Mapping[str, object] | None,
) -> str:
    if isinstance(diagnostics, Mapping):
        ref_ids = diagnostics.get("callback_ref_ids")
        if isinstance(ref_ids, Mapping) and callback_name in ref_ids:
            ref_id = ref_ids[callback_name]
            if isinstance(ref_id, int) and not isinstance(ref_id, bool):
                return f"{callback_name} (ref_id=0x{ref_id:X})"
    return callback_name


def _format_callback_linkage_todo(
    callback_name: str,
    diagnostics: Mapping[str, object] | None,
    industry_id: int | None,
    cargo_prop: str,
    slot: str,
) -> str | None:
    """Return a detailed TODO when the callback's industry linkage is unknown.

    ``None`` means the caller has no industries to blame and should fall back to
    anonymous register placeholders.
    """
    if not isinstance(diagnostics, Mapping):
        if industry_id is None:
            return None
        return (
            f"// TODO: Industry {industry_id} links uniquely to production "
            f"callback {callback_name!r}, but the industry has no {cargo_prop} "
            f"data; cannot map the {slot} cargo register."
        )

    callbacks = diagnostics.get("callbacks")
    callback_diag = (
        callbacks.get(callback_name)
        if isinstance(callbacks, Mapping)
        else None
    )
    reason = (
        callback_diag.get("reason")
        if isinstance(callback_diag, Mapping)
        else None
    )
    industries = (
        callback_diag.get("industries")
        if isinstance(callback_diag, Mapping)
        else None
    )

    if (
        reason == "shared_callback"
        and isinstance(industries, Mapping)
        and industries
    ):
        ids = ", ".join(str(ind) for ind in industries)
        callback_label = _format_callback_ref(callback_name, diagnostics)
        details = "; ".join(
            f"industry {ind} path {_format_callback_path(path)}"
            for ind, path in industries.items()
        )
        return (
            f"// TODO: Production callback {callback_label!r} is shared by "
            f"multiple industries ({ids}); Cannot determine which industry's "
            f"{cargo_prop} applies to its {slot} cargo. {details}. Resolve the "
            "industry linkage before compiling."
        )

    if reason == "unique" and isinstance(industries, Mapping) and industries:
        ind = next(iter(industries))
        path = _format_callback_path(industries[ind])
        return (
            f"// TODO: Industry {ind} links uniquely to production callback "
            f"{_format_callback_ref(callback_name, diagnostics)!r} (path {path}), "
            f"but the industry has no {cargo_prop} data; cannot map its "
            f"{slot} cargo register."
        )

    unresolved = diagnostics.get("industry_unresolved")
    if isinstance(unresolved, Mapping) and unresolved:
        details = []
        for ind, info in unresolved.items():
            if isinstance(info, (list, tuple)) and len(info) >= 2:
                path, why = info[0], info[1]
                details.append(
                    f"industry {ind} path {_format_callback_path(path)} ({why})"
                )
            else:
                details.append(f"industry {ind}")
        return (
            f"// TODO: Production callback "
            f"{_format_callback_ref(callback_name, diagnostics)!r} is not "
            f"linked to any industry; Cannot determine the industry linkage "
            f"for its {slot} cargo ({cargo_prop}). Unresolved industries: "
            + "; ".join(details)
            + ". Resolve the industry linkage before compiling."
        )

    return (
        f"// TODO: Production callback "
        f"{_format_callback_ref(callback_name, diagnostics)!r} is not linked "
        f"to any industry; Cannot determine the industry linkage for its "
        f"{slot} cargo ({cargo_prop}). Resolve the industry linkage before "
        f"compiling."
    )


def _format_callback_cargo_note(
    callback_name: str,
    diagnostics: Mapping[str, object] | None,
    industry_id: int | None,
    industry_present: bool,
    cargo_prop: str,
    slot: str,
) -> str | None:
    todo = _format_callback_linkage_todo(
        callback_name, diagnostics, industry_id, cargo_prop, slot
    )
    if todo is not None:
        return todo
    if industry_present:
        return (
            f"// TODO: Cannot determine {slot} cargo for production callback "
            f"{callback_name!r}; industry linkage is ambiguous."
        )
    return None


def _format_produce_call_with_notes(
    callback_name: str,
    consume_pairs: list[str],
    produce_pairs: list[str],
    run_again: str,
    notes: list[str],
) -> str:
    lines = [
        note if note.startswith("//") else f"// {note}"
        for note in notes
    ]
    lines.append(f"produce({callback_name},")
    lines.append(
        "    [" + " ".join(consume_pairs) + "],"
        if consume_pairs
        else "    [],"
    )
    lines.append("    [" + " ".join(produce_pairs) + "],")
    lines.append(f"    {run_again})")
    return _mark_generator_comments("\n".join(lines))


def generate_define_multiple(
    node: Node,
    declared_items: set[tuple[str, str]] | None = None,
    cargo_labels: CargoTable | Mapping[int, str] | None = None,
    all_nodes: list[Node] | None = None,
) -> str:
    """Generate NML for DefineMultiple (Action 0 with multiple items).

    Non-global features are expanded into ordinary Define nodes and generated by
    generate_define, including HOUSE.  GLOBAL_VAR with a cargo_table generates a
    cargotable block; other GLOBAL_VAR combinations fall back to a TODO stub.
    """
    args = get_arguments(node)
    feature = _feature(args.get("feature", "UNKNOWN"))
    raw_feature = args.get("feature", "UNKNOWN")
    first_id = args.get("first_id")
    count = args.get("count")
    props_raw = args.get("props", {})

    # Expand DefineMultiple into ordinary Define objects for non-global features.
    if feature not in {"GLOBAL_VAR", "FEAT_GLOBAL_VAR"}:
        if not isinstance(first_id, int) or isinstance(first_id, bool):
            return _mark_generator_comments(
                f"// TODO: DefineMultiple has invalid first_id (line {node.line})\n"
                f"// {node.source.replace(chr(10), chr(10) + '// ')}"
            )
        if not isinstance(count, int) or isinstance(count, bool) or count < 0:
            return _mark_generator_comments(
                f"// TODO: DefineMultiple has invalid count (line {node.line})\n"
                f"// {node.source.replace(chr(10), chr(10) + '// ')}"
            )
        if not isinstance(props_raw, dict):
            return _mark_generator_comments(
                f"// TODO: DefineMultiple has invalid props (line {node.line})\n"
                f"// {node.source.replace(chr(10), chr(10) + '// ')}"
            )
        for key, value in props_raw.items():
            if not isinstance(value, list) or len(value) != count:
                return _mark_generator_comments(
                    f"// TODO: DefineMultiple property {key!r} has invalid length "
                    f"(line {node.line})\n"
                    f"// {node.source.replace(chr(10), chr(10) + '// ')}"
                )

        from ..parser import Node
        import ast as _ast

        outputs = []
        for index in range(count):
            item_id = first_id + index
            item_props = {}
            for key, value in props_raw.items():
                item_props[key] = value[index]
            # For FEAT_HOUSES, skip records whose substitute is an additional
            # tile of a multi-tile house (per old_houses mapping).
            if feature == "FEAT_HOUSES":
                sub = item_props.get("substitute")
                if isinstance(sub, int) and not isinstance(sub, bool):
                    if sub in _OLD_HOUSE_ADDITIONAL_TILES:
                        continue
            # Build source string and parse to a Define node.
            props_repr = repr(item_props)
            source = (
                f"Define(feature={raw_feature!r}, id={item_id}, "
                f"props={props_repr})"
            )
            parsed = _ast.parse(source).body[0]
            call = parsed.value
            synthetic = Node("Define", None, call, node.line, source)
            outputs.append(
                generate_define(
                    synthetic, declared_items, cargo_labels, all_nodes
                )
            )
        return "\n".join(outputs)

    props = _define_properties(node, args.get("props", {}))

    if props is None:
        return _mark_generator_comments(
            f"// TODO: Cannot parse DefineMultiple properties (line {node.line})\n"
            f"// {node.source.replace(chr(10), chr(10) + '// ')}"
        )

    # Look for cargo_table property.
    cargo_table_entries = None
    for key, value in props:
        if key == "cargo_table":
            cargo_table_entries = value
            break

    if cargo_table_entries is None:
        return _mark_generator_comments(
            f"// TODO: DefineMultiple GLOBAL_VAR without cargo_table "
            f"(line {node.line})\n"
            f"// {node.source.replace(chr(10), chr(10) + '// ')}"
        )

    if not isinstance(cargo_table_entries, list):
        return _mark_generator_comments(
            f"// TODO: DefineMultiple cargo_table is not a list "
            f"(line {node.line})\n"
            f"// {node.source.replace(chr(10), chr(10) + '// ')}"
        )

    lines = ["cargotable {"]
    for entry in cargo_table_entries:
        if isinstance(entry, bytes):
            text = entry.decode("latin-1")
        elif isinstance(entry, str):
            text = entry
        else:
            text = str(entry)
        lines.append(f'    "{text}",')
    # Remove the trailing comma from the last entry.
    if lines[-1].endswith(","):
        lines[-1] = lines[-1][:-1]
    lines.append("}")
    return "\n".join(lines) + "\n"


def _format_nml_text(text: str | bytes) -> str:
    """Format text as NML string literal.

    Backslashes and double quotes are escaped; carriage returns are
    converted to newlines; non-ASCII characters are kept as-is.
    """
    if isinstance(text, bytes):
        text = text.decode("latin-1")
    text = text.replace("\\", "\\\\")
    text = text.replace('"', '\\"')
    text = text.replace("\r", "\\n")
    text = text.replace("\n", "\\n")
    return '"' + text + '"'


def generate_set_description(node: Node) -> str:
    """Generate NML grf block for SetDescription.

    Emits grfid, name, desc, version and min_compatible_version.
    Name and description are emitted as direct text literals.
    """
    args = get_arguments(node)

    grfid = args.get("grfid")
    name = args.get("name")
    description = args.get("description")

    if grfid is None:
        return ""

    if isinstance(grfid, bytes):
        grfid_text = _format_grfid(grfid)
    elif isinstance(grfid, str):
        grfid_text = _format_nml_text(grfid)
    else:
        return ""

    name_text = _format_nml_text(name) if isinstance(name, (str, bytes)) else '""'
    desc_text = _format_nml_text(description) if isinstance(description, (str, bytes)) else '""'

    lines = [
        "grf {",
        f"    grfid: {grfid_text};",
        f"    name: {name_text};",
        f"    desc: {desc_text};",
        "    version: 1;",
        "    min_compatible_version: 1;",
        "}",
    ]
    return "\n".join(lines) + "\n"


def _build_version0_pairs(
    inputs: object,
    outputs: object,
    do_again: object,
    acceptance_cargo_ids: list[int] | None,
    production_cargo_ids: list[int] | None,
    table: CargoTable | None,
    missing: list[int],
) -> tuple[list[str], list[str], str | None]:
    """Buduje pary consume/produce dla wersji 0 callbacku.

    Wersja 0 używa wartości literałowych (kwot), nie numerów rejestrów.
    Cargo types są niejawne — odpowiadają accepted/produced cargoes
    w kolejności zdefiniowanej przez acceptance_cargo/production_cargo.
    Kwota 0 oznacza brak konsumpcji/produkcji dla danego slota.
    """
    consume_pairs: list[str] = []
    if isinstance(inputs, (tuple, list)):
        for index, amount in enumerate(inputs[:3], start=1):
            if amount == 0:
                continue
            if (
                acceptance_cargo_ids
                and index - 1 < len(acceptance_cargo_ids)
            ):
                cargo_id = acceptance_cargo_ids[index - 1]
                label = _format_cargo_id(
                    cargo_id,
                    table,
                    quoted=False,
                    fallback=f"CARGO_0x{cargo_id:02X}",
                    missing=missing,
                )
            else:
                label = f"CARGO_INPUT_{index}"
            consume_pairs.append(
                f"{label}: {_format_callback_amount(amount)};"
            )

    produce_pairs: list[str] = []
    if isinstance(outputs, (tuple, list)):
        for index, amount in enumerate(outputs[:2], start=1):
            if amount == 0:
                continue
            if (
                production_cargo_ids
                and index - 1 < len(production_cargo_ids)
            ):
                cargo_id = production_cargo_ids[index - 1]
                label = _format_cargo_id(
                    cargo_id,
                    table,
                    quoted=False,
                    fallback=f"CARGO_0x{cargo_id:02X}",
                    missing=missing,
                )
            else:
                label = f"CARGO_OUTPUT_{index}"
            produce_pairs.append(
                f"{label}: {_format_callback_amount(amount)};"
            )

    run_again: str | None = None
    if (
        isinstance(do_again, int)
        and not isinstance(do_again, bool)
        and do_again != 0
    ):
        run_again = str(do_again)

    return consume_pairs, produce_pairs, run_again


def _build_version1_pairs(
    inputs: object,
    outputs: object,
    do_again: object,
    acceptance_cargo_ids: list[int] | None,
    production_cargo_ids: list[int] | None,
    table: CargoTable | None,
    missing: list[int],
    callback_name: str,
    production_callback_diagnostics: Mapping[str, object] | None,
    industry_id: int | None,
    industry_present: bool,
) -> tuple[list[str], list[str], str, list[str]]:
    """Buduje pary consume/produce dla wersji 1 callbacku.

    Wersja 1 używa numerów rejestrów z mapowaniem na cargo IDs po pozycji.
    Gdy brak cargo IDs, generuje notatki diagnostyczne i używa etykiet
    CARGO_INPUT_N / CARGO_OUTPUT_N bez cargo ID.
    """
    notes: list[str] = []
    consume_pairs: list[str] = []

    if isinstance(inputs, (tuple, list)):
        if acceptance_cargo_ids:
            for index, register in enumerate(inputs[:3], start=1):
                if index - 1 >= len(acceptance_cargo_ids):
                    continue
                cargo_id = acceptance_cargo_ids[index - 1]
                pair = _register_pair_v1(
                    "CARGO_INPUT", index, cargo_id, register,
                    table, missing,
                )
                if pair is not None:
                    consume_pairs.append(pair)
        else:
            note = _format_callback_cargo_note(
                callback_name,
                production_callback_diagnostics,
                industry_id,
                industry_present,
                "acceptance_cargo",
                "input",
            )
            if note is not None:
                notes.append(note)
            for index, register in enumerate(inputs[:3], start=1):
                pair = _register_pair_v1(
                    "CARGO_INPUT", index, None, register,
                    table, missing,
                )
                if pair is not None:
                    consume_pairs.append(pair)

    produce_pairs: list[str] = []
    if isinstance(outputs, (tuple, list)):
        if production_cargo_ids:
            for index, register in enumerate(outputs[:2], start=1):
                if index - 1 >= len(production_cargo_ids):
                    continue
                cargo_id = production_cargo_ids[index - 1]
                pair = _register_pair_v1(
                    "CARGO_OUTPUT", index, cargo_id, register,
                    table, missing,
                )
                if pair is not None:
                    produce_pairs.append(pair)
        else:
            note = _format_callback_cargo_note(
                callback_name,
                production_callback_diagnostics,
                industry_id,
                industry_present,
                "production_cargo",
                "output",
            )
            if note is not None:
                notes.append(note)
            for index, register in enumerate(outputs[:2], start=1):
                pair = _register_pair_v1(
                    "CARGO_OUTPUT", index, None, register,
                    table, missing,
                )
                if pair is not None:
                    produce_pairs.append(pair)

    if isinstance(do_again, int) and not isinstance(do_again, bool):
        run_again = f"LOAD_TEMP({_format_register_address(str(do_again))})"
    else:
        run_again = _format_callback_amount(do_again)

    return consume_pairs, produce_pairs, run_again, notes


def _register_pair_v1(
    prefix: str,
    index: int,
    cargo_id: int | None,
    register: object,
    table: CargoTable | None,
    missing: list[int],
) -> str | None:
    """Buduje pojedynczą parę dla wersji 1 (cargo_id + rejestr)."""
    amount = _format_callback_register_amount(register)
    if amount is None:
        return None
    if cargo_id is not None and isinstance(cargo_id, int) and not isinstance(cargo_id, bool):
        label = _format_cargo_id(
            cargo_id, table, quoted=False,
            fallback=f"CARGO_0x{cargo_id:02X}", missing=missing,
        )
    else:
        label = f"{prefix}_{index}"
    return f"{label}: {amount};"


def _build_version2_lines(
    inputs: object,
    outputs: object,
    do_again: object,
    callback_name: str,
    table: CargoTable | None,
    missing: list[int],
) -> list[str]:
    """Buduje linie NML dla wersji 2 callbacku.

    Wersja 2 używa par (cargo_id, register) dla inputs i outputs.
    """
    lines: list[str] = []

    consume_pairs: list[str] = []
    if isinstance(inputs, (tuple, list)):
        for item in inputs:
            if isinstance(item, (tuple, list)) and len(item) == 2:
                cargo_id, register = item
                if isinstance(cargo_id, int) and isinstance(register, int):
                    label = _format_cargo_id(
                        cargo_id,
                        table,
                        quoted=False,
                        fallback=f"CARGO_0x{cargo_id:02X}",
                        missing=missing,
                    )
                    consume_pairs.append(
                        f"{label}: LOAD_TEMP({_format_register_address(str(register))});"
                    )

    produce_pairs: list[str] = []
    if isinstance(outputs, (tuple, list)):
        for item in outputs:
            if isinstance(item, (tuple, list)) and len(item) == 2:
                cargo_id, register = item
                if isinstance(cargo_id, int) and isinstance(register, int):
                    label = _format_cargo_id(
                        cargo_id,
                        table,
                        quoted=False,
                        fallback=f"CARGO_0x{cargo_id:02X}",
                        missing=missing,
                    )
                    produce_pairs.append(
                        f"{label}: LOAD_TEMP({_format_register_address(str(register))});"
                    )

    if consume_pairs or produce_pairs:
        if table is None:
            lines.append(
                "// TODO: Replace CARGO_0xXX placeholders with cargo labels."
            )
        elif missing:
            indices = ", ".join(f"0x{cargo_id:02X}" for cargo_id in missing)
            lines.append(
                f"// WARNING: cargo index/indices {indices} not found in "
                "cargotable; kept CARGO_0xXX placeholder(s)."
            )
        lines.append(f"produce({callback_name},")
        lines.append("    [" + " ".join(consume_pairs) + "],")
        lines.append("    [" + " ".join(produce_pairs) + "]")
        if isinstance(do_again, int):
            lines.append(f"    , LOAD_TEMP({_format_register_address(str(do_again))}))")
        else:
            lines.append(")")
    else:
        lines.append(
            "// TODO: Cannot decode version 2 cargo/register pairs "
            f"inputs={inputs!r}, outputs={outputs!r}"
        )
    return lines


def generate_industry_production_callback(
    node: Node,
    cargo_labels: CargoTable | Mapping[int, str] | None = None,
    production_cargo_ids: list[int] | None = None,
    acceptance_cargo_ids: list[int] | None = None,
    industry_present: bool = False,
    industry_id: int | None = None,
    production_callback_diagnostics: Mapping[str, object] | None = None,
) -> str:
    args = get_arguments(node)
    version = args.get("version")
    callback_name = node.name or f"industry_production_callback_{node.line}"
    inputs = args.get("inputs", [])
    outputs = args.get("outputs", [])
    do_again = args.get("do_again", 0)
    table = _coerce_cargo_table(cargo_labels)
    missing: list[int] = []

    if version == 0:
        consume_pairs, produce_pairs, run_again = _build_version0_pairs(
            inputs, outputs, do_again,
            acceptance_cargo_ids, production_cargo_ids,
            table, missing,
        )
        if run_again is not None:
            return _format_produce_call(
                callback_name, consume_pairs, produce_pairs, run_again
            )
        return _format_produce_call(
            callback_name, consume_pairs, produce_pairs
        )

    if version == 1:
        consume_pairs, produce_pairs, run_again, notes = _build_version1_pairs(
            inputs, outputs, do_again,
            acceptance_cargo_ids, production_cargo_ids,
            table, missing,
            callback_name,
            production_callback_diagnostics,
            industry_id, industry_present,
        )
        if notes:
            return _format_produce_call_with_notes(
                callback_name,
                consume_pairs,
                produce_pairs,
                run_again,
                notes,
            )
        return _format_produce_call(
            callback_name,
            consume_pairs,
            produce_pairs,
            run_again,
        )

    if version == 2:
        lines = _build_version2_lines(
            inputs, outputs, do_again,
            callback_name, table, missing,
        )
        return _mark_generator_comments("\n".join(lines))

    lines: list[str] = []
    lines.append(f"// TODO: Unsupported production callback version {version!r}")
    return _mark_generator_comments("\n".join(lines))
