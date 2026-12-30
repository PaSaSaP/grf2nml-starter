"""HOUSE probability property: formatter, adapter and registration."""

from __future__ import annotations

from ...property_specs import (
    PropertyContext,
    PropertyResult,
    PropertySpec,
    SpecialConfig,
)


def _format_house_probability(value: object) -> tuple[str | None, str | None]:
    if (
        not isinstance(value, int)
        or isinstance(value, bool)
        or not 0 <= value <= 0xFF
    ):
        return None, f"// TODO: Cannot decode probability: {value!r}"
    nml = value / 16.0
    return str(nml), None


def _adapt_house_probability(
    value: object, spec: PropertySpec, context: PropertyContext
) -> PropertyResult:
    formatted, todo = _format_house_probability(value)
    return PropertyResult(value=formatted, todo=todo)


PROBABILITY_SPEC = PropertySpec(
    "probability",
    "probability",
    "special",
    SpecialConfig(formatter=_adapt_house_probability),
)
