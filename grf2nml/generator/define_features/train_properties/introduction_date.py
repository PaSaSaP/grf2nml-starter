"""TRAIN introduction_date property: formatter, adapter and registration.

Handles both property 0x00 (days since 1920) and 0x2A (days since year 0,
long form). Property 0x2A overrides 0x00 when present.
"""

from __future__ import annotations

import re
from datetime import date, timedelta

_DATETIME_DATE_RE = re.compile(r"^(?:datetime\.)?date\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*\)$")

from ...property_specs import (
  PropertyContext,
  PropertyResult,
  PropertySpec,
  SpecialConfig,
)

_EPOCH_1920 = date(1920, 1, 1)
# 1920-01-01 equals 701265 days since year 0 per GRF spec.
_DAYS_1920_FROM_YEAR0 = 701265


def _days_to_nml_date(offset_from_1920: int) -> str | None:
  try:
    d = _EPOCH_1920 + timedelta(days=offset_from_1920)
  except OverflowError:
    return None
  return f"date({d.year},{d.month},{d.day})"


def format_train_introduction_date(value: object, is_long: bool = False) -> tuple[str | None, str | None]:
  if isinstance(value, date):
    return f"date({value.year}, {value.month}, {value.day})", None
  if isinstance(value, str):
    match = _DATETIME_DATE_RE.fullmatch(value.strip())
    if match is not None:
      year, month, day = (int(match.group(i)) for i in (1, 2, 3))
      return f"date({year}, {month}, {day})", None
  if isinstance(value, bool) or not isinstance(value, int):
    return None, f"// TODO: Cannot decode introduction_date: {value!r}"
  offset = value - _DAYS_1920_FROM_YEAR0 if is_long else value
  formatted = _days_to_nml_date(offset)
  if formatted is None:
    return None, f"// TODO: introduction_date out of range: {value!r}"
  return formatted, None


def _adapt_train_introduction_date(value: object, spec: PropertySpec, context: PropertyContext) -> PropertyResult:
  formatted, todo = format_train_introduction_date(value)
  return PropertyResult(value=formatted, todo=todo)


INTRODUCTION_DATE_SPEC = PropertySpec(
  "introduction_date",
  "introduction_date",
  "special",
  SpecialConfig(formatter=_adapt_train_introduction_date),
)
