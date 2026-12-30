"""RAILTYPE define generation."""

from __future__ import annotations

from collections.abc import Mapping

from ...cargotable import CargoTable, _coerce_cargo_table
from ..property_handlers import get_handler
from ..property_specs import PropertyContext
from .railtype_registry import RAILTYPE_REGISTRY


def _build_railtype_header(
  item_id: object,
  declared_items: set[tuple[str, str]] | None = None,
) -> str:
  header = f"item(FEAT_RAILTYPES, railtype_{item_id}, {item_id}) {{"
  if declared_items is not None:
    declared_items.add(("FEAT_RAILTYPES", str(item_id)))
  return header


def _emit_standard_railtype_property(
  lines: list[str],
  source_name: str,
  value: object,
  property_context: PropertyContext,
) -> None:
  try:
    spec = RAILTYPE_REGISTRY.get_property(source_name)
  except KeyError:
    lines.append(f"        // TODO: Unsupported railtype property {source_name!r}: {value!r}")
    return
  res = get_handler(spec.handler).format(value, spec, property_context)
  if res.value is not None:
    lines.append(f"        {source_name}: {res.value};")
  elif res.todo is not None:
    lines.append(f"        {res.todo}")
  else:
    lines.append(f"        // TODO: Cannot decode {source_name}: {value!r}")


def _generate_railtype_define(
  item_id: object,
  props: list[tuple[str, object]],
  declared_items: set[tuple[str, str]] | None = None,
  cargo_labels: CargoTable | Mapping[int, str] | None = None,
) -> str:
  prop_values = dict(props)
  table = _coerce_cargo_table(cargo_labels)
  missing: list[int] = []
  property_context = PropertyContext(values=prop_values, cargo_table=table, missing=missing)

  lines = [_build_railtype_header(item_id, declared_items), "    property {"]
  for source_name, value in prop_values.items():
    _emit_standard_railtype_property(lines, source_name, value, property_context)
  lines.extend(["    }", "}"])
  return "\n".join(lines)
