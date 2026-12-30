"""TRAIN model_life property: formatter, adapter and registration."""

from __future__ import annotations

from ...property_specs import (
    PropertyContext,
    PropertyResult,
    PropertySpec,
    SpecialConfig,
)


def _format_train_model_life(value: object) -> tuple[str | None, str | None]:
    if isinstance(value, bool) or not isinstance(value, int):
        return None, f"// TODO: Cannot decode model_life: {value!r}"
    if value == 0xFF:
        return "VEHICLE_NEVER_EXPIRES", None
    if not 0 <= value <= 254:
        return None, f"// TODO: model_life out of range: {value!r}"
    return str(value), None


def _adapt_train_model_life(
    value: object, spec: PropertySpec, context: PropertyContext
) -> PropertyResult:
    formatted, todo = _format_train_model_life(value)
    return PropertyResult(value=formatted, todo=todo)


MODEL_LIFE_SPEC = PropertySpec(
    "model_life",
    "model_life",
    "special",
    SpecialConfig(formatter=_adapt_train_model_life),
)
