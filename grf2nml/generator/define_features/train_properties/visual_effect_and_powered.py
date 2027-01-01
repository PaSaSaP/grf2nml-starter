"""TRAIN visual_effect_and_powered property: formatter, adapter and registration.

Complex bitmask. 0x00–0x0F=default+reposition, 0x10–0x1F=steam,
0x20–0x2F=diesel, 0x30–0x3F=electric, 0x40=disable, 0x41–0x7F=advanced
spawn model, 0x80+nn=same as nn but disable wagon power.

The NML property name is selected by the caller: train_define emits
``effect_spawn_model_and_powered`` when the item has the create_effect
callback (0x160), otherwise ``visual_effect_and_powered``.  Values
0x41-0x7F are historically formatted as a disabled visual effect with
the low nibble used as the positional offset.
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

_SPAWN_MODEL_NAMES = {
  0x40: "EFFECT_SPAWN_MODEL_NONE",
  0x41: "EFFECT_SPAWN_MODEL_STEAM",
  0x42: "EFFECT_SPAWN_MODEL_DIESEL",
  0x43: "EFFECT_SPAWN_MODEL_ELECTRIC",
}


def _decode_visual_effect_value(value: object) -> tuple[int | None, str | None]:
  if isinstance(value, bool) or not isinstance(value, int):
    return None, f"// TODO: Cannot decode visual_effect_and_powered: {value!r}"
  if not 0 <= value <= 0xFF:
    return None, f"// TODO: visual_effect_and_powered out of range: {value!r}"
  return value, None


def _format_visual_effect_value(value: int) -> tuple[str | None, str | None]:
  powered = "DISABLE_WAGON_POWER" if (value & 0x80) else "ENABLE_WAGON_POWER"
  base = value & 0x7F
  if base == 0x40:
    return f"visual_effect_and_powered(VISUAL_EFFECT_DISABLE, 0, {powered})", None
  effect_name = None
  for low, high, name in _VISUAL_EFFECT_RANGES:
    if low <= base <= high:
      effect_name = name
      break
  if effect_name is not None:
    offset = (value & 0x0F) - 8
    return f"visual_effect_and_powered({effect_name}, {offset}, {powered})", None
  # Keep spawn-model/reserved values visible through the disabled visual
  # effect, preserving the original GRF value and positional offset.
  offset = (value & 0x0F) - 8
  return f"visual_effect_and_powered(VISUAL_EFFECT_DISABLE, {offset}, {powered})", None


def _format_effect_spawn_model_value(value: int) -> tuple[str | None, str | None]:
  model = _SPAWN_MODEL_NAMES.get(value & 0x7F)
  if model is None:
    return None, f"// TODO: effect_spawn_model_and_powered 0x{value:02X} is not a documented spawn model"
  powered = "" if (value & 0x80) else " | ENABLE_WAGON_POWER"
  return f"{model}{powered}", None


def _adapt_train_visual_effect_and_powered(
  value: object,
  spec: PropertySpec,
  context: PropertyContext,
) -> PropertyResult:
  decoded, todo = _decode_visual_effect_value(value)
  if decoded is None:
    return PropertyResult(todo=todo)
  formatted, todo = _format_visual_effect_value(decoded)
  return PropertyResult(value=formatted, todo=todo)


def _adapt_train_effect_spawn_model_and_powered(
  value: object,
  spec: PropertySpec,
  context: PropertyContext,
) -> PropertyResult:
  decoded, todo = _decode_visual_effect_value(value)
  if decoded is None:
    return PropertyResult(todo=todo)
  formatted, todo = _format_effect_spawn_model_value(decoded)
  return PropertyResult(value=formatted, todo=todo)


VISUAL_EFFECT_AND_POWERED_SPEC = PropertySpec(
  "visual_effect_and_powered",
  "visual_effect_and_powered",
  "special",
  SpecialConfig(formatter=_adapt_train_visual_effect_and_powered),
)

EFFECT_SPAWN_MODEL_AND_POWERED_SPEC = PropertySpec(
  "effect_spawn_model_and_powered",
  "effect_spawn_model_and_powered",
  "special",
  SpecialConfig(formatter=_adapt_train_effect_spawn_model_and_powered),
)
