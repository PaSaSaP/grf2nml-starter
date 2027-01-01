"""TRAIN track_type property: formatter, adapter and registration.

Railtype label (RAIL, MONO, MGLV by default) or array in OpenTTD 15+.
Property 0x34 (track_type_list) overrides property 0x05 when present.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from ...property_specs import (
  PropertyContext,
  PropertyResult,
  PropertySpec,
  SpecialConfig,
)

if TYPE_CHECKING:
  from ....label_tables import RailtypeTable

_TRACK_TYPE_MAP = {
  0: "RAIL",
  1: "MONO",
  2: "MGLV",
}


def format_train_track_type(
  value: object,
  is_list: bool = False,
  railtyable_table: RailtypeTable | None = None,
) -> tuple[str | None, str | None]:
  if is_list:
    if not isinstance(value, (list, tuple)):
      return None, f"// TODO: track_type_list must be a list: {value!r}"
    labels = []
    for entry in value:
      if isinstance(entry, int) and not isinstance(entry, bool):
        if railtyable_table is not None:
          label, _ = railtyable_table.format(entry, quoted=False, fallback=str(entry))
        else:
          label = _TRACK_TYPE_MAP.get(entry, str(entry))
        labels.append(label)
      elif isinstance(entry, str):
        labels.append(entry)
      else:
        return None, f"// TODO: Invalid track_type_list entry: {entry!r}"
    return f"[{', '.join(labels)}]", None
  if isinstance(value, bool) or not isinstance(value, int):
    return None, f"// TODO: Cannot decode track_type: {value!r}"
  if railtyable_table is not None:
    label, _ = railtyable_table.format(value, quoted=False, fallback=str(value))
    return label, None
  if value in _TRACK_TYPE_MAP:
    return _TRACK_TYPE_MAP[value], None
  return str(value), None


def _adapt_train_track_type(value: object, spec: PropertySpec, context: PropertyContext) -> PropertyResult:
  is_list = spec.grf_name == "track_type_list"
  formatted, todo = format_train_track_type(value, is_list=is_list, railtyable_table=context.railtyable_table)
  return PropertyResult(value=formatted, todo=todo)


TRACK_TYPE_SPEC = PropertySpec(
  "track_type",
  "track_type",
  "special",
  SpecialConfig(formatter=_adapt_train_track_type),
)

TRACK_TYPE_LIST_SPEC = PropertySpec(
  "track_type_list",
  "track_type",
  "special",
  SpecialConfig(formatter=_adapt_train_track_type),
)