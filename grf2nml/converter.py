"""Konwersja pliku wyjścia dekompresora GRF na NML."""

import ast
import logging
from collections import deque
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path

from .cargotable import CargoTable, load_cargotable
from .label_tables import (
  ConversionTables,
  RailtypeTable,
  coerce_railtyable_table,
)
from .generator.train_sort_purchase_list import build_sort_purchase_list_block, reset_sort_purchase_list_state
from .project_logging import get_logger, Progress, setup_logging
from .parser import Node, literal, parse_file, ParseError, NodeArguments
from .generator import (
  collect_object_callback_names,
  collect_switch_callback_contexts,
  collect_switch_callback_names,
  collect_switch_naming_diagnostics,
  build_object_new_names,
  build_label_sprite_map,
  build_sprite_index,
  generate_node,
  generate_stub,
  sorted_sprite_numbers,
)
from .generator.action3 import (
  action3_dispatcher,
  build_house_graphics_data,
  normalize_feature_name,
  is_current_callback_expression,
)
from .generator.node_args import DefineArgs
from .generator.ast_helpers import ast_integer
from .generator.defines import decode_industry_cargos
from .generator.references import build_action2_maps, resolve_action2_name
from .generator.sprites import generate_replace_old_sprites
from .generator.callback_resolver import SwitchCallbackContext
from .generator.sprite_recolour import following_palette_remap_indices
from .generator.variable_sizes import resolve_size_override_set
from .generator.item_blocks import normalize_empty_item_blocks
from . import split as split_module

logger = get_logger("converter")


def _extract_modify_sprites(node: Node) -> list[dict] | None:
  """Returns the ModifySprites dictionary list from the first positional argument."""
  modify_args = []
  for arg in node.call.args:
    value = literal(arg)
    if value is None:
      value = ast.unparse(arg)
    modify_args.append(value)

  if not modify_args or not isinstance(modify_args[0], list):
    return None
  return [m for m in modify_args[0] if isinstance(m, dict)]


def _modify_sprites_replace_pair(modify_node, replace_node, all_nodes: list) -> str:
  """Obsługa pary ModifySprites + ReplaceOldSprites.

  Tylko przypadek offset == 3 jest obsługiwany: modyfikuje pierwszy
  parametr pierwszego zestawu ReplaceOldSprites na param[0x{num:02X}].
  """

  # ModifySprites ma argument pozycyjny (listę słowników), nie keyword
  modify_args = []
  for arg in modify_node.call.args:
    value = literal(arg)
    if value is None:
      value = ast.unparse(arg)
    modify_args.append(value)

  if not modify_args or not isinstance(modify_args[0], list):
    return generate_stub(
      modify_node,
      reason="ModifySprites has no decodable sprite modifications",
    )

  modifications = modify_args[0]
  offset3_entry = None
  for mod in modifications:
    if (
      isinstance(mod, dict)
      and mod.get("offset") == 3
      and isinstance(mod.get("num"), int)
      and not isinstance(mod.get("num"), bool)
    ):
      offset3_entry = mod
      break

  if offset3_entry is None:
    return generate_stub(
      modify_node,
      reason="ModifySprites has no offset==3 entry",
    )

  num = offset3_entry["num"]
  param_ref = f"param[0x{num:02X}]"

  return generate_replace_old_sprites(
    replace_node,
    all_nodes,
    first_sprite_override=param_ref,
  )


def _resolve_cargo_table(
  cargotable: str | Path | CargoTable | Mapping[int, str] | None,
  cargo_labels: CargoTable | Mapping[int, str] | None,
) -> CargoTable | None:
  if cargo_labels is not None:
    if isinstance(cargo_labels, CargoTable):
      return cargo_labels
    if isinstance(cargo_labels, Mapping):
      return CargoTable(cargo_labels)
    raise TypeError("cargo_labels must be a CargoTable, a mapping of cargo indices to labels, or None")
  if cargotable is None:
    return None
  if isinstance(cargotable, CargoTable):
    return cargotable
  if isinstance(cargotable, Mapping):
    return CargoTable(cargotable)
  if isinstance(cargotable, (str, Path)):
    return load_cargotable(cargotable)
  raise TypeError("cargotable must be a path, a CargoTable, a mapping of cargo indices to labels, or None")


