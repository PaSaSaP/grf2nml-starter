"""define_core — core orchestration for Define and DefineMultiple.

Responsibilities:
- Parse property dicts from AST nodes (_define_properties).
- Prepare shared data for Define (_prepare_define).
- Dispatch feature-specific generation (_dispatch_define_feature).
- Generate NML for generic Define items (generate_define).
- Expand DefineMultiple into per-item Define calls (generate_define_multiple).

Feature-specific generators live in separate modules:
- cargo_define  → FEAT_CARGOS
- house_define  → FEAT_HOUSES
- industry_define → FEAT_INDUSTRIES
- train_define   → FEAT_TRAINS
- global_var     → GLOBAL_VAR / FEAT_GLOBAL_VAR
"""

import ast
import re
from collections.abc import Mapping

from ..cargotable import CargoTable, coerce_cargo_table
from .ast_helpers import integer_expression, expression_value
from .bitmask import format_bitmask
from .comments import mark_generator_comments, normalize_feature_name
from .constants import (
  BITMASK_PROPERTIES,
  CARGO_ACCEPTANCE_PROPERTIES,
  DEFINE_PROPERTY_MAP,
  INDUSTRY_TILE_ANIMATION_TRIGGERS,
  INDUSTRY_TILE_CALLBACK_FLAGS,
  INDUSTRY_TILE_SPECIAL_FLAGS,
  LAND_SHAPE_FLAGS,
)
from .loader import GLOBAL_CONSTANT_NUMBERS
from ..project_logging import get_logger
from ..parser import Node, NodeArguments
from .node_args import DefineArgs, DefineMultipleArgs
from .global_var import generate_global_var
from .industry_define import format_animation_info, decode_tile_acceptance
from .house_define import _OLD_HOUSE_ADDITIONAL_TILES

logger = get_logger("defines")


# ---------------------------------------------------------------------------
# Property parsing
# ---------------------------------------------------------------------------


def define_properties(node: Node, fallback) -> list[tuple[str, object]] | None:
  """Parsuje właściwości z węzła AST props na listę par (nazwa, wartość)."""
  from .industry_define import parse_layouts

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
          value = integer_expression(value_node) if key in BITMASK_PROPERTIES or key == "railtype_flags" else None
          if value is None:
            if key == "layouts":
              layouts = parse_layouts(value_node)
              value = layouts if layouts is not None else ast.unparse(value_node)
            elif key in CARGO_ACCEPTANCE_PROPERTIES and isinstance(value_node, (ast.List, ast.Tuple)):
              value = tuple(expression_value(element) for element in value_node.elts)
            else:
              value = ast.unparse(value_node)
      properties.append((str(key), value))
    return properties
  if isinstance(fallback, dict):
    return list(fallback.items())
  return None


# ---------------------------------------------------------------------------
# Formatting helpers
# ---------------------------------------------------------------------------


def format_item_header(
  feat_feature: str,
  item_name: str,
  item_id: object,
  declared_items: set[tuple[str, str]] | None = None,
) -> str:
  item_key = (feat_feature, str(item_id))
  if declared_items is not None:
    if item_key in declared_items:
      return f"item({feat_feature}, {item_name}) {{"
    declared_items.add(item_key)
  return f"item({feat_feature}, {item_name}, {item_id}) {{"


def prior_declared_items(
  node: Node,
  all_nodes: list[Node],
) -> set[tuple[str, str]]:
  declared: set[tuple[str, str]] = set()
  for candidate in all_nodes:
    if candidate is node:
      break
    if candidate.kind == "Define":
      args: DefineArgs = NodeArguments(candidate).normalized
      feat_feature = normalize_feature_name(args.get("feature", "UNKNOWN"))
      item_id = args.get("id")
      if item_id is not None:
        declared.add((feat_feature, str(item_id)))
    elif candidate.kind == "Action3":
      args = NodeArguments(candidate).normalized
      feat_feature = normalize_feature_name(args.get("feature", "UNKNOWN"))
      ids = args.get("ids", [])
      if isinstance(ids, (list, tuple)):
        for item_id in ids:
          if isinstance(item_id, int) and not isinstance(item_id, bool):
            declared.add((feat_feature, str(item_id)))
  return declared


