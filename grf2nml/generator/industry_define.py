"""industry_define — extracted from defines.py."""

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

def _format_industry_text_id(value: object) -> str | None:
    from .define_core import _format_text_id_placeholder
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

def _industry_cargo_types(
    produced_cargos: list[int],
    accepted_cargos: list[int],
    production_multipliers: object,
    input_multipliers: object,
    cargo_labels: CargoTable | Mapping[int, str] | None = None,
) -> tuple[list[str], str | None]:
    from .cargo_define import _format_cargo_id
    from .define_core import _format_factor_256
    table = _coerce_cargo_table(cargo_labels)
    missing: list[int] = []

    def cargo_entry(cargo_id: int, *, quoted: bool) -> str:
        return _format_cargo_id(
            cargo_id,
            table,
            quoted=quoted,
            fallback=f"CARGO_0x{cargo_id:02X}",
            missing=missing,
        )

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
    from .define_core import _format_item_header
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