from .callback_graph import (
  _NodeAnalysis,
  _CallbackGraphStats,
  build_callback_graph,
  combine_callback_analysis,
  find_cycle_in_scc,
  detect_cycle_problems,
  analyze_callback_graph,
  build_production_callback_links,
  explore_produce_256_ticks,
  follow_produce_256_ticks_path,
)


def _merge_object_properties(
  existing: dict[str, object] | None,
  new: dict[str, object],
) -> dict[str, object]:
  """Merge two property dicts for the same (feature, id) object.

  Earlier definitions take precedence: a later Define may only fill in
  properties that the earlier ones did not specify. This matches the
  decompiled-GRF pattern where several Define blocks describe different
  properties of the same object. ``None`` values are treated as "not
  specified" and are filled by the other side. The merge is shallow and
  keyed by property name; it is the single shared aggregation point used
  for every feature that needs complete object data.
  """
  if existing is None:
    return dict(new)
  merged = dict(existing)
  for key, value in new.items():
    if merged.get(key) is None and value is not None:
      merged[key] = value
  return merged


@dataclass
class _ConversionResult:
  """Wynik właściwej konwersji (etap 2).

  Przechowuje wszystkie dane potrzebne do finalizacji i zapisu wyników,
  w tym konteksty wymagane przez --split.
  """

  chunks: list[str]
  counts: dict[str, int]
  sprite_ok: int
  sprite_fail: int
  tree_nodes: list[Node]
  declared_items: set[tuple[str, str]]
  node_chunks: dict[int, str]
  suppressed_node_ids: set[int]
  action2_nodes_by_name: dict[str, Node]
  action2_by_ref_id: dict[int, list[str]]
  switch_callback_names: dict[str, SwitchCallbackContext] | None
  object_new_names: dict[str, str] | None
  switch_naming_diagnostics: dict[str, str] | None
  conversion_tables: ConversionTables
  house_graphics_data: (
    tuple[
      dict[int, tuple[int, str]],
      dict[int, list[tuple[str, str]]],
      dict[int, str],
    ]
    | None
  )
  sprite_index: dict[int, int]
  sorted_sprites: list[int]
  label_sprite_map: dict[int, int]
  industry_cargos: dict[int, dict[str, list[int] | None]]
  name_to_industry: dict[str, int]
  production_callback_diagnostics: dict


def _collect_inline_railtyable_table(
  tree_nodes: list[Node],
) -> RailtypeTable | None:
  """Build a table from inline GLOBAL_VAR railtyable_table entries, if present."""
  result: RailtypeTable | None = None
  for node in tree_nodes:
    if node.kind not in {"Define", "DefineMultiple"}:
      continue
    args = NodeArguments(node).normalized
    if args.get("feature") not in {"GLOBAL_VAR", "FEAT_GLOBAL_VAR"}:
      continue
    props_node = NodeArguments(node).raw.get("props")
    if not isinstance(props_node, ast.Dict):
      continue
    value_node: ast.AST | None = None
    for key_node, candidate in zip(props_node.keys, props_node.values):
      if key_node is None:
        continue
      try:
        key = ast.literal_eval(key_node)
      except (ValueError, TypeError):
        continue
      if key in {"railtype_table", "railtyable_table"}:
        value_node = candidate
        break
    if value_node is None:
      continue
    try:
      entries = ast.literal_eval(value_node)
    except (ValueError, TypeError):
      continue
    if not isinstance(entries, (list, tuple)):
      continue
    labels: dict[int, bytes | str] = {}
    valid = True
    for index, value in enumerate(entries):
      if not isinstance(value, (bytes, str)) or isinstance(value, bool):
        valid = False
        break
      labels[index] = value
    if valid:
      result = RailtypeTable(labels, source="inline")
  return result