def prepare_define(
  node: Node,
  declared_items: set[tuple[str, str]] | None,
  cargo_labels: CargoTable | Mapping[int, str] | None,
) -> tuple[str, object, list[tuple[str, object]] | None, CargoTable | None]:
  """Przygotowuje wspólne dane potrzebne do generowania definicji."""
  args: DefineArgs = NodeArguments(node).normalized
  feat_feature = normalize_feature_name(args.get("feature", "UNKNOWN"))
  item_id = args.get("id", "UNKNOWN")
  props = define_properties(node, args.get("props", {}))
  if cargo_labels is None and isinstance(declared_items, (CargoTable, Mapping)):
    cargo_labels = declared_items
    declared_items = None
  table = coerce_cargo_table(cargo_labels)
  return feat_feature, item_id, props, table


# ---------------------------------------------------------------------------
# Feature dispatch
# ---------------------------------------------------------------------------


def dispatch_define_feature(
  feat_feature: str,
  item_id: object,
  props: list[tuple[str, object]],
  declared_items: set[tuple[str, str]] | None,
  table: CargoTable | None,
  all_nodes: list[Node] | None,
  node_line: int = 0,
  modify_sprites: list[dict] | None = None,
) -> str | None:
  """Wybiera generator właściwy dla danego feature.

  Zwraca sformatowany wynik lub None gdy feature nie ma dedykowanego
  generatora (obsługiwane jest potem przez ścieżkę ogólną).
  """
  from .cargo_define import generate_cargo_define
  from .house_define import generate_house_define
  from .industry_define import generate_industry_define
  from .define_features.train_define import generate_train_define
  from .define_features.railtype_define import generate_railtype_define

  if feat_feature == "FEAT_INDUSTRIES":
    return generate_industry_define(item_id, props, declared_items, table)
  if feat_feature == "FEAT_HOUSES":
    return generate_house_define(item_id, props, declared_items, table)
  if feat_feature == "FEAT_TRAINS":
    return generate_train_define(
      item_id,
      props,
      declared_items,
      table,
      all_nodes,
    )
  if feat_feature == "FEAT_RAILTYPES":
    return generate_railtype_define(item_id, props, declared_items, table)
  if feat_feature == "FEAT_CARGOS":
    return generate_cargo_define(item_id, props, declared_items, table, all_nodes)

  # GLOBAL_VAR / FEAT_GLOBAL_VAR — obsługiwane przez global_var.py.
  return generate_global_var(
    feat_feature,
    item_id,
    props,
    table,
    all_nodes,
    node_line,
    modify_sprites=modify_sprites,
  )


# ---------------------------------------------------------------------------
# Cargo acceptance preparation
# ---------------------------------------------------------------------------


def _prepare_cargo_acceptance(
  props: list[tuple[str, object]],
  table: CargoTable | None,
) -> tuple[list[tuple[object, int]], dict[int, str], list[int], int | None]:
  """Decodes cargo acceptance properties into (pairs, errors, indices, first_index)."""
  cargo_acceptance: list[tuple[object, int]] = []
  cargo_errors: dict[int, str] = {}
  cargo_property_indices = [
    index for index, (source_name, _) in enumerate(props) if source_name in CARGO_ACCEPTANCE_PROPERTIES
  ]
  for index in cargo_property_indices:
    source_name, value = props[index]
    decoded = decode_tile_acceptance(value)
    if decoded is None:
      cargo_errors[index] = f"// TODO: Cannot decode {source_name} as cargo acceptance"
    else:
      cargo_acceptance.extend(decoded)

  first_cargo_property = cargo_property_indices[0] if cargo_property_indices else None
  return cargo_acceptance, cargo_errors, cargo_property_indices, first_cargo_property


# ---------------------------------------------------------------------------
# Generic property formatting
# ---------------------------------------------------------------------------


