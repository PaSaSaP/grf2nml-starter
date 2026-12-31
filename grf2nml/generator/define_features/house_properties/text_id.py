"""HOUSE name property: formatter, adapter and registration."""

from __future__ import annotations

from ...property_specs import (
  PropertyContext,
  PropertyResult,
  PropertySpec,
  SpecialConfig,
)


def _format_house_text_id(value: object) -> str | None:
  from ...define_utils import format_text_id_placeholder

  return format_text_id_placeholder("HOUSE", value)


def adapt_house_text_id(value: object, spec: PropertySpec, context: PropertyContext) -> PropertyResult:
  if value is None:
    return PropertyResult(value=None, todo=None)
  formatted = _format_house_text_id(value)
  if formatted is None:
    return PropertyResult(value=None, todo="// TODO: Cannot decode house name")
  return PropertyResult(value=formatted, todo=None)


TEXT_ID_SPEC = PropertySpec(
  "name",
  "name",
  "special",
  SpecialConfig(formatter=adapt_house_text_id),
)
