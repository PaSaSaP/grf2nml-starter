"""train_define — extracted from defines.py.

Generowanie bloków item/property dla konstrukcji Define (NML) dla feature TRAIN.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from typing import Any

from ..action3_analysis import action3_has_callback_for_item
from ..property_specs import PropertyContext
from ..references import build_reference_maps

from ...cargotable import CargoTable, coerce_cargo_table
from .train_registry import TRAIN_REGISTRY
from ...project_logging import get_logger
from ...parser import Node, NodeArguments
from ..node_args import DefineMultipleArgs
from ..train_sort_purchase_list import (
  register_sort_purchase_list_operation,
  register_train_id,
)
from .train_helpers import (
  get_format_property,
  get_property_lines,
)


logger = get_logger("defines")


def _build_train_header(
  item_id: object,
  declared_items: set[tuple[str, str]] | None = None,
) -> str:
  """Przygotowuje nagłówek definicji pociągu."""
  header = f"item(FEAT_TRAINS, train_{item_id}, {item_id}) {{"

  declared_key = ("FEAT_TRAINS", str(item_id))
  if declared_items is not None:
    declared_items.add(declared_key)

  return header


def _emit_standard_train_property(
  lines: list[str],
  source_name: str,
  value: object,
  property_context: PropertyContext,
) -> None:
  """Emits a single-source TRAIN property via the registry handler."""
  from ..property_handlers import get_handler

  if source_name == _EFFECT_SPAWN_MODEL_WITHOUT_CALLBACK:
    lines.append(
      "        // TODO: effect_spawn_model_and_powered requires create_effect callback 0x160 for this vehicle item"
    )
    return
  target_name = source_name
  try:
    spec = TRAIN_REGISTRY.get_property(target_name)
  except KeyError:
    lines.append(f"        // TODO: Unsupported train property {source_name!r}: {value!r}")
    return
  res = get_handler(spec.handler).format(value, spec, property_context)
  target_name = spec.nml_name
  if res.lines:
    lines.extend(list(res.lines))
  elif res.value is not None:
    lines.append(f"        {target_name}: {res.value};")
  elif spec.nml_name == "refittable_cargo_types":
    return
  elif res.todo is not None:
    lines.append(f"        {res.todo}")
  else:
    lines.append(f"        // TODO: Cannot decode {source_name}: {value!r}")


def _emit_introduction_date(
  lines: list[str],
  prop_values: dict[str, object],
) -> None:
  """Emit introduction_date from date_of_introduction (0x00) or long_introduction_date (0x2A)."""
  long_value = prop_values.get("long_introduction_date")
  short_value = prop_values.get("date_of_introduction")
  value = long_value if long_value is not None else short_value
  is_long = long_value is not None
  if value is None:
    return
  from ..property_handlers import get_handler
  from ..property_specs import PropertyContext

  spec = TRAIN_REGISTRY.get_property("introduction_date")
  get_handler(spec.handler).format(value, spec, PropertyContext(values=prop_values))
  # The introduction_date formatter needs the is_long flag; use the
  # module-level formatter directly for correct date conversion.
  from .train_properties.introduction_date import format_train_introduction_date

  formatted, todo = format_train_introduction_date(value, is_long=is_long)
  if formatted is not None:
    lines.append(f"        introduction_date: {formatted};")
  elif todo is not None:
    lines.append(f"        {todo}")
  else:
    lines.append(f"        // TODO: Cannot decode introduction_date: {value!r}")


def _emit_weight(
  lines: list[str],
  prop_values: dict[str, object],
) -> None:
  """Emit weight combining weight_low (0x16) and weight_high (0x24)."""
  weight_low = prop_values.get("weight_low")
  weight_high = prop_values.get("weight_high")
  if weight_low is None and weight_high is None:
    return
  from .train_properties.weight import format_train_weight

  formatted, todo = format_train_weight(weight_low, weight_high)
  if formatted is not None:
    lines.append(f"        weight: {formatted};")
  elif todo is not None:
    lines.append(f"        {todo}")
  else:
    lines.append(f"        // TODO: Cannot decode weight: low={weight_low!r}, high={weight_high!r}")


def _emit_callback_flags(
  lines: list[str],
  prop_values: dict[str, object],
) -> None:
  """Emit callback_flags as a deprecation NOTICE, not an NML property."""
  flags_low = prop_values.get("callback_flags", prop_values.get("cb_flags"))
  flags_high = prop_values.get("callback_flags_high")
  from .train_properties.callback_flags import format_train_callback_flags

  formatted, todo = format_train_callback_flags(flags_low, flags_high)
  if formatted is not None:
    lines.append(f"        // NOTICE: callback_flags is deprecated (original value: {formatted})")
  elif todo is not None:
    lines.append(f"        {todo}")


def _emit_track_type(
  lines: list[str],
  prop_values: dict[str, object],
  conversion_tables: Any = None,
) -> None:
  """Emit track_type from track_type (0x05) or track_type_list (0x34)."""
  list_value = prop_values.get("track_type_list")
  single_value = prop_values.get("track_type")
  value = list_value if list_value is not None else single_value
  is_list = list_value is not None
  if value is None:
    return
  from .train_properties.track_type import format_train_track_type

  railtyable_table = None
  if conversion_tables is not None:
    railtyable_table = getattr(conversion_tables, "effective_railtyable_table", None)
  formatted, todo = format_train_track_type(value, is_list=is_list, railtyable_table=railtyable_table)
  if formatted is not None:
    lines.append(f"        track_type: {formatted};")
  elif todo is not None:
    lines.append(f"        {todo}")
  else:
    lines.append(f"        // TODO: Cannot decode track_type: {value!r}")


def _emit_train_properties(
  lines: list[str],
  prop_values: dict[str, object],
  group_lines: Mapping[str, list[str]],
  source_to_groups: Mapping[str, tuple[str, ...]],
  suppressed_sources: frozenset[str],
  property_context: PropertyContext,
) -> None:
  """Emit TRAIN properties in source order, grouping multi-source properties."""
  emitted: set[str] = set()
  for source_name, value in prop_values.items():
    groups = source_to_groups.get(source_name)
    if groups is not None:
      for group_key in groups:
        if group_key in emitted:
          continue
        lines.extend(group_lines.get(group_key, ()))
        emitted.add(group_key)
      continue
    if source_name in suppressed_sources:
      continue
    _emit_standard_train_property(lines, source_name, value, property_context)


_EFFECT_SPAWN_MODEL_WITHOUT_CALLBACK = "__TODO_effect_spawn_model_without_create_effect"


def _resolve_effect_spawn_model(
  props: list[tuple[str, object]],
  all_nodes: list[Node] | None,
  item_id: object,
  nodes_by_name: dict[str, Node] | None = None,
) -> dict[str, object]:
  """Choose visual or spawn property per item using Action3 callback 0x160."""
  if all_nodes is not None and nodes_by_name is None:
    nodes_by_name, _ = build_reference_maps(all_nodes)
  has_create_effect = all_nodes is not None and action3_has_callback_for_item(
    all_nodes, "FEAT_TRAINS", item_id, 0x160, nodes_by_name
  )
  effective: dict[str, object] = {}
  for source_name, value in props:
    if source_name == "visual_effect_and_powered":
      if has_create_effect:
        effective["effect_spawn_model_and_powered"] = value
      else:
        effective["visual_effect_and_powered"] = value
    elif source_name == "effect_spawn_model_and_powered":
      if has_create_effect:
        effective["effect_spawn_model_and_powered"] = value
      else:
        effective[_EFFECT_SPAWN_MODEL_WITHOUT_CALLBACK] = value
    else:
      effective[source_name] = value
  return effective


def generate_train_define(
  item_id: object,
  props: list[tuple[str, object]],
  declared_items: set[tuple[str, str]] | None = None,
  cargo_labels: CargoTable | Mapping[int, str] | None = None,
  all_nodes: list[Node] | None = None,
  action2_nodes_by_name: dict[str, Node] | None = None,
  conversion_tables: Any = None,
) -> str:
  if conversion_tables is not None and cargo_labels is None:
    cargo_labels = conversion_tables.cargotable if hasattr(conversion_tables, "cargotable") else None
  prop_values = _resolve_effect_spawn_model(props, all_nodes, item_id, action2_nodes_by_name)
  register_train_id(item_id)
  if "sort_purchase_list" in prop_values:
    register_sort_purchase_list_operation(item_id, prop_values.get("sort_purchase_list"))
  table = coerce_cargo_table(cargo_labels)
  missing: list[int] = []
  property_context = PropertyContext(
    values=prop_values,
    cargo_table=table,
    missing=missing,
    conversion_tables=conversion_tables,
  )

  format_property = get_format_property(property_context)
  get_property_lines(format_property)

  def build_introduction_date() -> list[str]:
    out: list[str] = []
    _emit_introduction_date(out, prop_values)
    return out

  def build_weight() -> list[str]:
    out: list[str] = []
    _emit_weight(out, prop_values)
    return out

  def build_callback_flags() -> list[str]:
    out: list[str] = []
    _emit_callback_flags(out, prop_values)
    return out

  def build_track_type() -> list[str]:
    out: list[str] = []
    _emit_track_type(out, prop_values, conversion_tables=conversion_tables)
    return out

  group_specs: list[tuple[str, tuple[str, ...], Callable[[], list[str]]]] = [
    ("introduction_date", ("date_of_introduction", "long_introduction_date"), build_introduction_date),
    ("weight", ("weight_low", "weight_high"), build_weight),
    ("callback_flags", ("callback_flags", "cb_flags", "callback_flags_high"), build_callback_flags),
    ("track_type", ("track_type", "track_type_list"), build_track_type),
  ]

  source_to_groups: dict[str, list[str]] = {}
  group_lines: dict[str, list[str]] = {}
  for group_key, sources, builder in group_specs:
    if any(source in prop_values for source in sources):
      group_lines[group_key] = builder()
    for source in sources:
      source_to_groups.setdefault(source, []).append(group_key)

  source_to_groups = {source: tuple(groups) for source, groups in source_to_groups.items()}
  suppressed_sources = frozenset(
    {
      "weight_high",
      "callback_flags_high",
      "long_introduction_date",
      "track_type_list",
      "sort_purchase_list",
    }
  )

  header = _build_train_header(item_id, declared_items)

  lines = [header, "    property {"]
  _emit_train_properties(
    lines,
    prop_values,
    group_lines,
    source_to_groups,
    suppressed_sources,
    property_context,
  )
  lines.extend(["    }", "}"])
  return "\n".join(lines)
