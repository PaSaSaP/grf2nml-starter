"""TRAIN visual_effect_and_powered property: formatter, adapter and registration.

Complex bitmask. 0x00–0x0F=default+reposition, 0x10–0x1F=steam,
0x20–0x2F=diesel, 0x30–0x3F=electric, 0x40=disable, 0x41–0x7F=advanced
spawn model, 0x80+nn=same as nn but disable wagon power.
"""

from __future__ import annotations

from ...property_specs import (
    PropertyContext,
    PropertyResult,
    PropertySpec,
    SpecialConfig,
)


def _format_train_visual_effect_and_powered(value: object) -> tuple[str | None, str | None]:
    if isinstance(value, bool) or not isinstance(value, int):
        return None, f"// TODO: Cannot decode visual_effect_and_powered: {value!r}"
    if not 0 <= value <= 0xFF:
        return None, f"// TODO: visual_effect_and_powered out of range: {value!r}"
    disable_wagon_power = bool(value & 0x80)
    effect_code = value & 0x7F
    if effect_code == 0x40:
        return "visual_effect_and_powered(VISUAL_EFFECT_NONE, 0, DISABLE_WAGON_POWER)" if disable_wagon_power else "visual_effect_and_powered(VISUAL_EFFECT_NONE, 0, ENABLE_WAGON_POWER)", None
    return None, f"// TODO: visual_effect_and_powered 0x{value:02X} requires create_effect callback"


def _adapt_train_visual_effect_and_powered(
    value: object, spec: PropertySpec, context: PropertyContext
) -> PropertyResult:
    formatted, todo = _format_train_visual_effect_and_powered(value)
    return PropertyResult(value=formatted, todo=todo)


VISUAL_EFFECT_AND_POWERED_SPEC = PropertySpec(
    "visual_effect_and_powered",
    "visual_effect_and_powered",
    "special",
    SpecialConfig(formatter=_adapt_train_visual_effect_and_powered),
)
