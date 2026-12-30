"""define_core — extracted from defines.py."""

"""Generowanie bloków item/property dla konstrukcji Define (NML)."""

import ast
import json
import logging
from typing import Mapping

from ..cargotable import CargoTable, _coerce_cargo_table, resolve_cargo_label
from .ast_helpers import _integer_expression, _expression_value, _ast_integer, _format_register_address
from .bitmask import _format_bitmask, _decode_random_sounds
from .comments import _mark_generator_comments, _feature
from .constants import (
  BITMASK_PROPERTIES,
  CARGO_ACCEPTANCE_PROPERTIES,
  CARGO_CLASS_FLAGS,
  CARGO_PROPERTY_MAP,
  CARGO_TOWN_GROWTH_EFFECTS,
  CARGO_TOWN_PRODUCTION_EFFECTS,
  DEFINE_PROPERTY_MAP,
  HOUSE_CALLBACK_FLAGS,
  INDUSTRY_CALLBACK_FLAGS,
  INDUSTRY_CARGO_PROPERTIES,
  INDUSTRY_EXTRA_CALLBACK_FLAGS,
  INDUSTRY_PROPERTY_MAP,
  INDUSTRY_SPECIAL_FLAGS,
  INDUSTRY_TEXT_PROPERTIES,
  INDUSTRY_TILE_ANIMATION_TRIGGERS,
  INDUSTRY_TILE_CALLBACK_FLAGS,
  INDUSTRY_TILE_SPECIAL_FLAGS,
  LAND_SHAPE_FLAGS,
)
from .expressions import _format_contextual_constant, _global_constant_name
from .loader import GLOBAL_CONSTANT_NUMBERS, GLOBAL_CONSTANT_NUMERIC_NAMES
from ..project_logging import get_logger
from ..parser import Node, NodeArguments
from .node_args import DefineArgs, DefineMultipleArgs
from .basecost import format_basecost_block

from .defines_compute import (
  _COMPUTE_PARAMETER_OPERATIONS,
  _GRM_FEATURES,
  _GRM_OP_NAMES,
  _PATCH_VAR_NAMES,
  _PATCH_VAR_NML,
  _format_cp_source_nml,
  _format_cp_value_int,
  _format_grfid,
  _generate_cp_grm,
  _generate_cp_other_grf,
  _generate_cp_patch_var,
  _generate_cp_special_access,
  _get_cp_data_bytes,
  generate_compute_parameters,
)

logger = get_logger("defines")


def _define_properties(node: Node, fallback) -> list[tuple[str, object]] | None:
  from .industry_define import _parse_layouts

  props_node = NodeArguments(node).raw.get("props")
  if isinstance(props_node, ast.Dict):
    properties = []
    for key_node, value_node in zip(props_node.keys, props_node.values):
      if key_node is None:
        properties.append(("**" + ast.unparse(value_node), None))
        continue
      try:
        key = ast.literal_eval(key_node)
      except (ValueError, TypeError):
        key = ast.unparse(key_node)
      try:
        value = ast.literal_eval(value_node)
      except (ValueError, TypeError):
        if isinstance(value_node, ast.Attribute) and value_node.attr in GLOBAL_CONSTANT_NUMBERS:
          value = GLOBAL_CONSTANT_NUMBERS[value_node.attr]
        else:
          value = _integer_expression(value_node) if key in BITMASK_PROPERTIES else None
          if value is None:
            if key == "layouts":
              layouts = _parse_layouts(value_node)
              value = layouts if layouts is not None else ast.unparse(value_node)
            elif key in CARGO_ACCEPTANCE_PROPERTIES and isinstance(value_node, (ast.List, ast.Tuple)):
              value = tuple(_expression_value(element) for element in value_node.elts)
            else:
              value = ast.unparse(value_node)
      properties.append((str(key), value))
    return properties
  if isinstance(fallback, dict):
    return list(fallback.items())
  return None


