"""TRAIN length property: formatter, adapter and registration.

Inverse mapping: GRF prop 0x21 = amount to shorten (0=full, 7=1/8).
NML length = 8 − prop21. Range 1–8.
"""

from __future__ import annotations

from ...property_specs import (
    PropertyContext,
    PropertyResult,
    PropertySpec,
    SpecialConfig,
)


def _format_train_length(value: object) -> tuple[str | None, str | None]:
    if isinstance(value, bool) or not isinstance(value, int):
        return None, f"// TODO: Cannot decode length: {value!r}"
    if not 0 <= value <= 7:
        return None, f"// TODO: length out of range: {value!r}"
    return str(8 - value), None


def _adapt_train_length(
    value: object, spec: PropertySpec, context: PropertyContext
) -> PropertyResult:
    formatted, todo = _format_train_length(value)
    return PropertyResult(value=formatted, todo=todo)


LENGTH_SPEC = PropertySpec(
    "length",
    "length",
    "special",
    SpecialConfig(formatter=_adapt_train_length),
)