def _prepare_conversion_inputs(
  log_file: str | None,
  log_level: str,
  cargotable: str | Path | CargoTable | Mapping[int, str] | None,
  cargo_table: str | Path | CargoTable | Mapping[int, str] | None,
  cargo_labels: CargoTable | Mapping[int, str] | None,
  railtyable_table: RailtypeTable | Mapping[int, str | bytes] | str | Path | None,
  size_config,
) -> tuple[object, CargoTable | None, RailtypeTable | None]:
  """Etap 1: przygotowanie i walidacja danych wejściowych.

  Konfiguruje logowanie, rozpoznaje cargotable i przygotowuje nadpisania
  rozmiarów zmiennych. Kolejność side-effectów jest zachowana:
  logowanie, potem cargotable, potem size_config.
  """
  setup_logging(log_file=log_file, log_level=log_level)

  size_overrides = resolve_size_override_set(size_config)

  if cargotable is None:
    cargotable = cargo_table
  cargo_table_obj = _resolve_cargo_table(cargotable, cargo_labels)
  if cargo_table_obj is not None:
    logger.debug(
      "Używam cargotable: %d pozycji z %s",
      len(cargo_table_obj),
      cargo_table_obj.source or "<memory>",
    )

  railtyable_table_obj = coerce_railtyable_table(railtyable_table)
  if railtyable_table_obj is not None:
    logger.debug(
      "Uzywam railtyable table: %d pozycji z %s",
      len(railtyable_table_obj),
      railtyable_table_obj.source or "<memory>",
    )

  return size_overrides, cargo_table_obj, railtyable_table_obj


