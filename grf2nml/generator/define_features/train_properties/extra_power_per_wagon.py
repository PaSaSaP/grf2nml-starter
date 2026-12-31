"""TRAIN extra_power_per_wagon property: formatter, adapter and registration.

Power added by each wagon connected to the engine, in horsepower (0..65000).
"""

from __future__ import annotations

from ...property_specs import (
  PropertyContext,
  PropertyResult,
  PropertySpec,
  SpecialConfig,
)


def _format_train_extra_power_per_wagon(value: object) -> tuple[str | None, str | None]:
  if isinstance(value, bool) or not isinstance(value, int):
    return None, f"// TODO: Cannot decode extra_power_per_wagon: {value!r}"
  if not 0 <= value <= 65000:
    return None, f"// TODO: extra_power_per_wagon out of range: {value!r}"
  return str(value), None


def _adapt_train_extra_power_per_wagon(value: object, spec: PropertySpec, context: PropertyContext) -> PropertyResult:
  formatted, todo = _format_train_extra_power_per_wagon(value)
  return PropertyResult(value=formatted, todo=todo)


EXTRA_POWER_PER_WAGON_SPEC = PropertySpec(
  "extra_power_per_wagon",
  "extra_power_per_wagon",
  "special",
  SpecialConfig(formatter=_adapt_train_extra_power_per_wagon),
)
