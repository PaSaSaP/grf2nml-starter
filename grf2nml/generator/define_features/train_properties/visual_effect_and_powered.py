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


_VISUAL_EFFECT_RANGES = (
  (0x00, 0x0F, "VISUAL_EFFECT_DEFAULT"),
  (0x10, 0x1F, "VISUAL_EFFECT_STEAM"),
  (0x20, 0x2F, "VISUAL_EFFECT_DIESEL"),
  (0x30, 0x3F, "VISUAL_EFFECT_ELECTRIC"),
)


def _format_train_visual_effect_and_powered(value: object) -> tuple[str | None, str | None]:
  if isinstance(value, bool) or not isinstance(value, int):
    return None, f"// TODO: Cannot decode visual_effect_and_powered: {value!r}"
  if not 0 <= value <= 0xFF:
    return None, f"// TODO: visual_effect_and_powered out of range: {value!r}"
  powered = "DISABLE_WAGON_POWER" if (value & 0x80) else "ENABLE_WAGON_POWER"
  base = value & 0x7F
  if base == 0x40:
    return f"visual_effect_and_powered(VISUAL_EFFECT_DISABLE, 0, {powered})", None
  effect_name = None
  for low, high, name in _VISUAL_EFFECT_RANGES:
    if low <= base <= high:
      effect_name = name
      break
  if effect_name is None:
    return None, (
      f"// TODO: effect_spawn_model_and_powered 0x{value:02X} requires create_effect callback"
    )
  offset = (value & 0x0F) - 8
  return f"visual_effect_and_powered({effect_name}, {offset}, {powered})", None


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