def _format_tile_acceptance_entries(
  source_name: str,
  value: object,
  table: CargoTable | None,
  missing: list[int],
) -> tuple[list[str], bool]:
  """Formats tile_acceptance_list / accepted_cargos into NML entries."""
  from .cargo_define import format_cargo_id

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
        cargo_label = format_cargo_id(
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
  from .cargo_define import format_cargo_id

  entries: list[str] = []
  for cargo_id, amount in cargo_acceptance:
    if isinstance(cargo_id, int) and not isinstance(cargo_id, bool):
      cargo_label = format_cargo_id(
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


def _format_define_properties(
  props: list[tuple[str, object]],
  feat_feature: str,
  table: CargoTable | None,
  cargo_acceptance: list[tuple[object, int]],
  cargo_errors: dict[int, str],
  first_cargo_property: int | None,
  lines: list[str],
) -> None:
  """Formats each property of a generic Define into NML lines (appended to `lines`)."""
  for index, (source_name, value) in enumerate(props):
    if feat_feature == "FEAT_INDUSTRYTILES":
      if source_name == "override_type":
        lines.append(f"        override: {value};")
        continue

      if source_name in {"tile_acceptance_list", "accepted_cargos"}:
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
        formatted_value, todo = format_bitmask(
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
        animation_info, todo = format_animation_info(value)
        if todo is not None:
          lines.append(f"        {todo}")
        if animation_info is not None:
          lines.append(f"        animation_info: {animation_info};")
        continue

    target_name = DEFINE_PROPERTY_MAP.get(source_name)
    if target_name is None:
      lines.append(f"        // TODO: Unsupported property {source_name!r}: {value!r}")
      continue
    if feat_feature == "FEAT_INDUSTRYTILES" and source_name in BITMASK_PROPERTIES:
      named_flags = ()
      if source_name == "land_shape_flags":
        named_flags = LAND_SHAPE_FLAGS
      elif source_name == "flags":
        named_flags = INDUSTRY_TILE_SPECIAL_FLAGS
      elif source_name == "cb25_triggers":
        named_flags = INDUSTRY_TILE_ANIMATION_TRIGGERS
      formatted_value, todo = format_bitmask(
        value,
        named_flags,
        source_name,
        nml_bitmask=True,
      )
      if todo is not None:
        lines.append(f"        {todo}")
      value = formatted_value
    lines.append(f"        {target_name}: {value};")


# ---------------------------------------------------------------------------
# TRAIN climates_available = NO_CLIMATE -> disable_item
# ---------------------------------------------------------------------------


def _literal_key(key_node: ast.expr) -> object:
  try:
    return ast.literal_eval(key_node)
  except (ValueError, TypeError):
    return ast.unparse(key_node)


def _eval_constant_expression(node: ast.expr) -> object:
  try:
    return ast.literal_eval(node)
  except (ValueError, TypeError):
    if isinstance(node, ast.Attribute) and node.attr in GLOBAL_CONSTANT_NUMBERS:
      return GLOBAL_CONSTANT_NUMBERS[node.attr]
    return None


def _is_no_climate_value(value: object) -> bool:
  return isinstance(value, int) and not isinstance(value, bool) and value == 0


def _build_define_props_source(
  props_node: ast.Dict,
  index: int | None = None,
  exclude_keys: frozenset[str] = frozenset(),
) -> str:
  """Builds a props literal from an AST dict, optionally excluding keys."""
  parts: list[str] = []
  for key_node, value_node in zip(props_node.keys, props_node.values):
    if key_node is None:
      if index is None:
        parts.append(f"**{ast.unparse(value_node)}")
      else:
        parts.append(f"**{ast.unparse(value_node.elts[index])}")
      continue
    key = _literal_key(key_node)
    if isinstance(key, str) and key in exclude_keys:
      continue
    if index is None:
      parts.append(f"{key!r}: {ast.unparse(value_node)}")
    else:
      parts.append(f"{key!r}: {ast.unparse(value_node.elts[index])}")
  return "{" + ", ".join(parts) + "}"


def _has_non_climate_key_at(props_node: ast.Dict, index: int) -> bool:
  for key_node, _ in zip(props_node.keys, props_node.values):
    if key_node is None:
      return True
    if _literal_key(key_node) != "climates_available":
      return True
  return False


def _build_synthetic_define(
  node: Node,
  item_id: int,
  props_source: str,
  raw_feature: object,
) -> Node:
  source = f"Define(feature={raw_feature!r}, id={item_id!r}, props={props_source})"
  parsed = ast.parse(source).body[0]
  return Node("Define", None, parsed.value, node.line, source)


def _generate_train_define_from_source(
  node: Node,
  item_id: int,
  props_source: str,
  declared_items: set[tuple[str, str]] | None,
  cargo_labels: CargoTable | Mapping[int, str] | None,
  all_nodes: list[Node] | None,
) -> str:
  synthetic = _build_synthetic_define(node, item_id, props_source, "TRAIN")
  return generate_define(synthetic, declared_items, cargo_labels, all_nodes)


def _has_property_content(output: str) -> bool:
  match = re.search(r"property \{(.*?)\n\s*\}", output, re.DOTALL)
  if match is None:
    return False
  return any(line.strip() not in {"", "}"} for line in match.group(1).splitlines())


def _generate_train_no_climate_define(
  node: Node,
  item_id: object,
  props: list[tuple[str, object]],
  declared_items: set[tuple[str, str]] | None,
  cargo_labels: CargoTable | Mapping[int, str] | None,
  all_nodes: list[Node] | None,
) -> str | None:
  if not isinstance(item_id, int) or isinstance(item_id, bool):
    return None
  climate_index = next(
    (index for index, (name, _) in enumerate(props) if name == "climates_available"),
    None,
  )
  if climate_index is None or not _is_no_climate_value(props[climate_index][1]):
    return None

  props_node = NodeArguments(node).raw.get("props")
  if not isinstance(props_node, ast.Dict):
    return None

  filtered_source = _build_define_props_source(
    props_node,
    exclude_keys=frozenset({"climates_available"}),
  )
  if filtered_source == "{}":
    return f"disable_item(FEAT_TRAINS, {item_id});\n"

  output = _generate_train_define_from_source(
    node,
    item_id,
    filtered_source,
    declared_items,
    cargo_labels,
    all_nodes,
  )
  if not _has_property_content(output):
    return f"disable_item(FEAT_TRAINS, {item_id});\n"
  return f"{output.rstrip()}\ndisable_item(FEAT_TRAINS, {item_id});\n"


def _generate_define_multiple_train_no_climate(
  node: Node,
  feat_feature: str,
  first_id: int,
  count: int,
  props_node: ast.Dict,
  declared_items: set[tuple[str, str]] | None,
  cargo_labels: CargoTable | Mapping[int, str] | None,
  all_nodes: list[Node] | None,
) -> str | None:
  if feat_feature != "FEAT_TRAINS":
    return None
  if not isinstance(first_id, int) or isinstance(first_id, bool):
    return None
  if not isinstance(count, int) or isinstance(count, bool) or count < 0:
    return None
  if count == 0:
    return ""

  climate_value_node = next(
    (
      value_node
      for key_node, value_node in zip(props_node.keys, props_node.values)
      if key_node is not None and _literal_key(key_node) == "climates_available"
    ),
    None,
  )
  if not isinstance(climate_value_node, (ast.List, ast.Tuple)):
    return None

  climate_values = [_eval_constant_expression(element) for element in climate_value_node.elts]
  if len(climate_values) != count:
    return None
  no_climate = [_is_no_climate_value(value) for value in climate_values]
  has_extra = [_has_non_climate_key_at(props_node, index) for index in range(count)]

  outputs: list[str] = []
  if all(no_climate):
    for index, extra in enumerate(has_extra):
      if not extra:
        continue
      source = _build_define_props_source(
        props_node,
        index,
        exclude_keys=frozenset({"climates_available"}),
      )
      item_output = _generate_train_define_from_source(
        node,
        first_id + index,
        source,
        declared_items,
        cargo_labels,
        all_nodes,
      )
      if _has_property_content(item_output):
        outputs.append(item_output.rstrip())
    if count == 1:
      outputs.append(f"disable_item(FEAT_TRAINS, {first_id});")
    else:
      outputs.append(f"disable_item(FEAT_TRAINS, {first_id}, {first_id + count - 1});")
    return "\n".join(outputs) + "\n"

  index = 0
  while index < count:
    if not no_climate[index]:
      source = _build_define_props_source(props_node, index)
      outputs.append(
        _generate_train_define_from_source(
          node,
          first_id + index,
          source,
          declared_items,
          cargo_labels,
          all_nodes,
        ).rstrip()
      )
      index += 1
      continue

    if has_extra[index]:
      source = _build_define_props_source(
        props_node,
        index,
        exclude_keys=frozenset({"climates_available"}),
      )
      item_output = _generate_train_define_from_source(
        node,
        first_id + index,
        source,
        declared_items,
        cargo_labels,
        all_nodes,
      )
      if _has_property_content(item_output):
        outputs.append(item_output.rstrip())
      outputs.append(f"disable_item(FEAT_TRAINS, {first_id + index});")
      index += 1
      continue

    start = index
    while index < count and no_climate[index] and not has_extra[index]:
      index += 1
    if index - start == 1:
      outputs.append(f"disable_item(FEAT_TRAINS, {first_id + start});")
    else:
      outputs.append(f"disable_item(FEAT_TRAINS, {first_id + start}, {first_id + index - 1});")

  return "\n".join(outputs) + "\n"


# ---------------------------------------------------------------------------
# generate_define
# ---------------------------------------------------------------------------


def generate_define(
  node: Node,
  declared_items: set[tuple[str, str]] | None = None,
  cargo_labels: CargoTable | Mapping[int, str] | None = None,
  all_nodes: list[Node] | None = None,
  modify_sprites: list[dict] | None = None,
) -> str:
  """Generate NML for a single Define (Action 0)."""
  feat_feature, item_id, props, table = prepare_define(node, declared_items, cargo_labels)

  logger.debug("Define %s (%s): %d properties", item_id, feat_feature, len(props) if props else 0)

  if props is None:
    return mark_generator_comments(
      f"// TODO: Cannot parse Define properties (line {node.line})\n// {node.source.replace(chr(10), chr(10) + '// ')}"
    )

  if feat_feature == "FEAT_TRAINS":
    no_climate_output = _generate_train_no_climate_define(
      node,
      item_id,
      props,
      declared_items,
      table,
      all_nodes,
    )
    if no_climate_output is not None:
      return mark_generator_comments(no_climate_output)

  dispatched = dispatch_define_feature(
    feat_feature,
    item_id,
    props,
    declared_items,
    table,
    all_nodes,
    node.line,
    modify_sprites=modify_sprites,
  )
  if dispatched is not None:
    return mark_generator_comments(dispatched)

  if feat_feature == "FEAT_INDUSTRYTILES":
    item_name = f"industry_tile_{item_id}"
  else:
    item_name = f"item_{str(item_id).replace('-', '_')}"

  lines = [
    format_item_header(feat_feature, item_name, item_id, declared_items),
    "    property {",
  ]

  if feat_feature == "FEAT_INDUSTRYTILES":
    props = sorted(props, key=lambda prop: prop[0] != "substitute_type")

  cargo_acceptance, cargo_errors, _indices, first_cargo_property = _prepare_cargo_acceptance(props, table)

  _format_define_properties(props, feat_feature, table, cargo_acceptance, cargo_errors, first_cargo_property, lines)

  lines.extend(["    }", "}"])

  return mark_generator_comments("\n".join(lines))


# ---------------------------------------------------------------------------
# DefineMultiple expansion helpers
# ---------------------------------------------------------------------------


def _expand_define_multiple_non_global(
  node: Node,
  feat_feature: str,
  raw_feature: object,
  first_id: int,
  count: int,
  props_node: ast.Dict,
  declared_items: set[tuple[str, str]] | None,
  cargo_labels: CargoTable | Mapping[int, str] | None,
  all_nodes: list[Node] | None,
) -> str:
  """Expands a non-global DefineMultiple into per-item Define calls."""
  outputs: list[str] = []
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
    if feat_feature == "FEAT_HOUSES":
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
    parsed = ast.parse(source).body[0]
    call = parsed.value
    synthetic = Node("Define", None, call, node.line, source)
    outputs.append(generate_define(synthetic, declared_items, cargo_labels, all_nodes))
  return "\n".join(outputs)


# ---------------------------------------------------------------------------
# generate_define_multiple
# ---------------------------------------------------------------------------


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
  cargotable block; GLOBAL_VAR with basecost generates a basecost block.
  """
  args: DefineMultipleArgs = NodeArguments(node).normalized
  feat_feature = normalize_feature_name(args.get("feature", "UNKNOWN"))
  raw_feature = args.get("feature", "UNKNOWN")
  first_id = args.get("first_id")
  count = args.get("count")

  import ast as _ast

  props_node = NodeArguments(node).raw.get("props")
  if not isinstance(props_node, _ast.Dict):
    return mark_generator_comments(
      f"// TODO: DefineMultiple has invalid props (line {node.line})\n"
      f"// {node.source.replace(chr(10), chr(10) + '// ')}"
    )

  # Validate that every property value is a list/tuple of the right length.
  for key_node, value_node in zip(props_node.keys, props_node.values):
    if not isinstance(value_node, (_ast.List, _ast.Tuple)):
      return mark_generator_comments(
        f"// TODO: DefineMultiple property has invalid value "
        f"(line {node.line})\n"
        f"// {node.source.replace(chr(10), chr(10) + '// ')}"
      )
    key = _ast.unparse(key_node) if key_node is not None else "**"
    try:
      key_value = _ast.literal_eval(key_node) if key_node is not None else "**"
    except (ValueError, TypeError):
      key_value = key
    if feat_feature in {"GLOBAL_VAR", "FEAT_GLOBAL_VAR"} and key_value in {"cargo_table", "railtype_table"}:
      # cargo_table length is unrelated to count; railtype_table length must
      # equal count.  Both are validated in their handlers below.
      continue
    if len(value_node.elts) != count:
      return mark_generator_comments(
        f"// TODO: DefineMultiple property {key} has invalid length "
        f"(line {node.line})\n"
        f"// {node.source.replace(chr(10), chr(10) + '// ')}"
      )

  # GLOBAL_VAR: cargo_table builds a single shared cargotable block.
  if feat_feature in {"GLOBAL_VAR", "FEAT_GLOBAL_VAR"}:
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
          return mark_generator_comments(
            f"// TODO: DefineMultiple GLOBAL_VAR cargo_table (line {node.line}) has unsupported entry at index {index}"
          )
      from .global_var import build_cargotable_block

      return build_cargotable_block(entries)

    # GLOBAL_VAR with railtype_table: emit a static railtypetable block.
    # The labels are the table entries; ModifySprites is mapped with the
    # shared four-byte entry logic by build_railtype_table_block.
    railtype_elts: list[_ast.expr] | None = None
    for key_node, value_node in zip(props_node.keys, props_node.values):
      if key_node is None:
        continue
      try:
        key = _ast.literal_eval(key_node)
      except (ValueError, TypeError):
        key = _ast.unparse(key_node)
      if key == "railtype_table":
        if isinstance(value_node, (_ast.List, _ast.Tuple)):
          railtype_elts = value_node.elts
        break
    if railtype_elts is not None:
      if not (isinstance(first_id, int) and not isinstance(first_id, bool)):
        return mark_generator_comments(
          f"// TODO: DefineMultiple GLOBAL_VAR railtype_table (line {node.line}) has invalid first_id"
        )
      if not (isinstance(count, int) and not isinstance(count, bool)) or count <= 0:
        return mark_generator_comments(
          f"// TODO: DefineMultiple GLOBAL_VAR railtype_table (line {node.line}) has invalid count"
        )
      if len(railtype_elts) != count:
        return mark_generator_comments(
          f"// TODO: DefineMultiple GLOBAL_VAR railtype_table (line {node.line}) has invalid length"
        )
      entries: list[bytes | str] = []
      for index, elt in enumerate(railtype_elts):
        try:
          value = _ast.literal_eval(elt)
        except (ValueError, TypeError):
          return mark_generator_comments(
            f"// TODO: DefineMultiple GLOBAL_VAR railtype_table (line {node.line}) has unsupported entry at index {index}"
          )
        if not isinstance(value, (bytes, str)) or isinstance(value, bool):
          return mark_generator_comments(
            f"// TODO: DefineMultiple GLOBAL_VAR railtype_table (line {node.line}) has unsupported entry at index {index}"
          )
        entries.append(value)
      from .global_var_table import build_railtype_table_block

      return build_railtype_table_block(entries, modify_sprites)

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
      from .global_var import generate_global_var_basecost_multiple

      return generate_global_var_basecost_multiple(node, first_id, count, basecost_elts, modify_sprites)

  if feat_feature == "FEAT_TRAINS":
    multiple_output = _generate_define_multiple_train_no_climate(
      node,
      feat_feature,
      first_id,
      count,
      props_node,
      declared_items,
      cargo_labels,
      all_nodes,
    )
    if multiple_output is not None:
      return mark_generator_comments(multiple_output)

  # Non-global features: expand into ordinary Define calls.
  if not isinstance(first_id, int) or isinstance(first_id, bool):
    return mark_generator_comments(
      f"// TODO: DefineMultiple has invalid first_id (line {node.line})\n"
      f"// {node.source.replace(chr(10), chr(10) + '// ')}"
    )
  if not isinstance(count, int) or isinstance(count, bool) or count < 0:
    return mark_generator_comments(
      f"// TODO: DefineMultiple has invalid count (line {node.line})\n"
      f"// {node.source.replace(chr(10), chr(10) + '// ')}"
    )

  return _expand_define_multiple_non_global(
    node, feat_feature, raw_feature, first_id, count, props_node, declared_items, cargo_labels, all_nodes
  )
