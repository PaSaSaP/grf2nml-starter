"""HOUSE availability_mask property: formatter, adapter and registration."""

from __future__ import annotations

from ...property_handlers import get_handler
from ...property_specs import (
    PropertyContext,
    PropertyResult,
    PropertySpec,
    SpecialConfig,
)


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


def _adapt_house_availability_mask(
    value: object, spec: PropertySpec, context: PropertyContext
) -> PropertyResult:
    formatted, todo = _format_house_availability_mask(value)
    return PropertyResult(value=formatted, todo=todo)


def _emit_availability_mask(lines: list[str], value: object) -> None:
    _res = get_handler("special").format(
        value, AVAILABILITY_MASK_SPEC, PropertyContext()
    )
    if _res.value is not None:
        lines.append(f"        availability_mask: {_res.value};")
    elif _res.todo is not None:
        lines.append(f"        {_res.todo}")


AVAILABILITY_MASK_SPEC = PropertySpec(
    "availability_mask",
    "availability_mask",
    "special",
    SpecialConfig(formatter=_adapt_house_availability_mask),
)
