"""RAILTYPE performance, date and sort properties: formatter, adapter and registration."""

from __future__ import annotations

import calendar
import re
from datetime import date as date_type, timedelta

from ...property_specs import (
  EnumConfig,
  PropertyContext,
  PropertyResult,
  PropertySpec,
  SpecialConfig,
)

_DATE_CALL_RE = re.compile(r"^date\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*\)$")
_DATE_ISO_RE = re.compile(r"^(\d{4})-(\d{2})-(\d{2})$")
_DAYS_YEAR0_TO_YEAR1 = 366
_YEAR0_MONTH_DAYS = (31, 29, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31)


def _days_since_year0_to_ymd(days: int) -> tuple[int, int, int] | None:
  if days < 0:
    return None
  if days < _DAYS_YEAR0_TO_YEAR1:
    remaining = days
    for month, length in enumerate(_YEAR0_MONTH_DAYS, start=1):
      if remaining < length:
        return (0, month, remaining + 1)
      remaining -= length
    return None
  result = date_type(1, 1, 1) + timedelta(days=days - _DAYS_YEAR0_TO_YEAR1)
  return (result.year, result.month, result.day)


def _format_date_parts(year: int, month: int, day: int) -> str | None:
  if not 0 <= year <= 5_000_000 or not 1 <= month <= 12 or not 1 <= day <= 31:
    return None
  if year == 0:
    if _YEAR0_MONTH_DAYS[month - 1] < day:
      return None
  elif not calendar.monthrange(year, month)[1] >= day:
    return None
  return f"date({year},{month},{day})"


def _parse_date_string(value: str) -> tuple[int, int, int] | None:
  match = _DATE_CALL_RE.fullmatch(value)
  if match is not None:
    return (int(match.group(1)), int(match.group(2)), int(match.group(3)))
  match = _DATE_ISO_RE.fullmatch(value)
  if match is not None:
    return (int(match.group(1)), int(match.group(2)), int(match.group(3)))
  return None


def _format_railtype_introduction_date(value: object) -> tuple[str | None, str | None]:
  if isinstance(value, bool):
    return None, f"// TODO: Cannot decode introduction_date: {value!r}"
  if isinstance(value, int):
    parts = _days_since_year0_to_ymd(value)
    if parts is None:
      return None, f"// TODO: Cannot decode introduction_date: {value!r}"
    formatted = _format_date_parts(*parts)
    if formatted is None:
      return None, f"// TODO: introduction_date out of range: {value!r}"
    return formatted, None
  if isinstance(value, (tuple, list)) and len(value) == 3:
    if not all(isinstance(part, int) and not isinstance(part, bool) for part in value):
      return None, f"// TODO: Cannot decode introduction_date: {value!r}"
    formatted = _format_date_parts(*value)
    if formatted is None:
      return None, f"// TODO: introduction_date out of range: {value!r}"
    return formatted, None
  if isinstance(value, str):
    parts = _parse_date_string(value)
    if parts is None:
      return None, f"// TODO: Cannot decode introduction_date: {value!r}"
    formatted = _format_date_parts(*parts)
    if formatted is None:
      return None, f"// TODO: introduction_date out of range: {value!r}"
    return formatted, None
  if isinstance(value, date_type):
    formatted = _format_date_parts(value.year, value.month, value.day)
    if formatted is None:
      return None, f"// TODO: introduction_date out of range: {value!r}"
    return formatted, None
  return None, f"// TODO: Cannot decode introduction_date: {value!r}"


def _adapt_railtype_introduction_date(
  value: object,
  spec: PropertySpec,
  context: PropertyContext,
) -> PropertyResult:
  formatted, todo = _format_railtype_introduction_date(value)
  return PropertyResult(value=formatted, todo=todo)


def _format_railtype_speed_limit(value: object) -> tuple[str | None, str | None]:
  if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= 0xFFFE:
    return None, f"// TODO: Cannot decode speed_limit: {value!r}"
  return str(value), None


def _adapt_railtype_speed_limit(
  value: object,
  spec: PropertySpec,
  context: PropertyContext,
) -> PropertyResult:
  formatted, todo = _format_railtype_speed_limit(value)
  return PropertyResult(value=formatted, todo=todo)


def _format_railtype_map_colour(value: object) -> tuple[str | None, str | None]:
  if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= 0xFF:
    return None, f"// TODO: Cannot decode map_colour: {value!r}"
  return str(value), None


def _adapt_railtype_map_colour(
  value: object,
  spec: PropertySpec,
  context: PropertyContext,
) -> PropertyResult:
  formatted, todo = _format_railtype_map_colour(value)
  return PropertyResult(value=formatted, todo=todo)


def _format_railtype_sort_order(value: object) -> tuple[str | None, str | None]:
  if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= 0xFF:
    return None, f"// TODO: Cannot decode sort_order: {value!r}"
  return str(value), None


def _adapt_railtype_sort_order(
  value: object,
  spec: PropertySpec,
  context: PropertyContext,
) -> PropertyResult:
  formatted, todo = _format_railtype_sort_order(value)
  return PropertyResult(value=formatted, todo=todo)


INTRODUCTION_DATE_SPEC = PropertySpec(
  "introduction_date",
  "introduction_date",
  "special",
  SpecialConfig(formatter=_adapt_railtype_introduction_date),
)

SPEED_LIMIT_SPEC = PropertySpec(
  "speed_limit",
  "speed_limit",
  "special",
  SpecialConfig(formatter=_adapt_railtype_speed_limit),
)

MAP_COLOUR_SPEC = PropertySpec(
  "map_colour",
  "map_colour",
  "special",
  SpecialConfig(formatter=_adapt_railtype_map_colour),
)

SORT_ORDER_SPEC = PropertySpec(
  "sort_order",
  "sort_order",
  "special",
  SpecialConfig(formatter=_adapt_railtype_sort_order),
)

ACCELERATION_MODEL_SPEC = PropertySpec(
  "acceleration_model",
  "acceleration_model",
  "enum",
  EnumConfig(
    mapping={
      0: "ACC_MODEL_RAIL",
      1: "ACC_MODEL_MONORAIL",
      2: "ACC_MODEL_MAGLEV",
    }
  ),
)

__all__ = [
  "ACCELERATION_MODEL_SPEC",
  "INTRODUCTION_DATE_SPEC",
  "MAP_COLOUR_SPEC",
  "SORT_ORDER_SPEC",
  "SPEED_LIMIT_SPEC",
]
