"""RAILTYPE basic label and string-ID properties."""

from __future__ import annotations

import re

from ...define_utils import _format_text_id_placeholder, format_entry_string
from ...property_specs import (
  PropertyContext,
  PropertyResult,
  PropertySpec,
  SpecialConfig,
)

_STRING_ID_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


def _format_railtype_label(value: object) -> tuple[str | None, str | None]:
  if isinstance(value, bytes):
    if len(value) != 4:
      return None, f"// TODO: railtype label must be exactly 4 bytes: {value!r}"
    return format_entry_string(value), None
  if isinstance(value, str):
    if len(value) != 4:
      return None, f"// TODO: railtype label must be exactly 4 characters: {value!r}"
    return format_entry_string(value), None
  return None, f"// TODO: Cannot decode railtype label: {value!r}"


def _format_railtype_string_id(value: object, property_name: str) -> tuple[str | None, str | None]:
  if isinstance(value, int) and not isinstance(value, bool):
    if not 0 <= value <= 0xFFFE:
      return None, f"// TODO: {property_name} string ID out of range: {value!r}"
    formatted = _format_text_id_placeholder("RAILTYPE", value)
    if formatted is None:
      return None, f"// TODO: Cannot decode {property_name} string ID: {value!r}"
    return formatted, None
  if isinstance(value, str) and _STRING_ID_RE.fullmatch(value):
    return f"string({value})", None
  return None, f"// TODO: Cannot decode {property_name} as a string ID: {value!r}"


def _adapt_railtype_label(
  value: object,
  spec: PropertySpec,
  context: PropertyContext,
) -> PropertyResult:
  formatted, todo = _format_railtype_label(value)
  return PropertyResult(value=formatted, todo=todo)


def _adapt_railtype_string_id(
  value: object,
  spec: PropertySpec,
  context: PropertyContext,
) -> PropertyResult:
  formatted, todo = _format_railtype_string_id(value, spec.grf_name)
  return PropertyResult(value=formatted, todo=todo)


LABEL_SPEC = PropertySpec(
  "label",
  "label",
  "special",
  SpecialConfig(formatter=_adapt_railtype_label),
)

TOOLBAR_CAPTION_SPEC = PropertySpec(
  "toolbar_caption",
  "toolbar_caption",
  "special",
  SpecialConfig(formatter=_adapt_railtype_string_id),
)

MENU_TEXT_SPEC = PropertySpec(
  "menu_text",
  "menu_text",
  "special",
  SpecialConfig(formatter=_adapt_railtype_string_id),
)

BUILD_WINDOW_CAPTION_SPEC = PropertySpec(
  "build_window_caption",
  "build_window_caption",
  "special",
  SpecialConfig(formatter=_adapt_railtype_string_id),
)

AUTOREPLACE_TEXT_SPEC = PropertySpec(
  "autoreplace_text",
  "autoreplace_text",
  "special",
  SpecialConfig(formatter=_adapt_railtype_string_id),
)

NEW_ENGINE_TEXT_SPEC = PropertySpec(
  "new_engine_text",
  "new_engine_text",
  "special",
  SpecialConfig(formatter=_adapt_railtype_string_id),
)

NAME_SPEC = PropertySpec(
  "name",
  "name",
  "special",
  SpecialConfig(formatter=_adapt_railtype_string_id),
)

__all__ = [
  "AUTOREPLACE_TEXT_SPEC",
  "BUILD_WINDOW_CAPTION_SPEC",
  "LABEL_SPEC",
  "MENU_TEXT_SPEC",
  "NAME_SPEC",
  "NEW_ENGINE_TEXT_SPEC",
  "TOOLBAR_CAPTION_SPEC",
]
