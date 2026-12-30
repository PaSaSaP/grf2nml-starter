"""TRAIN ai_special_flag property: formatter, adapter and registration."""

from __future__ import annotations

from ...property_specs import (
    PropertyContext,
    PropertyResult,
    PropertySpec,
    SpecialConfig,
)


def _format_train_ai_special_flag(value: object) -> tuple[str | None, str | None]:
    if isinstance(value, bool) or not isinstance(value, int):
        return None, f"// TODO: Cannot decode ai_special_flag: {value!r}"
    if value == 1:
        return "AI_FLAG_PASSENGER", None
    return "AI_FLAG_CARGO", None


def _adapt_train_ai_special_flag(
    value: object, spec: PropertySpec, context: PropertyContext
) -> PropertyResult:
    formatted, todo = _format_train_ai_special_flag(value)
    return PropertyResult(value=formatted, todo=todo)


AI_SPECIAL_FLAG_SPEC = PropertySpec(
    "ai_special_flag",
    "ai_special_flag",
    "special",
    SpecialConfig(formatter=_adapt_train_ai_special_flag),
)
