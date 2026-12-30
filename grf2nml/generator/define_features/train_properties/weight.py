"""TRAIN weight property: formatter, adapter and registration.

Combines property 0x16 (weight low byte) and 0x24 (weight high byte):
weight = weight_high × 256 + weight_low. Float, mass units (tons, 0–1279).
"""

from __future__ import annotations

from ...property_specs import (
    PropertyContext,
    PropertyResult,
    PropertySpec,
    SpecialConfig,
)


def _format_train_weight(
    weight_low: object, weight_high: object
) -> tuple[str | None, str | None]:
    if (
        weight_low is not None
        and (not isinstance(weight_low, int) or isinstance(weight_low, bool))
    ) or (
        weight_high is not None
        and (not isinstance(weight_high, int) or isinstance(weight_high, bool))
    ):
        return None, "// TODO: Cannot decode weight"
    low = weight_low if isinstance(weight_low, int) and not isinstance(weight_low, bool) else 0
    high = (
        weight_high if isinstance(weight_high, int) and not isinstance(weight_high, bool) else 0
    )
    weight = high * 256 + low
    if not 0 <= weight <= 1279:
        return None, f"// TODO: Weight out of range: {weight}"
    return str(weight), None


def _adapt_train_weight(
    value: object, spec: PropertySpec, context: PropertyContext
) -> PropertyResult:
    weight_low = context.values.get("weight_low")
    weight_high = context.values.get("weight_high")
    formatted, todo = _format_train_weight(weight_low, weight_high)
    return PropertyResult(value=formatted, todo=todo)


WEIGHT_SPEC = PropertySpec(
    "weight_low",
    "weight",
    "special",
    SpecialConfig(formatter=_adapt_train_weight),
)
