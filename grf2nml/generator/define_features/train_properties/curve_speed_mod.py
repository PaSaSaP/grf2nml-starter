"""TRAIN curve_speed_mod property: formatter, adapter and registration.

Signed float −128..127.996 with 8 fractional bits. NML value = prop2E / 256.
"""

from __future__ import annotations

from ...property_specs import (
    PropertyContext,
    PropertyResult,
    PropertySpec,
    SpecialConfig,
)


def _format_train_curve_speed_mod(value: object) -> tuple[str | None, str | None]:
    if isinstance(value, bool) or not isinstance(value, int):
        return None, f"// TODO: Cannot decode curve_speed_mod: {value!r}"
    if not 0 <= value <= 0xFFFF:
        return None, f"// TODO: curve_speed_mod out of range: {value!r}"
    signed = value - 0x10000 if value > 0x7FFF else value
    mod = signed / 256
    return f"{mod:.4f}".rstrip("0").rstrip("."), None


def _adapt_train_curve_speed_mod(
    value: object, spec: PropertySpec, context: PropertyContext
) -> PropertyResult:
    formatted, todo = _format_train_curve_speed_mod(value)
    return PropertyResult(value=formatted, todo=todo)


CURVE_SPEED_MOD_SPEC = PropertySpec(
    "curve_speed_mod",
    "curve_speed_mod",
    "special",
    SpecialConfig(formatter=_adapt_train_curve_speed_mod),
)
