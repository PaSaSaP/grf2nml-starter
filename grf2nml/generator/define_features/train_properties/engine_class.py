"""TRAIN engine_class property: formatter, adapter and registration."""

from __future__ import annotations

from ...property_specs import (
    PropertyContext,
    PropertyResult,
    PropertySpec,
    SpecialConfig,
)


def _format_train_engine_class(value: object) -> tuple[str | None, str | None]:
    if isinstance(value, bool) or not isinstance(value, int):
        return None, f"// TODO: Cannot decode engine_class: {value!r}"
    if 0x00 <= value <= 0x07:
        return "ENGINE_CLASS_STEAM", None
    if 0x08 <= value <= 0x27:
        return "ENGINE_CLASS_DIESEL", None
    if 0x28 <= value <= 0x31:
        return "ENGINE_CLASS_ELECTRIC", None
    if 0x32 <= value <= 0x37:
        return "ENGINE_CLASS_MONORAIL", None
    if 0x38 <= value <= 0x41:
        return "ENGINE_CLASS_MAGLEV", None
    return None, f"// TODO: Unknown engine_class value: {value!r}"


def _adapt_train_engine_class(
    value: object, spec: PropertySpec, context: PropertyContext
) -> PropertyResult:
    formatted, todo = _format_train_engine_class(value)
    return PropertyResult(value=formatted, todo=todo)


ENGINE_CLASS_SPEC = PropertySpec(
    "engine_class",
    "engine_class",
    "special",
    SpecialConfig(formatter=_adapt_train_engine_class),
)