def _convert_impl(
  input_path: str,
  size_overrides,
  cargo_table_obj: CargoTable | None,
  railtyable_table_obj: RailtypeTable | None = None,
  line_numbers: bool = False,
) -> _ConversionResult:
  """Etap 2: właściwa konwersja.

  Parsuje wejście, buduje konteksty callbacków i generuje NML dla każdego
  węzła. Kolejność operacji jest zachowana zgodnie z oryginalną
  implementacją convert().
  """
  chunks: list[str] = []
  counts: dict[str, int] = {}

  # Etap 1: parsowanie na węzły AST (postęp raportowany w parser.py)
  logger.info("Rozpoczynam parsowanie pliku: %s", input_path)
  try:
    tree_nodes = list(parse_file(input_path))
  except ParseError:
    logger.exception("Błąd podczas parsowania pliku %s", input_path)
    raise
  total = len(tree_nodes)
  logger.info("Znalezione %d węzłów AST", total)

  inline_railtyable_table = _collect_inline_railtyable_table(tree_nodes)
  conversion_tables = ConversionTables(
    cargotable=cargo_table_obj,
    railtyable_table=railtyable_table_obj,
    inline_railtyable_table=inline_railtyable_table,
  )

  # Etap 2: zbieranie kontekstów callbacków Action3 (postęp w action3.py)
  logger.debug("Rozpoczynam zbieranie kontekstów callbacków Action3")
  switch_callback_contexts = collect_switch_callback_contexts(tree_nodes)
  switch_callback_names = collect_switch_callback_names(tree_nodes, cargo_table_obj)
  object_callback_names = collect_object_callback_names(tree_nodes, cargo_table_obj)
  object_new_names = build_object_new_names(tree_nodes, object_callback_names)
  switch_naming_diagnostics = collect_switch_naming_diagnostics(tree_nodes, switch_callback_names, object_new_names)
  logger.debug(
    "Rozwiązano %d kontekstów switch dla callbacków",
    len(switch_callback_contexts),
  )
  logger.debug(
    "Rozwiązano %d switchi z kontekstami callbacków",
    len(switch_callback_names),
  )
  logger.debug(
    "Przygotowano %d nowych nazw obiektów z kontekstem callbacku",
    len(object_new_names),
  )
  action2_nodes_by_name, action2_by_ref_id = build_action2_maps(tree_nodes)
  house_graphics_data = build_house_graphics_data(
    tree_nodes,
    action2_nodes_by_name,
    action2_by_ref_id,
    object_new_names,
  )
  house_graphics_emitted: set[int] = set()

  # Etap 3.25: powiązanie callbacków produkcji z definicjami branży.
  # Buduj mapę industry_id -> {production_cargo_ids, acceptance_cargo_ids}
  # oraz mapę nazwa callbacku produkcji -> industry_id, korzystając z
  # Action3 dyspozytora (zakres 0x00 = produce_256_ticks lub default).
  industry_cargos: dict[int, dict[str, list[int] | None]] = {}
  name_to_industry: dict[str, int] = {}
  for node in tree_nodes:
    if node.kind != "Define":
      continue
    args: DefineArgs = NodeArguments(node).normalized
    if normalize_feature_name(args.get("feature", "UNKNOWN")) != "FEAT_INDUSTRIES":
      continue
    industry_id = args.get("id")
    if not isinstance(industry_id, int) or isinstance(industry_id, bool):
      continue
    props_node = NodeArguments(node).raw.get("props")
    production_cargo_ids: list[int] | None = None
    acceptance_cargo_ids: list[int] | None = None
    if isinstance(props_node, ast.Dict):
      prop_values = {}
      for key_node, value_node in zip(props_node.keys, props_node.values):
        if key_node is None:
          continue
        try:
          key = ast.literal_eval(key_node)
        except (ValueError, TypeError):
          continue
        try:
          value = ast.literal_eval(value_node)
        except (ValueError, TypeError):
          continue
        prop_values[str(key)] = value
    else:
      prop_values = {}
    production_value = prop_values.get("production_cargo")
    acceptance_value = prop_values.get("acceptance_cargo")
    if production_value is not None:
      decoded = decode_industry_cargos(production_value, 2, 2)
      if decoded is not None:
        production_cargo_ids = decoded
    if acceptance_value is not None:
      decoded = decode_industry_cargos(acceptance_value, 4, 3)
      if decoded is not None:
        acceptance_cargo_ids = decoded
    new_props = {
      "production_cargo_ids": production_cargo_ids,
      "acceptance_cargo_ids": acceptance_cargo_ids,
    }
    industry_cargos[industry_id] = _merge_object_properties(industry_cargos.get(industry_id), new_props)

  # Callback-to-industry linkage: build the graph once and memoize one
  # analysis per node instead of per-Action3 exploration.
  (
    callback_diagnostics,
    industry_to_callback_paths,
    _callback_to_industry_paths,
    industry_unresolved,
    name_to_industry,
    callback_ref_ids,
  ) = build_production_callback_links(tree_nodes, action2_nodes_by_name, action2_by_ref_id)

  production_callback_diagnostics = {
    "callbacks": callback_diagnostics,
    "industry_to_callback_paths": industry_to_callback_paths,
    "industry_unresolved": industry_unresolved,
    "callback_ref_ids": callback_ref_ids,
  }

  # Etap 3.5: budowa indeksów numerów sprite'ów dla Action 7/9/10.
  sprite_index = build_sprite_index(tree_nodes)
  sorted_sprites = sorted_sprite_numbers(tree_nodes)
  label_sprite_map = build_label_sprite_map(tree_nodes)

  # Etap 3: generowanie NML dla każdego węzła
  sprite_kinds = {
    "Action1",
    "BasicSpriteLayout",
    "ExtendedSpriteLayout",
    "SpriteLayout",
    "ReplaceOldSprites",
    "FileSprite",
    "ImageFile",
  }
  sprite_ok = 0
  sprite_fail = 0
  declared_items: set[tuple[str, str]] = set()
  node_chunks: dict[int, str] = {}

  logger.info("Rozpoczynam generowanie NML dla %d węzłów", total)
  progress = Progress(logger, "generating", total=total)
  consumed_node_indices: set[int] = set()
  consumed_sprites: set[int] = set()

  index = 1
  while index <= total:
    node = tree_nodes[index - 1]
    node_index = index - 1

    if node_index in consumed_node_indices:
      index += 1
      continue

    if node.kind is not None:
      counts[node.kind] = counts.get(node.kind, 0) + 1

    # Obsługa pary ModifySprites + ExtendedSpriteLayout.
    if node.kind == "ModifySprites" and index < total and tree_nodes[index].kind == "ExtendedSpriteLayout":
      modify_args = []
      for arg in node.call.args:
        value = literal(arg)
        if value is None:
          value = ast.unparse(arg)
        modify_args.append(value)

      modify_sprites: list[dict] | None = None
      if modify_args and isinstance(modify_args[0], list):
        modify_sprites = [m for m in modify_args[0] if isinstance(m, dict)]

      chunk = generate_node(
        tree_nodes[index],
        tree_nodes,
        switch_callback_contexts,
        declared_items,
        conversion_tables=conversion_tables,
        action2_nodes_by_name=action2_nodes_by_name,
        action2_by_ref_id=action2_by_ref_id,
        size_config=size_overrides,
        switch_callback_names=switch_callback_names,
        object_new_names=object_new_names,
        switch_naming_diagnostics=switch_naming_diagnostics,
        sprite_index=sprite_index,
        sorted_sprites=sorted_sprites,
        label_sprite_map=label_sprite_map,
        consumed_sprites=consumed_sprites,
        node_index=index,
        consumed_node_indices=consumed_node_indices,
        industry_cargos=industry_cargos,
        name_to_industry=name_to_industry,
        production_callback_diagnostics=production_callback_diagnostics,
        modify_sprites=modify_sprites,
        house_graphics_data=house_graphics_data,
        house_graphics_emitted=house_graphics_emitted,
      )
      consumed_node_indices.add(node_index)
      consumed_node_indices.add(index)
      node_chunks[id(tree_nodes[index])] = chunk
    # Obsługa pary ModifySprites + Switch/RandomSwitch.
    elif node.kind == "ModifySprites" and index < total and tree_nodes[index].kind in {"Switch", "RandomSwitch"}:
      modify_sprites = _extract_modify_sprites(node)
      chunk = generate_node(
        tree_nodes[index],
        tree_nodes,
        switch_callback_contexts,
        declared_items,
        conversion_tables=conversion_tables,
        action2_nodes_by_name=action2_nodes_by_name,
        action2_by_ref_id=action2_by_ref_id,
        size_config=size_overrides,
        switch_callback_names=switch_callback_names,
        object_new_names=object_new_names,
        switch_naming_diagnostics=switch_naming_diagnostics,
        sprite_index=sprite_index,
        sorted_sprites=sorted_sprites,
        label_sprite_map=label_sprite_map,
        consumed_sprites=consumed_sprites,
        node_index=index,
        consumed_node_indices=consumed_node_indices,
        industry_cargos=industry_cargos,
        name_to_industry=name_to_industry,
        production_callback_diagnostics=production_callback_diagnostics,
        modify_sprites=modify_sprites,
        house_graphics_data=house_graphics_data,
        house_graphics_emitted=house_graphics_emitted,
      )
      consumed_node_indices.add(node_index)
      consumed_node_indices.add(index)
      node_chunks[id(tree_nodes[index])] = chunk
    # Obsługa pary ModifySprites + ReplaceOldSprites (offset == 3).
    elif node.kind == "ModifySprites" and index < total and tree_nodes[index].kind == "ReplaceOldSprites":
      consumed_node_indices.add(index - 1)  # 0-based: skip the ModifySprites
      consumed_node_indices.add(index)  # 0-based: skip the paired ReplaceOldSprites
      consumed_node_indices.update(following_palette_remap_indices(tree_nodes, index))
      chunk = _modify_sprites_replace_pair(node, tree_nodes[index], tree_nodes)
      node_chunks[id(tree_nodes[index])] = chunk
    # Modyfikacje GLOBAL_VAR dla Define(GLOBAL_VAR) / DefineMultiple(GLOBAL_VAR).
    elif (
      node.kind == "ModifySprites"
      and index < total
      and tree_nodes[index].kind == "Define"
      or node.kind == "ModifySprites"
      and index < total
      and tree_nodes[index].kind == "DefineMultiple"
    ):
      modify_sprites = _extract_modify_sprites(node)
      chunk = generate_node(
        tree_nodes[index],
        tree_nodes,
        switch_callback_contexts,
        declared_items,
        conversion_tables=conversion_tables,
        action2_nodes_by_name=action2_nodes_by_name,
        action2_by_ref_id=action2_by_ref_id,
        size_config=size_overrides,
        switch_callback_names=switch_callback_names,
        object_new_names=object_new_names,
        switch_naming_diagnostics=switch_naming_diagnostics,
        sprite_index=sprite_index,
        sorted_sprites=sorted_sprites,
        label_sprite_map=label_sprite_map,
        consumed_sprites=consumed_sprites,
        node_index=index,
        consumed_node_indices=consumed_node_indices,
        industry_cargos=industry_cargos,
        name_to_industry=name_to_industry,
        production_callback_diagnostics=production_callback_diagnostics,
        modify_sprites=modify_sprites,
        house_graphics_data=house_graphics_data,
        house_graphics_emitted=house_graphics_emitted,
      )
      consumed_node_indices.add(node_index)
      consumed_node_indices.add(index)
      node_chunks[id(tree_nodes[index])] = chunk
    else:
      chunk = generate_node(
        node,
        tree_nodes,
        switch_callback_contexts,
        declared_items,
        conversion_tables=conversion_tables,
        action2_nodes_by_name=action2_nodes_by_name,
        action2_by_ref_id=action2_by_ref_id,
        size_config=size_overrides,
        switch_callback_names=switch_callback_names,
        object_new_names=object_new_names,
        switch_naming_diagnostics=switch_naming_diagnostics,
        sprite_index=sprite_index,
        sorted_sprites=sorted_sprites,
        label_sprite_map=label_sprite_map,
        consumed_sprites=consumed_sprites,
        node_index=node_index,
        consumed_node_indices=consumed_node_indices,
        industry_cargos=industry_cargos,
        name_to_industry=name_to_industry,
        production_callback_diagnostics=production_callback_diagnostics,
        house_graphics_data=house_graphics_data,
        house_graphics_emitted=house_graphics_emitted,
      )
      node_chunks[id(node)] = chunk
      if node.kind == "ReplaceOldSprites":
        consumed_node_indices.add(node_index)
        consumed_node_indices.update(following_palette_remap_indices(tree_nodes, node_index))
    if (
      node.kind == "ModifySprites"
      and index < total
      and tree_nodes[index].kind == "ExtendedSpriteLayout"
      or node.kind == "ModifySprites"
      and index < total
      and tree_nodes[index].kind == "ReplaceOldSprites"
      or node.kind == "ModifySprites"
      and index < total
      and tree_nodes[index].kind == "DefineMultiple"
      or node.kind == "ModifySprites"
      and index < total
      and tree_nodes[index].kind == "Define"
      or node.kind == "ModifySprites"
      and index < total
      and tree_nodes[index].kind in {"Switch", "RandomSwitch"}
    ):
      _paired = True
    else:
      _paired = False
    if chunk:
      emitted_line = tree_nodes[index].line if (_paired and index < total) else node.line
      if line_numbers and emitted_line:
        chunk = f"/// line: {emitted_line}\n{chunk}"
      chunks.append(chunk)

    if node.kind in sprite_kinds:
      if chunk and "TODO" not in chunk:
        sprite_ok += 1
      else:
        sprite_fail += 1

    if index % 50 == 0 or index == total:
      progress.tick(
        index,
        f"{node.kind} (name={node.name}) sprites: ok={sprite_ok} failed={sprite_fail}",
      )

    index += 1

  chunks.extend(build_sort_purchase_list_block())

  logger.info("Wygenerowano %d fragmentów NML", len(chunks))

  return _ConversionResult(
    chunks=chunks,
    counts=counts,
    sprite_ok=sprite_ok,
    sprite_fail=sprite_fail,
    tree_nodes=tree_nodes,
    declared_items=declared_items,
    node_chunks=node_chunks,
    suppressed_node_ids={
      id(tree_nodes[node_index])
      for node_index in consumed_node_indices
      if id(tree_nodes[node_index]) not in node_chunks
    },
    action2_nodes_by_name=action2_nodes_by_name,
    action2_by_ref_id=action2_by_ref_id,
    switch_callback_names=switch_callback_names,
    object_new_names=object_new_names,
    switch_naming_diagnostics=switch_naming_diagnostics,
    house_graphics_data=house_graphics_data,
    sprite_index=sprite_index,
    sorted_sprites=sorted_sprites,
    label_sprite_map=label_sprite_map,
    industry_cargos=industry_cargos,
    name_to_industry=name_to_industry,
    production_callback_diagnostics=production_callback_diagnostics,
    conversion_tables=conversion_tables,
  )


