"""TRAIN tractive_effort_coefficient property: formatter, adapter and registration.

Float 0–1. GRF raw: 0xFF = weight×1, 0x80 = weight×0.5.
NML value = prop1F / 255.
"""

from __future__ import annotations

from ...property_specs import (
  PropertyContext,
  PropertyResult,
  PropertySpec,
  SpecialConfig,
)
from .normalized_coefficient import format_normalized_byte


def _format_train_tractive_effort_coefficient(value: object) -> tuple[str | None, str | None]:
  return format_normalized_byte(value, "tractive_effort_coefficient")


def _adapt_train_tractive_effort_coefficient(
  value: object, spec: PropertySpec, context: PropertyContext
) -> PropertyResult:
  formatted, todo = _format_train_tractive_effort_coefficient(value)
  return PropertyResult(value=formatted, todo=todo)


TRACTIVE_EFFORT_COEFFICIENT_SPEC = PropertySpec(
  "tractive_effort_coefficient",
  "tractive_effort_coefficient",
  "special",
  SpecialConfig(formatter=_adapt_train_tractive_effort_coefficient),
)
