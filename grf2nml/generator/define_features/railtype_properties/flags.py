"""RAILTYPE flags and curve properties: formatter, adapter and registration."""

from __future__ import annotations

from ...bitmask import _format_bitmask
from ...property_specs import (
  EnumConfig,
  PropertyContext,
  PropertyResult,
  PropertySpec,
  SpecialConfig,
)

RAILTYPE_FLAGS = (
  (0x01, "RAILTYPE_FLAG_CATENARY"),
  (0x02, "RAILTYPE_FLAG_NO_LEVEL_CROSSING"),
  (0x04, "RAILTYPE_FLAG_HIDDEN"),
  (0x08, "RAILTYPE_FLAG_PRECOMBINED"),
  (0x10, "RAILTYPE_FLAG_ALLOW_90DEG"),
  (0x20, "RAILTYPE_FLAG_DISALLOW_90DEG"),
)


def _format_railtype_curve_speed_multiplier(value: object) -> tuple[str | None, str | None]:
  if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= 0xFF:
    return None, f"// TODO: Cannot decode curve_speed_multiplier: {value!r}"
  return str(value), None


def _adapt_railtype_curve_speed_multiplier(
  value: object,
  spec: PropertySpec,
  context: PropertyContext,
) -> PropertyResult:
  formatted, todo = _format_railtype_curve_speed_multiplier(value)
  return PropertyResult(value=formatted, todo=todo)


def _format_railtype_flags(value: object) -> tuple[str | None, str | None]:
  if isinstance(value, bool) or not isinstance(value, int) or value < 0:
    return None, f"// TODO: Cannot decode railtype_flags: {value!r}"
  if value == 0:
    return "0", None
  return _format_bitmask(value, RAILTYPE_FLAGS, "railtype_flags", nml_bitmask=True)


def _adapt_railtype_flags(
  value: object,
  spec: PropertySpec,
  context: PropertyContext,
) -> PropertyResult:
  formatted, todo = _format_railtype_flags(value)
  return PropertyResult(value=formatted, todo=todo)


RAILTYPE_FLAGS_SPEC = PropertySpec(
  "railtype_flags",
  "railtype_flags",
  "special",
  SpecialConfig(formatter=_adapt_railtype_flags),
)

CURVE_SPEED_MULTIPLIER_SPEC = PropertySpec(
  "curve_speed_multiplier",
  "curve_speed_multiplier",
  "special",
  SpecialConfig(formatter=_adapt_railtype_curve_speed_multiplier),
)

STATION_GRAPHICS_SPEC = PropertySpec(
  "station_graphics",
  "station_graphics",
  "enum",
  EnumConfig(
    mapping={
      0: "RAILTYPE_STATION_NORMAL",
      1: "RAILTYPE_STATION_MONORAIL",
      2: "RAILTYPE_STATION_MAGLEV",
    }
  ),
)

__all__ = [
  "CURVE_SPEED_MULTIPLIER_SPEC",
  "RAILTYPE_FLAGS_SPEC",
  "STATION_GRAPHICS_SPEC",
]
