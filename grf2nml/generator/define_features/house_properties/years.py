"""HOUSE years_available property: formatter, adapter and registration."""

from __future__ import annotations

from ...property_specs import (
    PropertyContext,
    PropertyResult,
    PropertySpec,
    SpecialConfig,
)


def _format_house_years_available(
    prop_a: object, min_year: object, max_year: object
) -> tuple[str | None, str | None]:
    if prop_a is None and min_year is None and max_year is None:
        return None, None
    default_min = None
    default_max = None
    if isinstance(prop_a, int) and not isinstance(prop_a, bool) and 0 <= prop_a <= 0xFFFF:
        default_min = 1920 + (prop_a & 0xFF)
        high_byte = (prop_a >> 8) & 0xFF
        # End year above 150 (i.e. byte 0xFF) means "forever" -> 0xFFFF.
        default_max = 0xFFFF if high_byte == 0xFF else 1920 + high_byte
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
    if max_value == 0xFF or max_value == 0xFFFF:
        max_value = 0xFFFF
        max_value_hex = True
    else:
        max_value_hex = False
    max_text = f"0x{max_value:X}" if max_value_hex else str(max_value)
    return f"[{min_value}, {max_text}]", None


def _adapt_house_years_available(
    value: object, spec: PropertySpec, context: PropertyContext
) -> PropertyResult:
    years, todo = _format_house_years_available(
        context.values.get("availability_years"),
        context.values.get("min_year"),
        context.values.get("max_year"),
    )
    return PropertyResult(value=years, todo=todo)


YEARS_AVAILABLE_SPEC = PropertySpec(
    "availability_years",
    "years_available",
    "special",
    SpecialConfig(formatter=_adapt_house_years_available),
)
