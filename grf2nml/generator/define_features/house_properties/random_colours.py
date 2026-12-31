"""HOUSE random_colours property: formatter, adapter and registration."""

from __future__ import annotations

from ...expressions import global_constant_name
from ...property_specs import (
  PropertyContext,
  PropertyResult,
  PropertySpec,
  SpecialConfig,
)


def _format_house_random_colours(value: object) -> tuple[str | None, str | None]:
  if isinstance(value, int) and not isinstance(value, bool):
    colours = [(value >> (8 * index)) & 0xFF for index in range(4)]
  elif isinstance(value, bytes) and len(value) == 4:
    colours = list(value)
  elif (
    isinstance(value, (list, tuple))
    and len(value) == 4
    and all(isinstance(colour, int) and not isinstance(colour, bool) for colour in value)
  ):
    colours = list(value)
  else:
    return None, f"// TODO: Cannot decode random_colours: {value!r}"
  if any(colour > 0xFF for colour in colours):
    return None, "// TODO: random_colours bytes out of range"
  formatted = []
  for colour in colours:
    name = global_constant_name(colour, "colour")
    formatted.append(name if name is not None else str(colour))
  return "[" + ", ".join(formatted) + "]", None


def adapt_house_random_colours(value: object, spec: PropertySpec, context: PropertyContext) -> PropertyResult:
  formatted, todo = _format_house_random_colours(value)
  return PropertyResult(value=formatted, todo=todo)


RANDOM_COLOURS_SPEC = PropertySpec(
  "random_colours",
  "random_colours",
  "special",
  SpecialConfig(formatter=adapt_house_random_colours),
)
