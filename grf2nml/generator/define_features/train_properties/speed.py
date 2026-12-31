"""TRAIN speed property: formatter, adapter and registration.

GRF raw unit is mph×1.6 ≈ km/h. NML speed accepts km/h as a float;
direct assignment works (values are approximately the same).
"""

from __future__ import annotations

from ...property_specs import (
  PropertyContext,
  PropertyResult,
  PropertySpec,
  SpecialConfig,
)


def _format_train_speed(value: object) -> tuple[str | None, str | None]:
  if isinstance(value, bool) or not isinstance(value, int):
    return None, f"// TODO: Cannot decode speed: {value!r}"
  if not 0 <= value <= 0xFFFF:
    return None, f"// TODO: speed out of range: {value!r}"
  return f"{value} km/h", None


def _adapt_train_speed(value: object, spec: PropertySpec, context: PropertyContext) -> PropertyResult:
  formatted, todo = _format_train_speed(value)
  return PropertyResult(value=formatted, todo=todo)


SPEED_SPEC = PropertySpec(
  "max_speed",
  "speed",
  "special",
  SpecialConfig(formatter=_adapt_train_speed),
)
