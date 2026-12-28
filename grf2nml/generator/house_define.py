"""house_define — extracted from defines.py."""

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
    from .define_core import _format_text_id_placeholder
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
    from .cargo_define import _format_cargo_id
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
    from .cargo_define import _format_cargo_id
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
    from .cargo_define import _format_cargo_id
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