def _format_text_id_placeholder(prefix: str, value: object) -> str | None:
  if not isinstance(value, int) or isinstance(value, bool):
    return None
  if not 0 <= value <= 0xFFFF or value == 0xFFFF:
    return None
  return f"string(STR_{prefix}_{value:04X})"


def _format_factor_256(value: int) -> str:
  if value % 256 == 0:
    return str(value // 256)
  return f"{value / 256:.4f}".rstrip("0").rstrip(".")


def _format_item_header(
  feature: str,
  item_name: str,
  item_id: object,
  declared_items: set[tuple[str, str]] | None = None,
) -> str:
  item_key = (feature, str(item_id))
  if declared_items is not None:
    if item_key in declared_items:
      return f"item({feature}, {item_name}) {{"
    declared_items.add(item_key)
  return f"item({feature}, {item_name}, {item_id}) {{"


def _prior_declared_items(
  node: Node,
  all_nodes: list[Node],
) -> set[tuple[str, str]]:
  declared: set[tuple[str, str]] = set()
  for candidate in all_nodes:
    if candidate is node:
      break
    if candidate.kind == "Define":
      args: DefineArgs = NodeArguments(candidate).normalized
      feature = _feature(args.get("feature", "UNKNOWN"))
      item_id = args.get("id")
      if item_id is not None:
        declared.add((feature, str(item_id)))
    elif candidate.kind == "Action3":
      args = NodeArguments(candidate).normalized
      feature = _feature(args.get("feature", "UNKNOWN"))
      ids = args.get("ids", [])
      if isinstance(ids, (list, tuple)):
        for item_id in ids:
          if isinstance(item_id, int) and not isinstance(item_id, bool):
            declared.add((feature, str(item_id)))
  return declared


def _prepare_define(
  node: Node,
  declared_items: set[tuple[str, str]] | None,
  cargo_labels: CargoTable | Mapping[int, str] | None,
) -> tuple[str, object, list[tuple[str, object]] | None, CargoTable | None]:
  """Przygotowuje wspólne dane potrzebne do generowania definicji."""
  args: DefineArgs = NodeArguments(node).normalized
  feature = _feature(args.get("feature", "UNKNOWN"))
  item_id = args.get("id", "UNKNOWN")
  props = _define_properties(node, args.get("props", {}))
  if cargo_labels is None and isinstance(declared_items, (CargoTable, Mapping)):
    cargo_labels = declared_items
    declared_items = None
  table = _coerce_cargo_table(cargo_labels)
  return feature, item_id, props, table


def _single_basecost_entry(item_id: object, props: list[tuple[str, object]]) -> tuple[int, int] | None:
  """Zwraca (indeks, wartość) dla pojedynczego GLOBAL_VAR z `basecost`, jeśli poprawne."""
  if not isinstance(item_id, int) or isinstance(item_id, bool):
    return None
  value: object = None
  found = False
  for name, candidate in props:
    if name == "basecost":
      value = candidate
      found = True
      break
  if not found:
    return None
  if isinstance(value, (list, tuple)):
    if len(value) != 1:
      return None
    value = value[0]
  if not isinstance(value, int) or isinstance(value, bool):
    return None
  return (item_id, value)


def _dispatch_define_feature(
  feature: str,
  item_id: object,
  props: list[tuple[str, object]],
  declared_items: set[tuple[str, str]] | None,
  table: CargoTable | None,
  all_nodes: list[Node] | None,
) -> str | None:
  """Wybiera generator właściwy dla danego feature.

  Zwraca sformatowany wynik lub None gdy feature nie ma dedykowanego
  generatora (obsługiwane jest potem przez ścieżkę ogólną).
  """
  from .cargo_define import _generate_cargo_define
  from .house_define import _generate_house_define
  from .industry_define import _generate_industry_define
  from .define_features.train_define import _generate_train_define

  if feature == "FEAT_INDUSTRIES":
    return _generate_industry_define(item_id, props, declared_items, table)
  if feature == "FEAT_HOUSES":
    return _generate_house_define(item_id, props, declared_items, table)
  if feature == "FEAT_TRAINS":
    return _generate_train_define(item_id, props, declared_items, table)
  if feature == "FEAT_CARGOS":
    return _generate_cargo_define(item_id, props, declared_items, table, all_nodes)
  if feature in {"GLOBAL_VAR", "FEAT_GLOBAL_VAR"}:
    for name, value in props:
      if name == "cargo_table" and isinstance(value, (list, tuple)):
        return _build_cargotable_block(list(value))
    if any(name == "basecost" for name, _ in props):
      entry = _single_basecost_entry(item_id, props)
      if entry is not None:
        return format_basecost_block([entry])
      return f"// TODO: GLOBAL_VAR basecost (id={item_id}) has unsupported value or index"
    return f"// TODO: GLOBAL_VAR definition (id={item_id}) is not supported"
  return None


def _format_tile_acceptance_entries(
  source_name: str,
  value: object,
  table: CargoTable | None,
  missing: list[int],
) -> tuple[list[str], bool]:
  """Formats tile_acceptance_list / accepted_cargos into NML entries."""
  from .cargo_define import _format_cargo_id

  entries: list[str] = []
  if isinstance(value, (tuple, list)):
    if source_name == "tile_acceptance_list":
      pairs = [(value[idx], value[idx + 1]) for idx in range(0, len(value) - 1, 2)]
    else:
      pairs = [pair for pair in value if isinstance(pair, (tuple, list)) and len(pair) == 2]
    for cargo_id, amount in pairs:
      if not isinstance(amount, int):
        continue
      if table is None:
        if source_name == "tile_acceptance_list":
          if not (isinstance(cargo_id, int) and not isinstance(cargo_id, bool)):
            continue
          cargo_label = f"CARGO_0x{cargo_id:02X}"
        else:
          if not isinstance(cargo_id, (int, str)):
            continue
          cargo_label = f"CARGO_0x{cargo_id:02X}" if isinstance(cargo_id, int) else cargo_id
      else:
        if not isinstance(cargo_id, (int, str)):
          continue
        fallback = f"CARGO_0x{cargo_id:02X}" if isinstance(cargo_id, int) else "CARGO_0x00"
        cargo_label = _format_cargo_id(
          cargo_id,
          table,
          quoted=False,
          fallback=fallback,
          missing=missing,
        )
      entries.append(f"[{cargo_label}, {amount}]")
  return entries, bool(entries)


def _format_cargo_acceptance_list_entries(
  cargo_acceptance: list[tuple[object, int]],
  table: CargoTable | None,
  missing: list[int],
) -> list[str]:
  """Formats pre-decoded cargo acceptance pairs into NML entries."""
  from .cargo_define import _format_cargo_id

  entries: list[str] = []
  for cargo_id, amount in cargo_acceptance:
    if isinstance(cargo_id, int) and not isinstance(cargo_id, bool):
      cargo_label = _format_cargo_id(
        cargo_id,
        table,
        quoted=False,
        fallback=str(cargo_id),
        missing=missing,
      )
    else:
      cargo_label = str(cargo_id)
    entries.append(f"[{cargo_label}, {amount}]")
  return entries


def generate_define(
  node: Node,
  declared_items: set[tuple[str, str]] | None = None,
  cargo_labels: CargoTable | Mapping[int, str] | None = None,
  all_nodes: list[Node] | None = None,
) -> str:
  from .industry_define import _decode_tile_acceptance
  from .industry_define import _format_animation_info
  from .cargo_define import _format_cargo_id

  # Etap 1: przygotowanie wejścia i wspólnych danych.
  feature, item_id, props, table = _prepare_define(node, declared_items, cargo_labels)

  logger.debug("Define %s (%s): %d properties", item_id, feature, len(props) if props else 0)

  if props is None:
    return _mark_generator_comments(
      f"// TODO: Cannot parse Define properties (line {node.line})\n// {node.source.replace(chr(10), chr(10) + '// ')}"
    )

  # Etap 2: rozpoznanie feature i przekazanie sterowania.
  dispatched = _dispatch_define_feature(feature, item_id, props, declared_items, table, all_nodes)
  if dispatched is not None:
    return _mark_generator_comments(dispatched)

  # Etap 3: ścieżka ogólna (FEAT_INDUSTRYTILES i pozostałe feature).
  if feature == "FEAT_INDUSTRYTILES":
    item_name = f"industry_tile_{item_id}"
  else:
    item_name = f"item_{str(item_id).replace('-', '_')}"

  lines = [
    _format_item_header(feature, item_name, item_id, declared_items),
    "    property {",
  ]

  if feature == "FEAT_INDUSTRYTILES":
    props = sorted(props, key=lambda prop: prop[0] != "substitute_type")

  cargo_acceptance: list[tuple[object, int]] = []
  cargo_errors: dict[int, str] = {}
  cargo_property_indices = [
    index for index, (source_name, _) in enumerate(props) if source_name in CARGO_ACCEPTANCE_PROPERTIES
  ]
  for index in cargo_property_indices:
    source_name, value = props[index]
    decoded = _decode_tile_acceptance(value)
    if decoded is None:
      cargo_errors[index] = f"// TODO: Cannot decode {source_name} as cargo acceptance"
    else:
      cargo_acceptance.extend(decoded)

  first_cargo_property = cargo_property_indices[0] if cargo_property_indices else None

  for index, (source_name, value) in enumerate(props):
    if feature == "FEAT_INDUSTRYTILES":
      if source_name == "override_type":
        lines.append(f"        override: {value};")
        continue

      if source_name in {
        "tile_acceptance_list",
        "accepted_cargos",
      }:
        missing: list[int] = []
        entries, _has_entries = _format_tile_acceptance_entries(source_name, value, table, missing)
        if entries:
          if table is None:
            lines.append(
              "        // TODO: Replace CARGO_0xXX placeholders with cargo labels from the cargo translation table."
            )
          elif missing:
            indices = ", ".join(f"0x{cargo_id:02X}" for cargo_id in missing)
            lines.append(
              f"        // WARNING: cargo index/indices {indices} "
              "not found in cargotable; kept CARGO_0xXX "
              "placeholder(s)."
            )
          lines.append(f"        accepted_cargos: [{', '.join(entries)}];")
        else:
          lines.append(f"        // TODO: Cannot decode {source_name}: {value!r}")
        continue
      if source_name == "badges":
        if isinstance(value, (tuple, list)):
          formatted_badges = ", ".join(repr(badge) if isinstance(badge, str) else str(badge) for badge in value)
          lines.append(f"        badges: [{formatted_badges}];")
        else:
          lines.append(f"        // TODO: Cannot decode badges: {value!r}")
        continue
      if source_name in CARGO_ACCEPTANCE_PROPERTIES:
        if index in cargo_errors:
          lines.append(f"        {cargo_errors[index]}")
        if index == first_cargo_property and cargo_acceptance:
          missing: list[int] = []
          if table is None:
            cargo_pairs = ", ".join(f"[{cargo_id}, {amount}]" for cargo_id, amount in cargo_acceptance)
          else:
            formatted_pairs = _format_cargo_acceptance_list_entries(cargo_acceptance, table, missing)
            cargo_pairs = ", ".join(formatted_pairs)
            if missing:
              indices = ", ".join(f"0x{cargo_id:02X}" for cargo_id in missing)
              lines.append(
                f"        // WARNING: cargo index/indices {indices} not found in cargotable; kept numeric value(s)."
              )
          lines.append(f"        accepted_cargos: [{cargo_pairs}];")
        continue
      if source_name == "cb_flags":
        formatted_value, todo = _format_bitmask(
          value,
          INDUSTRY_TILE_CALLBACK_FLAGS,
          source_name,
        )
        if todo is not None:
          lines.append(f"        {todo}")
        lines.append(
          f"        // Legacy callback flags are handled through the modern callbacks block: {formatted_value}"
        )
        continue
      if source_name == "anim_info":
        animation_info, todo = _format_animation_info(value)
        if todo is not None:
          lines.append(f"        {todo}")
        if animation_info is not None:
          lines.append(f"        animation_info: {animation_info};")
        continue

    target_name = DEFINE_PROPERTY_MAP.get(source_name)
    if target_name is None:
      lines.append(f"        // TODO: Unsupported property {source_name!r}: {value!r}")
      continue
    if feature == "FEAT_INDUSTRYTILES" and source_name in BITMASK_PROPERTIES:
      named_flags = ()
      if source_name == "land_shape_flags":
        named_flags = LAND_SHAPE_FLAGS
      elif source_name == "flags":
        named_flags = INDUSTRY_TILE_SPECIAL_FLAGS
      elif source_name == "cb25_triggers":
        named_flags = INDUSTRY_TILE_ANIMATION_TRIGGERS
      formatted_value, todo = _format_bitmask(
        value,
        named_flags,
        source_name,
        nml_bitmask=True,
      )
      if todo is not None:
        lines.append(f"        {todo}")
      value = formatted_value
    lines.append(f"        {target_name}: {value};")

  lines.extend(["    }", "}"])

  return _mark_generator_comments("\n".join(lines))


def _build_cargotable_block(entries: list[object]) -> str:
  """Builds an NML ``cargotable { ... }`` block from evaluated entries.

  Entries may be ``bytes`` (decoded latin-1), ``str`` or any other value
  stringified with ``str()``, matching the original cargo_table handling.
  """
  lines = ["cargotable {"]
  for entry in entries:
    if isinstance(entry, bytes):
      text = entry.decode("latin-1")
    elif isinstance(entry, str):
      text = entry
    else:
      text = str(entry)
    lines.append(f"    {_format_nml_text(text)},")
  if lines[-1].endswith(","):
    lines[-1] = lines[-1][:-1]
  lines.append("}")
  return "\n".join(lines) + "\n"


def generate_define_multiple(
  node: Node,
  declared_items: set[tuple[str, str]] | None = None,
  cargo_labels: CargoTable | Mapping[int, str] | None = None,
  all_nodes: list[Node] | None = None,
  modify_sprites: list[dict] | None = None,
) -> str:
  """Generate NML for DefineMultiple (Action 0 with multiple items).

  Non-global features are expanded into ordinary Define nodes and generated by
  generate_define, including HOUSE.  GLOBAL_VAR with a cargo_table generates a
  cargotable block; other GLOBAL_VAR combinations fall back to a TODO stub.
  """
  from .house_define import _OLD_HOUSE_ADDITIONAL_TILES

  args: DefineMultipleArgs = NodeArguments(node).normalized
  feature = _feature(args.get("feature", "UNKNOWN"))
  raw_feature = args.get("feature", "UNKNOWN")
  first_id = args.get("first_id")
  count = args.get("count")
  props_raw = args.get("props", {})

  # Expand DefineMultiple into ordinary Define objects for non-global features.
  if feature not in {"GLOBAL_VAR", "FEAT_GLOBAL_VAR"}:
    if not isinstance(first_id, int) or isinstance(first_id, bool):
      return _mark_generator_comments(
        f"// TODO: DefineMultiple has invalid first_id (line {node.line})\n"
        f"// {node.source.replace(chr(10), chr(10) + '// ')}"
      )
    if not isinstance(count, int) or isinstance(count, bool) or count < 0:
      return _mark_generator_comments(
        f"// TODO: DefineMultiple has invalid count (line {node.line})\n"
        f"// {node.source.replace(chr(10), chr(10) + '// ')}"
      )
  import ast as _ast

  props_node = NodeArguments(node).raw.get("props")
  if not isinstance(props_node, _ast.Dict):
    return _mark_generator_comments(
      f"// TODO: DefineMultiple has invalid props (line {node.line})\n"
      f"// {node.source.replace(chr(10), chr(10) + '// ')}"
    )
  # Validate that every property value is a list/tuple of the right length.
  for key_node, value_node in zip(props_node.keys, props_node.values):
    if not isinstance(value_node, (_ast.List, _ast.Tuple)):
      return _mark_generator_comments(
        f"// TODO: DefineMultiple property has invalid value "
        f"(line {node.line})\n"
        f"// {node.source.replace(chr(10), chr(10) + '// ')}"
      )
    key = _ast.unparse(key_node) if key_node is not None else "**"
    try:
      key_value = _ast.literal_eval(key_node) if key_node is not None else "**"
    except (ValueError, TypeError):
      key_value = key
    if feature in {"GLOBAL_VAR", "FEAT_GLOBAL_VAR"} and key_value == "cargo_table":
      # cargo_table is a single shared property, not a per-ID list: its
      # length is unrelated to `count`, so skip the per-ID length check.
      continue
    if len(value_node.elts) != count:
      return _mark_generator_comments(
        f"// TODO: DefineMultiple property {key} has invalid length "
        f"(line {node.line})\n"
        f"// {node.source.replace(chr(10), chr(10) + '// ')}"
      )

  # GLOBAL_VAR: cargo_table builds a single shared cargotable block.
  if feature in {"GLOBAL_VAR", "FEAT_GLOBAL_VAR"}:
    cargo_table_elts: list[_ast.expr] | None = None
    for key_node, value_node in zip(props_node.keys, props_node.values):
      if key_node is None:
        continue
      try:
        key = _ast.literal_eval(key_node)
      except (ValueError, TypeError):
        key = _ast.unparse(key_node)
      if key == "cargo_table":
        if isinstance(value_node, (_ast.List, _ast.Tuple)):
          cargo_table_elts = value_node.elts
        break
    if cargo_table_elts is not None:
      entries: list[object] = []
      for index, elt in enumerate(cargo_table_elts):
        try:
          entries.append(_ast.literal_eval(elt))
        except (ValueError, TypeError):
          return _mark_generator_comments(
            f"// TODO: DefineMultiple GLOBAL_VAR cargo_table (line {node.line}) has unsupported entry at index {index}"
          )
      return _build_cargotable_block(entries)

    # GLOBAL_VAR with basecost: emit a single shared block for all entries.
    basecost_elts: list[_ast.expr] | None = None
    for key_node, value_node in zip(props_node.keys, props_node.values):
      if key_node is None:
        continue
      try:
        key = _ast.literal_eval(key_node)
      except (ValueError, TypeError):
        key = _ast.unparse(key_node)
      if key == "basecost":
        basecost_elts = value_node.elts
        break
    if basecost_elts is not None:
      if not (isinstance(first_id, int) and not isinstance(first_id, bool)):
        return _mark_generator_comments(
          f"// TODO: DefineMultiple GLOBAL_VAR basecost (line {node.line}) has invalid first_id"
        )
      if not (isinstance(count, int) and not isinstance(count, bool)) or count <= 0:
        return _mark_generator_comments(
          f"// TODO: DefineMultiple GLOBAL_VAR basecost (line {node.line}) has invalid count"
        )
      if len(basecost_elts) != count:
        return _mark_generator_comments(
          f"// TODO: DefineMultiple GLOBAL_VAR basecost (line {node.line}) has invalid length"
        )

      # Build offset -> param reference mapping from ModifySprites.
      # offset 8 -> basecost[0], offset 9 -> basecost[1], itd. (index = offset - 8).
      offset_to_param: dict[int, str] = {}
      if modify_sprites:
        for mod in modify_sprites:
          if not isinstance(mod, dict):
            continue
          offset = mod.get("offset")
          num = mod.get("num")
          size = mod.get("size", 1)
          if not isinstance(offset, int) or isinstance(offset, bool):
            continue
          if not isinstance(num, int) or isinstance(num, bool):
            continue
          if not isinstance(size, int) or isinstance(size, bool) or size < 1:
            continue
          param_ref = f"param[0x{num - 1:02X}]"
          for i in range(size):
            offset_to_param[offset + i] = param_ref

      entries: list[tuple[int, int | str]] = []
      for index, elt in enumerate(basecost_elts):
        try:
          value = _ast.literal_eval(elt)
        except (ValueError, TypeError):
          return _mark_generator_comments(
            f"// TODO: DefineMultiple GLOBAL_VAR basecost (line {node.line}) has unsupported value at index {index}"
          )
        if not isinstance(value, int) or isinstance(value, bool):
          return _mark_generator_comments(
            f"// TODO: DefineMultiple GLOBAL_VAR basecost (line {node.line}) has unsupported value at index {index}"
          )
        # Jeśli ModifySprites modyfikuje bajt pod tym offsetem, podstaw param.
        offset_for_entry = index + 8
        if offset_for_entry in offset_to_param:
          value = offset_to_param[offset_for_entry]
        entries.append((first_id + index, value))
      return format_basecost_block(entries)

  outputs = []
  for index in range(count):
    item_id = first_id + index
    item_props_parts = []
    for key_node, value_node in zip(props_node.keys, props_node.values):
      if key_node is None:
        item_props_parts.append(f"**{ast.unparse(value_node.elts[index])}")
        continue
      try:
        key = ast.literal_eval(key_node)
      except (ValueError, TypeError):
        key = ast.unparse(key_node)
      expr = ast.unparse(value_node.elts[index])
      item_props_parts.append(f"{key!r}: {expr}")
    item_props_str = "{" + ", ".join(item_props_parts) + "}"
    # For FEAT_HOUSES, skip records whose substitute is an additional
    # tile of a multi-tile house (per old_houses mapping).
    if feature == "FEAT_HOUSES":
      _skip = False
      for key_node, value_node in zip(props_node.keys, props_node.values):
        if key_node is not None:
          try:
            key = ast.literal_eval(key_node)
          except (ValueError, TypeError):
            key = ast.unparse(key_node)
          if key == "substitute":
            try:
              sub = ast.literal_eval(value_node.elts[index])
            except (ValueError, TypeError):
              sub = None
        if isinstance(sub, int) and not isinstance(sub, bool) and sub in _OLD_HOUSE_ADDITIONAL_TILES:
          _skip = True
        break
      if _skip:
        continue
    # Build source string and parse to a Define node.
    source = f"Define(feature={raw_feature!r}, id={item_id}, props={item_props_str})"
    parsed = _ast.parse(source).body[0]
    call = parsed.value
    synthetic = Node("Define", None, call, node.line, source)
    outputs.append(generate_define(synthetic, declared_items, cargo_labels, all_nodes))
  return "\n".join(outputs)


def _format_nml_text(text: str | bytes) -> str:
  """Format text as NML string literal.

  Backslashes and double quotes are escaped; carriage returns are
  converted to newlines; non-ASCII characters are kept as-is.
  """
  if isinstance(text, bytes):
    text = text.decode("latin-1")
  text = text.replace("\\", "\\\\")
  text = text.replace('"', '\\"')
  text = text.replace("\r", "\\n")
  text = text.replace("\n", "\\n")
  return '"' + text + '"'


def generate_set_description(node: Node) -> str:
  """Generate NML grf block for SetDescription.

  Emits grfid, name, desc, version and min_compatible_version.
  Name and description are emitted as direct text literals.
  """
  args = NodeArguments(node).normalized

  grfid = args.get("grfid")
  name = args.get("name")
  description = args.get("description")

  if grfid is None:
    return ""

  if isinstance(grfid, bytes):
    grfid_text = _format_grfid(grfid)
  elif isinstance(grfid, str):
    grfid_text = _format_nml_text(grfid)
  else:
    return ""

  name_text = _format_nml_text(name) if isinstance(name, (str, bytes)) else '""'
  desc_text = _format_nml_text(description) if isinstance(description, (str, bytes)) else '""'

  lines = [
    "grf {",
    f"    grfid: {grfid_text};",
    f"    name: {name_text};",
    f"    desc: {desc_text};",
    "    version: 1;",
    "    min_compatible_version: 1;",
    "}",
  ]
  return "\n".join(lines) + "\n"
