"""house_define — extracted from defines.py."""

"""Generowanie bloków item/property dla konstrukcji Define (NML)."""

from typing import Callable, Mapping

from .property_specs import PropertyContext

from ..cargotable import CargoTable, _coerce_cargo_table
from .define_features.house_registry import HOUSE_REGISTRY
from .define_features.house_properties.availability_mask import (
    _emit_availability_mask,
)
from ..project_logging import get_logger
from ..parser import Node, NodeArguments
from .node_args import DefineMultipleArgs
from ..generator.action3 import (
    _feature,
)

from .define_features.house_data import (
    DEFAULT_HOUSE_SIZES,
    _HOUSE_MASTER_SUBSTITUTES,
    _OLD_HOUSE_ADDITIONAL_TILES,
    _STANDARD_HOUSE_PROPERTIES,
)


logger = get_logger("defines")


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
        args: DefineMultipleArgs = NodeArguments(node).normalized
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
            elif size == "HOUSE_SIZE_2X1":
                if substitute - master_substitute == 1:
                    slot = "graphics_west"
            elif size == "HOUSE_SIZE_1X2":
                if substitute - master_substitute == 1:
                    slot = "graphics_east"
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
    if declared_items is not None:
        declared_items.add(declared_key)

    return header, size_todo_line

def _emit_standard_house_property(
    lines: list[str], source_name: str, value: object, property_context: PropertyContext
) -> None:
    target_name = _STANDARD_HOUSE_PROPERTIES.get(source_name)
    if target_name is None:
        lines.append(
            f"        // TODO: Unsupported house property "
            f"{source_name!r}: {value!r}"
        )
        return
    from .property_handlers import get_handler

    spec = HOUSE_REGISTRY.get_property(target_name)
    res = get_handler(spec.handler).format(value, spec, property_context)
    if res.value is not None:
        lines.append(f"        {target_name}: {res.value};")
    elif res.todo is not None:
        lines.append(f"        {res.todo}")
    else:
        lines.append(f"        // TODO: Cannot decode {source_name}: {value!r}")

def _emit_house_properties(
    lines: list[str],
    prop_values: dict[str, object],
    group_lines: Mapping[str, list[str]],
    source_to_groups: Mapping[str, tuple[str, ...]],
    suppressed_sources: frozenset[str],
    property_context: PropertyContext
) -> None:
    """Emit HOUSE properties in source order, grouping multi-source properties."""
    emitted: set[str] = set()
    for source_name, value in prop_values.items():
        if source_name in suppressed_sources:
            continue
        groups = source_to_groups.get(source_name)
        if groups is not None:
            for group_key in groups:
                if group_key in emitted:
                    continue
                lines.extend(group_lines.get(group_key, ()))
                emitted.add(group_key)
            continue
        _emit_standard_house_property(lines, source_name, value, property_context)


def _generate_house_define(
    item_id: object,
    props: list[tuple[str, object]],
    declared_items: set[tuple[str, str]] | None = None,
    cargo_labels: CargoTable | Mapping[int, str] | None = None,
) -> str:
    prop_values = dict(props)
    table = _coerce_cargo_table(cargo_labels)
    missing: list[int] = []
    property_context = PropertyContext(values=prop_values, cargo_table=table, missing=missing)

    from .define_features.house_helpers import get_format_property, get_property_lines

    format_property = get_format_property(property_context)
    value_lines = get_property_lines(format_property)

    def build_building_flags() -> list[str]:
        return value_lines("building_flags", "building_flags", prop_values.get("flags"))

    def build_extra_flags() -> list[str]:
        return list(format_property("extra_flags", prop_values.get("extra_flags")).lines)

    def build_years() -> list[str]:
        return value_lines(
            "years_available", "years_available", prop_values.get("availability_years")
        )

    def build_callback() -> list[str]:
        res = format_property("callback_flags", prop_values.get("cb_flags1"))
        if res.value is not None:
            return [
                f"        // NOTICE: callback_flags is deprecated (original value: "
                f"{res.value})"
            ]
        if res.todo is not None:
            return [f"        {res.todo}"]
        return []

    def build_name() -> list[str]:
        return value_lines("name", "name", prop_values.get("name"))

    def build_accepted() -> list[str]:
        return list(format_property("accepted_cargos", prop_values.get("accepted_cargos")).lines)

    def build_random_colours() -> list[str]:
        return value_lines(
            "random_colours", "random_colours", prop_values.get("random_colours")
        )

    def build_animation() -> list[str]:
        return value_lines("animation_info", "animation_info", prop_values.get("animation_frames"))

    def build_watched() -> list[str]:
        res = format_property("watched_cargo_types", prop_values.get("watched_cargo_types"))
        if res.value is not None:
            out = [f"        watched_cargo_types: {res.value};"]
            if table is None:
                out.append(
                    "        // TODO: Replace CARGO_0xXX placeholders with cargo "
                    "labels from the cargo translation table."
                )
            return out
        if res.todo is not None:
            return [f"        {res.todo}"]
        return []

    def build_probability() -> list[str]:
        return value_lines("probability", "probability", prop_values.get("probability"))

    def build_availability_mask() -> list[str]:
        out: list[str] = []
        _emit_availability_mask(out, prop_values.get("availability_mask"))
        return out

    group_specs: list[tuple[str, tuple[str, ...], Callable[[], list[str]]]] = [
        ("building_flags", ("flags", "extra_flags"), build_building_flags),
        ("extra_flags", ("extra_flags",), build_extra_flags),
        ("years_available", ("availability_years", "min_year", "max_year"), build_years),
        ("callback_flags", ("cb_flags1", "cb_flags2"), build_callback),
        ("name", ("name",), build_name),
        ("accepted_cargos", ("accepted_cargo", "tile_acceptance"), build_accepted),
        ("random_colours", ("random_colours",), build_random_colours),
        ("animation_info", ("animation_frames",), build_animation),
        ("watched_cargo_types", ("watched_cargo_types",), build_watched),
        ("probability", ("probability",), build_probability),
        ("availability_mask", ("availability_mask",), build_availability_mask),
    ]

    source_to_groups: dict[str, list[str]] = {}

    group_lines: dict[str, list[str]] = {}
    for group_key, sources, builder in group_specs:
        if any(source in prop_values for source in sources):
            group_lines[group_key] = builder()

        for source in sources:
            source_to_groups.setdefault(source, []).append(group_key)

    source_to_groups = {
        source: tuple(groups)
        for source, groups in source_to_groups.items()
    }
    suppressed_sources = frozenset(
        {
            "substitute",
            "passengers_acceptance",
            "mail_acceptance",
            "goods_acceptance",
        }
    )

    substitute_value = prop_values.get("substitute")
    header, size_todo_line = _build_house_header(
        item_id, substitute_value, declared_items
    )

    lines = [header, "    property {"] + (
        [size_todo_line] if size_todo_line is not None else []
    )

    if "substitute" in prop_values:
        value = prop_values["substitute"]
        res = format_property("substitute", value)
        if res.value is not None:
            lines.append(f"        substitute: {res.value};")
        else:
            lines.append(f"        // TODO: Cannot decode substitute: {value!r}")

    _emit_house_properties(
        lines,
        prop_values,
        group_lines,
        source_to_groups,
        suppressed_sources,
        property_context
    )

    lines.extend(["    }", "}"])
    return "\n".join(lines)

