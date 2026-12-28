"""cargo_define — extracted from defines.py."""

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
    from .define_core import _format_item_header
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

