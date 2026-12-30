"""TRAIN tractive_effort_coefficient property: formatter, adapter and registration.

Float 0–1. GRF raw: 0xFF = weight×1, 0x80 = weight×0.5.
NML value = prop1F / 255.
"""

from __future__ import annotations

from ...property_specs import (
    PropertyContext,
    PropertyResult,
    PropertySpec,
    SpecialConfig,
)


def _format_train_tractive_effort_coefficient(value: object) -> tuple[str | None, str | None]:
    if isinstance(value, bool) or not isinstance(value, int):
        return None, f"// TODO: Cannot decode tractive_effort_coefficient: {value!r}"
    if not 0 <= value <= 0xFF:
        return None, f"// TODO: tractive_effort_coefficient out of range: {value!r}"
    coeff = value / 255
    return f"{coeff:.4f}".rstrip("0").rstrip("."), None


def _adapt_train_tractive_effort_coefficient(
    value: object, spec: PropertySpec, context: PropertyContext
) -> PropertyResult:
    formatted, todo = _format_train_tractive_effort_coefficient(value)
    return PropertyResult(value=formatted, todo=todo)


TRACTIVE_EFFORT_COEFFICIENT_SPEC = PropertySpec(
    "tractive_effort_coefficient",
    "tractive_effort_coefficient",
    "special",
    SpecialConfig(formatter=_adapt_train_tractive_effort_coefficient),
)
