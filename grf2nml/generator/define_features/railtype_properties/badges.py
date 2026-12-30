"""RAILTYPE badges property: formatter, adapter and registration."""

from __future__ import annotations

from ...define_utils import format_entry_string
from ...property_specs import (
  PropertyContext,
  PropertyResult,
  PropertySpec,
  SpecialConfig,
)


def _format_railtype_badges(value: object) -> tuple[str | None, str | None]:
  if isinstance(value, (str, bytes)):
    value = [value]
  if not isinstance(value, (list, tuple)):
    return None, f"// TODO: badges must be a list: {value!r}"
  labels: list[str] = []
  for entry in value:
    if isinstance(entry, (str, bytes)):
      labels.append(format_entry_string(entry))
    else:
      return None, f"// TODO: Invalid badge entry: {entry!r}"
  return f"[{', '.join(labels)}]", None


def _adapt_railtype_badges(
  value: object,
  spec: PropertySpec,
  context: PropertyContext,
) -> PropertyResult:
  formatted, todo = _format_railtype_badges(value)
  return PropertyResult(value=formatted, todo=todo)


BADGES_SPEC = PropertySpec(
  "badges",
  "badges",
  "special",
  SpecialConfig(formatter=_adapt_railtype_badges),
)

__all__ = ["BADGES_SPEC"]
