"""TRAIN air_drag_coefficient property: formatter, adapter and registration.

Float 0–1. 0 = default (speed-dependent), 0x01 = no drag, 0xFF = max drag.
"""

from __future__ import annotations

from ...property_specs import (
    PropertyContext,
    PropertyResult,
    PropertySpec,
    SpecialConfig,
)


def _format_train_air_drag_coefficient(value: object) -> tuple[str | None, str | None]:
    if isinstance(value, bool) or not isinstance(value, int):
        return None, f"// TODO: Cannot decode air_drag_coefficient: {value!r}"
    if not 0 <= value <= 0xFF:
        return None, f"// TODO: air_drag_coefficient out of range: {value!r}"
    return str(value), None


def _adapt_train_air_drag_coefficient(
    value: object, spec: PropertySpec, context: PropertyContext
) -> PropertyResult:
    formatted, todo = _format_train_air_drag_coefficient(value)
    return PropertyResult(value=formatted, todo=todo)


AIR_DRAG_COEFFICIENT_SPEC = PropertySpec(
    "air_drag_coefficient",
    "air_drag_coefficient",
    "special",
    SpecialConfig(formatter=_adapt_train_air_drag_coefficient),
)
