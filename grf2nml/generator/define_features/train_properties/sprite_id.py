"""TRAIN sprite_id property: formatter, adapter and registration."""

from __future__ import annotations

from ...property_specs import (
    PropertyContext,
    PropertyResult,
    PropertySpec,
    SpecialConfig,
)


def _format_train_sprite_id(value: object) -> tuple[str | None, str | None]:
    if isinstance(value, bool) or not isinstance(value, int):
        return None, f"// TODO: Cannot decode sprite_id: {value!r}"
    if value == 0xFD:
        return "SPRITE_ID_NEW_TRAIN", None
    return str(value), None


def _adapt_train_sprite_id(
    value: object, spec: PropertySpec, context: PropertyContext
) -> PropertyResult:
    formatted, todo = _format_train_sprite_id(value)
    return PropertyResult(value=formatted, todo=todo)


SPRITE_ID_SPEC = PropertySpec(
    "sprite_id",
    "sprite_id",
    "special",
    SpecialConfig(formatter=_adapt_train_sprite_id),
)