def _finalize_outputs(
  output_path: str,
  result: _ConversionResult,
  split_dir: str | Path | None,
  conversion_tables: ConversionTables,
  size_overrides,
  line_numbers: bool,
) -> None:
  """Etap 3: finalizacja i zapis wyników.

  Zapisuje wygenerowane NML, wypisuje statystyki i wykonuje opcjonalny
  podział na pliki per-obiekt (--split). Kolejność side-effectów jest
  zachowana: zapis wyjścia, potem statystyki, potem split.
  """
  # Zapisz wyjście
  header = [
    "/// Generated by grf2nml-starter",
    "/// This is a partial conversion. Review every TODO before compiling.",
    "",
  ]
  output = normalize_empty_item_blocks("\n".join(header + result.chunks)) + "\n"
  Path(output_path).write_bytes(output.encode("utf-8"))

  logger.info("Zapisano wynik do: %s", output_path)
  print(f"Saved: {output_path}")
  print("Recognized constructs:")
  for kind, count in sorted(result.counts.items()):
    print(f"  {kind}: {count}")
  print(f"Sprites: ok={result.sprite_ok} failed={result.sprite_fail}")

  # Opcjonalny podział wygenerowanego PNML na pliki per-obiekt (--split).
  if split_dir is not None:
    logger.info("Rozpoczynam podział PNML do katalogu: %s", split_dir)
    split_ctx = split_module.build_split_context(
      tree_nodes=result.tree_nodes,
      action2_nodes_by_name=result.action2_nodes_by_name,
      action2_by_ref_id=result.action2_by_ref_id,
      switch_callback_names=result.switch_callback_names,
      object_new_names=result.object_new_names,
      switch_naming_diagnostics=result.switch_naming_diagnostics,
      house_graphics_data=result.house_graphics_data,
      conversion_tables=conversion_tables,
      size_config=size_overrides,
      sprite_index=result.sprite_index,
      sorted_sprites=result.sorted_sprites,
      label_sprite_map=result.label_sprite_map,
      industry_cargos=result.industry_cargos,
      name_to_industry=result.name_to_industry,
      production_callback_diagnostics=result.production_callback_diagnostics,
      node_chunks=result.node_chunks,
      suppressed_node_ids=result.suppressed_node_ids,
      line_numbers=line_numbers,
    )
    file_contents = split_module.generate_split_files(result.tree_nodes, split_ctx)
    file_contents = {path: normalize_empty_item_blocks(content) for path, content in file_contents.items()}
    all_pnml = split_module.generate_all_pnml(file_contents)
    if all_pnml:
      file_contents["all.pnml"] = normalize_empty_item_blocks(all_pnml)
    manifest_path = Path(split_dir) / ".grf2nml_split_manifest"
    previous_manifest: set[str] | None = None
    if manifest_path.exists():
      try:
        previous_manifest = set(manifest_path.read_text(encoding="utf-8").splitlines())
      except OSError:
        previous_manifest = None
    generated = split_module.write_split_output(split_dir, file_contents, previous_manifest=previous_manifest)
    try:
      manifest_path.write_text("\n".join(sorted(generated)) + "\n", encoding="utf-8")
    except OSError:
      pass
    logger.info(
      "Zapisano %d plików podziału w katalogu: %s",
      len(file_contents),
      split_dir,
    )


