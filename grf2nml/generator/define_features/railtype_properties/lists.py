"""RAILTYPE railtype list properties: formatter, adapter and registration."""

from __future__ import annotations

from ...define_utils import format_entry_string
from ...property_specs import (
  PropertyContext,
  PropertyResult,
  PropertySpec,
  SpecialConfig,
)


def _normalise_railtype_entries(value: object) -> list[str | bytes] | None:
  if isinstance(value, str):
    if len(value) != 4:
      return None
    return [value]
  if isinstance(value, bytes):
    if len(value) == 4:
      return [value]
    if len(value) % 4 == 0:
      return [value[index : index + 4] for index in range(0, len(value), 4)]
    if len(value) >= 5 and (len(value) - 1) % 4 == 0:
      count = value[0]
      if count == (len(value) - 1) // 4:
        return [value[1 + 4 * index : 1 + 4 * index + 4] for index in range(count)]
    return None
  if isinstance(value, (list, tuple)):
    return list(value)
  return None


def _format_railtype_list(value: object, property_name: str) -> tuple[str | None, str | None]:
  entries = _normalise_railtype_entries(value)
  if entries is None:
    return None, f"// TODO: {property_name} must be a list of 4-byte railtype labels: {value!r}"
  labels: list[str] = []
  for entry in entries:
    if isinstance(entry, (str, bytes)):
      if len(entry) != 4:
        return None, f"// TODO: {property_name} contains a non-4-byte label: {entry!r}"
      labels.append(format_entry_string(entry))
    else:
      return None, f"// TODO: {property_name} contains an invalid label: {entry!r}"
  return f"[{', '.join(labels)}]", None


def _adapt_railtype_list(
  value: object,
  spec: PropertySpec,
  context: PropertyContext,
) -> PropertyResult:
  formatted, todo = _format_railtype_list(value, spec.grf_name)
  return PropertyResult(value=formatted, todo=todo)


COMPATIBLE_RAILTYPE_LIST_SPEC = PropertySpec(
  "compatible_railtype_list",
  "compatible_railtype_list",
  "special",
  SpecialConfig(formatter=_adapt_railtype_list),
)

POWERED_RAILTYPE_LIST_SPEC = PropertySpec(
  "powered_railtype_list",
  "powered_railtype_list",
  "special",
  SpecialConfig(formatter=_adapt_railtype_list),
)

REQUIRES_RAILTYPE_LIST_SPEC = PropertySpec(
  "requires_railtype_list",
  "requires_railtype_list",
  "special",
  SpecialConfig(formatter=_adapt_railtype_list),
)

INTRODUCES_RAILTYPE_LIST_SPEC = PropertySpec(
  "introduces_railtype_list",
  "introduces_railtype_list",
  "special",
  SpecialConfig(formatter=_adapt_railtype_list),
)

ALTERNATIVE_RAILTYPE_LIST_SPEC = PropertySpec(
  "alternative_railtype_list",
  "alternative_railtype_list",
  "special",
  SpecialConfig(formatter=_adapt_railtype_list),
)

__all__ = [
  "ALTERNATIVE_RAILTYPE_LIST_SPEC",
  "COMPATIBLE_RAILTYPE_LIST_SPEC",
  "INTRODUCES_RAILTYPE_LIST_SPEC",
  "POWERED_RAILTYPE_LIST_SPEC",
  "REQUIRES_RAILTYPE_LIST_SPEC",
]
