"""TRAIN air_drag_coefficient property: formatter, adapter and registration.

Float 0–1. 0 = default (speed-dependent), 0x01 = no drag, 0xFF = max drag.
"""

from __future__ import annotations

from ...property_specs import (
  PropertyContext,
  PropertyResult,
  PropertySpec,
  SpecialConfig,
)
from .normalized_coefficient import format_normalized_byte


def _format_train_air_drag_coefficient(value: object) -> tuple[str | None, str | None]:
  return format_normalized_byte(value, "air_drag_coefficient")


def _adapt_train_air_drag_coefficient(value: object, spec: PropertySpec, context: PropertyContext) -> PropertyResult:
  formatted, todo = _format_train_air_drag_coefficient(value)
  return PropertyResult(value=formatted, todo=todo)


AIR_DRAG_COEFFICIENT_SPEC = PropertySpec(
  "air_drag_coefficient",
  "air_drag_coefficient",
  "special",
  SpecialConfig(formatter=_adapt_train_air_drag_coefficient),
)