def convert(
  input_path: str,
  output_path: str,
  log_file: str | None = None,
  log_level: str = "INFO",
  cargotable: str | Path | CargoTable | Mapping[int, str] | None = None,
  cargo_table: str | Path | CargoTable | Mapping[int, str] | None = None,
  cargo_labels: CargoTable | Mapping[int, str] | None = None,
  railtyable_table: RailtypeTable | Mapping[int, str | bytes] | str | Path | None = None,
  size_config=None,
  split_dir: str | Path | None = None,
  line_numbers: bool = False,
  **kwargs: object,
) -> None:
  """Konwertuj plik źródłowy na NML.

  Args:
      input_path: Ścieżka do pliku wejściowego (wyjście dekompresora GRF).
      output_path: Ścieżka do pliku wyjściowego NML.
      log_file: Opcjonalna ścieżka do pliku logu diagnostycznego.
      log_level: Poziom szczegółowości dla pliku logu (DEBUG, INFO, WARNING).
      cargotable: Opcjonalna ścieżka do pliku cargotable lub gotowa tabela.
      cargo_table: Alias dla ``cargotable``.
      cargo_labels: Gotowa tabela cargo (CargoTable lub mapa indeks -> etykieta).
      railtyable_table: Opcjonalna tabela etykiet railtypes (RailtypeTable, mapa indeks -> etykieta, ścieżka).
      size_config: Opcjonalna ścieżka do pliku lub mapa {nazwa: rozmiar},
          nadpisująca tylko pole ``size`` zmiennych NML.
  """
  if "railtype_table" in kwargs:
    if railtyable_table is not None:
      raise TypeError("provide either railtyable_table or railtype_table, not both")
    railtyable_table = kwargs.pop("railtype_table")
  if kwargs:
    unexpected = next(iter(kwargs))
    raise TypeError(f"convert() got an unexpected keyword argument {unexpected!r}")

  size_overrides, cargo_table_obj, railtyable_table_obj = _prepare_conversion_inputs(
    log_file, log_level, cargotable, cargo_table, cargo_labels, railtyable_table, size_config
  )
  from .generator.action3_analysis import reset_action3_analysis_caches
  from .generator.sprite_action1 import reset_sprite_action1_caches
  from .generator.sprite_files import reset_sprite_caches

  reset_sprite_caches()
  reset_sprite_action1_caches()
  reset_action3_analysis_caches()
  reset_sort_purchase_list_state()
  result = _convert_impl(
    input_path,
    size_overrides,
    cargo_table_obj,
    railtyable_table_obj=railtyable_table_obj,
    line_numbers=line_numbers,
  )
  _finalize_outputs(
    output_path,
    result,
    split_dir,
    result.conversion_tables,
    size_overrides,
    line_numbers=line_numbers,
  )
