"""TRAIN extra_weight_per_wagon property: formatter, adapter and registration.

Float, mass units (tons, 0–255). Added weight for powered wagons.
"""

from __future__ import annotations

from ...property_specs import (
    PropertyContext,
    PropertyResult,
    PropertySpec,
    SpecialConfig,
)


def _format_train_extra_weight_per_wagon(value: object) -> tuple[str | None, str | None]:
    if isinstance(value, bool) or not isinstance(value, int):
        return None, f"// TODO: Cannot decode extra_weight_per_wagon: {value!r}"
    if not 0 <= value <= 255:
        return None, f"// TODO: extra_weight_per_wagon out of range: {value!r}"
    return str(value), None


def _adapt_train_extra_weight_per_wagon(
    value: object, spec: PropertySpec, context: PropertyContext
) -> PropertyResult:
    formatted, todo = _format_train_extra_weight_per_wagon(value)
    return PropertyResult(value=formatted, todo=todo)


EXTRA_WEIGHT_PER_WAGON_SPEC = PropertySpec(
    "extra_weight_per_wagon",
    "extra_weight_per_wagon",
    "special",
    SpecialConfig(formatter=_adapt_train_extra_weight_per_wagon),
)
