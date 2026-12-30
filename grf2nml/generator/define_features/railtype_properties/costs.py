"""RAILTYPE cost properties: formatter, adapter and registration."""

from __future__ import annotations

from ...property_specs import (
  PropertyContext,
  PropertyResult,
  PropertySpec,
  SpecialConfig,
)


def _format_railtype_construction_cost(value: object) -> tuple[str | None, str | None]:
  if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= 0xFFFE:
    return None, f"// TODO: Cannot decode construction_cost: {value!r}"
  return str(value), None


def _format_railtype_maintenance_cost(value: object) -> tuple[str | None, str | None]:
  if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= 0xFF:
    return None, f"// TODO: Cannot decode maintenance_cost: {value!r}"
  return str(value), None


def _adapt_railtype_construction_cost(
  value: object,
  spec: PropertySpec,
  context: PropertyContext,
) -> PropertyResult:
  formatted, todo = _format_railtype_construction_cost(value)
  return PropertyResult(value=formatted, todo=todo)


def _adapt_railtype_maintenance_cost(
  value: object,
  spec: PropertySpec,
  context: PropertyContext,
) -> PropertyResult:
  formatted, todo = _format_railtype_maintenance_cost(value)
  return PropertyResult(value=formatted, todo=todo)


CONSTRUCTION_COST_SPEC = PropertySpec(
  "construction_cost",
  "construction_cost",
  "special",
  SpecialConfig(formatter=_adapt_railtype_construction_cost),
)

MAINTENANCE_COST_SPEC = PropertySpec(
  "maintenance_cost",
  "maintenance_cost",
  "special",
  SpecialConfig(formatter=_adapt_railtype_maintenance_cost),
)

__all__ = [
  "CONSTRUCTION_COST_SPEC",
  "MAINTENANCE_COST_SPEC",
]
