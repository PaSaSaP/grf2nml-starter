"""TRAIN power property: formatter, adapter and registration.

Float, power units (hp). 0 = wagon, >0 = engine.
"""

from __future__ import annotations

from ...property_specs import (
    PropertyContext,
    PropertyResult,
    PropertySpec,
    SpecialConfig,
)


def _format_train_power(value: object) -> tuple[str | None, str | None]:
    if isinstance(value, bool) or not isinstance(value, int):
        return None, f"// TODO: Cannot decode power: {value!r}"
    return str(value), None


def _adapt_train_power(
    value: object, spec: PropertySpec, context: PropertyContext
) -> PropertyResult:
    formatted, todo = _format_train_power(value)
    return PropertyResult(value=formatted, todo=todo)


POWER_SPEC = PropertySpec(
    "power",
    "power",
    "special",
    SpecialConfig(formatter=_adapt_train_power),
)
