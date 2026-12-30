"""Formatowanie basecost: mapowanie indeksu globalnej zmiennej na identyfikator base costu.

Źródło mapowania: ``external_doc/GRFSpecs/NML_Base cost table.txt`` (kolumna
``Number`` -> ``Identifier``). Wartość jest bezpośrednio offsetem mnożnika
basecost NML (0 = bez zmian, 1 = podwójnie, -4 = 1/16), zgodnie z
``NML_Setting base costs.txt``.
"""

from __future__ import annotations

from collections.abc import Sequence

# Base byte offset of the basecost table in the GRF parameter (property 0x08)
# and the size of one entry in bytes.  The shared ModifySprites mapping uses
# these values alongside the railtype table (4 bytes per entry).
BASECOST_BASE_OFFSET = 8
BASECOST_ENTRY_SIZE = 1

# Number -> identifier. Źródło: NML base cost table (0-70).
BASECOST_IDENTIFIERS: dict[int, str] = {
  0: "PR_STATION_VALUE",
  1: "PR_BUILD_RAIL",
  2: "PR_BUILD_ROAD",
  3: "PR_BUILD_SIGNALS",
  4: "PR_BUILD_BRIDGE",
  5: "PR_BUILD_DEPOT_TRAIN",
  6: "PR_BUILD_DEPOT_ROAD",
  7: "PR_BUILD_DEPOT_SHIP",
  8: "PR_BUILD_TUNNEL",
  9: "PR_BUILD_STATION_RAIL",
  10: "PR_BUILD_STATION_RAIL_LENGTH",
  11: "PR_BUILD_STATION_AIRPORT",
  12: "PR_BUILD_STATION_BUS",
  13: "PR_BUILD_STATION_TRUCK",
  14: "PR_BUILD_STATION_DOCK",
  15: "PR_BUILD_VEHICLE_TRAIN",
  16: "PR_BUILD_VEHICLE_WAGON",
  17: "PR_BUILD_VEHICLE_AIRCRAFT",
  18: "PR_BUILD_VEHICLE_ROAD",
  19: "PR_BUILD_VEHICLE_SHIP",
  20: "PR_BUILD_TREES",
  21: "PR_TERRAFORM",
  22: "PR_CLEAR_GRASS",
  23: "PR_CLEAR_ROUGH",
  24: "PR_CLEAR_ROCKS",
  25: "PR_CLEAR_FIELDS",
  26: "PR_CLEAR_TREES",
  27: "PR_CLEAR_RAIL",
  28: "PR_CLEAR_SIGNALS",
  29: "PR_CLEAR_BRIDGE",
  30: "PR_CLEAR_DEPOT_TRAIN",
  31: "PR_CLEAR_DEPOT_ROAD",
  32: "PR_CLEAR_DEPOT_SHIP",
  33: "PR_CLEAR_TUNNEL",
  34: "PR_CLEAR_WATER",
  35: "PR_CLEAR_STATION_RAIL",
  36: "PR_CLEAR_STATION_AIRPORT",
  37: "PR_CLEAR_STATION_BUS",
  38: "PR_CLEAR_STATION_TRUCK",
  39: "PR_CLEAR_STATION_DOCK",
  40: "PR_CLEAR_HOUSE",
  41: "PR_CLEAR_ROAD",
  42: "PR_RUNNING_TRAIN_STEAM",
  43: "PR_RUNNING_TRAIN_DIESEL",
  44: "PR_RUNNING_TRAIN_ELECTRIC",
  45: "PR_RUNNING_AIRCRAFT",
  46: "PR_RUNNING_ROADVEH",
  47: "PR_RUNNING_SHIP",
  48: "PR_BUILD_INDUSTRY",
  49: "PR_CLEAR_INDUSTRY",
  50: "PR_BUILD_UNMOVABLE",
  51: "PR_CLEAR_UNMOVABLE",
  52: "PR_BUILD_WAYPOINT_RAIL",
  53: "PR_CLEAR_WAYPOINT_RAIL",
  54: "PR_BUILD_WAYPOINT_BUOY",
  55: "PR_CLEAR_WAYPOINT_BUOY",
  56: "PR_TOWN_ACTION",
  57: "PR_BUILD_FOUNDATION",
  58: "PR_BUILD_INDUSTRY_RAW",
  59: "PR_BUILD_TOWN",
  60: "PR_BUILD_CANAL",
  61: "PR_CLEAR_CANAL",
  62: "PR_BUILD_AQUEDUCT",
  63: "PR_CLEAR_AQUEDUCT",
  64: "PR_BUILD_LOCK",
  65: "PR_CLEAR_LOCK",
  66: "PR_MAINTENANCE_RAIL",
  67: "PR_MAINTENANCE_ROAD",
  68: "PR_MAINTENANCE_CANAL",
  69: "PR_MAINTENANCE_STATION",
  70: "PR_MAINTENANCE_AIRPORT",
}


def format_basecost_entry(index: int, value: int | str) -> str | None:
  """Zwraca jeden wpis NML ``IDENTIFIER: value;`` lub None, gdy nieobsługiwany.

  Wartość może być liczbą całkowitą lub wyrażeniem NML (np. ``param[0x7D]``)
  dostarczonym przez modyfikację ModifySprites.
  """
  if not isinstance(index, int) or isinstance(index, bool):
    return None
  if not isinstance(value, (int, str)) or isinstance(value, bool):
    return None
  identifier = BASECOST_IDENTIFIERS.get(index)
  if identifier is None:
    return None
  return f"{identifier}: {value};"


def format_basecost_block(entries: Sequence[tuple[int, int | str]]) -> str:
  """Generuje jeden blok ``basecost { ... }`` dla wszystkich wpisów.

  Nieobsługiwane wpisy (indeks poza 0-70 lub wartość niebędąca int) są
  jawnie oznaczane komentarzem TODO w środku bloku. Gdy żaden wpis nie jest
  obsługiwany, zwraca pojedynczą linijkę TODO zamiast pustego bloku.
  """
  lines = ["basecost {"]
  supported = False
  for index, value in entries:
    formatted = format_basecost_entry(index, value)
    if formatted is None:
      lines.append(f"    // TODO: Unsupported basecost index {index} or value {value}")
    else:
      lines.append(f"    {formatted}")
      supported = True
  if not supported:
    reasons = "; ".join(f"index {index}/value {value}" for index, value in entries)
    return f"// TODO: basecost has no supported entries ({reasons})"
  lines.append("}")
  return "\n".join(lines)
