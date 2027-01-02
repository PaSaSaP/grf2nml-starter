"""Właściwy silnik generowania podziału wygenerowanego PNML."""

from __future__ import annotations

import ast
import logging
import os
import tempfile
from collections import defaultdict, deque
from dataclasses import dataclass, field
from pathlib import Path

from .generator import generate_node
from .generator.action3 import (
  HouseGraphicsConflictError,
  action3_dispatcher,
  build_house_master_block,
  normalize_feature_name,
  generate_action3_impl,
  iter_reference_edges,
  iter_reference_edges_with_calls,
  parse_eval,
  reference_targets_in_ast,
)
from .generator.inputs import Action3Inputs
from .generator.node_args import Action3Args, DefineMultipleArgs
from .generator.node_context import MutationContext, ResolutionContext
from .generator.references import (
  resolve_action2_name,
)
from .generator.sprite_action1 import (
  action1_counts,
  build_action1_set_index,
  generate_action1_set,
  is_vehicle_feature,
  parse_action1_set_ids,
  resolve_action1_set_ids,
)
from .parser import Node, NodeArguments
from .project_logging import get_logger
from .split_context import (
  SplitContext,
  SplitElement,
  owner_category,
  owner_prefix_for_feature,
)


logger = get_logger("split")


# ---------------------------------------------------------------------------
# Element model
# ---------------------------------------------------------------------------

# (SplitElement and SplitContext live in split_context.py)

# ---------------------------------------------------------------------------
# Owner helpers (imported from split_context)
# ---------------------------------------------------------------------------

# ---------------------------------------------------------------------------
# Building elements from tree_nodes
# ---------------------------------------------------------------------------


def build_elements(
  tree_nodes: list,
  house_graphics_data: tuple[
    dict[int, tuple[int, str]],
    dict[int, list[tuple[str, str]]],
    dict[int, str],
  ]
  | None,
) -> list[SplitElement]:
  """Buduje listę elementów ze węzłów drzewa.

  Dla FEAT_HOUSES Action3 tworzy jeden element per master (z scalonymi
  slave'ami). Dla pozostałych Action3 — jeden element per id. Dla pozostałych
  węzłów — jeden element per węzeł.
  """
  slave_map: dict[int, tuple[int, str]] = {}
  if house_graphics_data is not None:
    slave_map, _entries, _ = house_graphics_data

  elements: list[SplitElement] = []
  seen_element_ids: set[str] = set()

  def add(
    kind: str,
    node,
    sub_id: int | None = None,
    category: str | None = None,
    range_ids: tuple[int, ...] | None = None,
    action1_set_index: int | None = None,
  ) -> None:
    if node.name is not None:
      base_id = f"{kind}:{node.name}"
    else:
      base_id = f"{kind}:line{node.line}"
    eid = f"{base_id}:{sub_id}" if sub_id is not None else base_id
    if eid not in seen_element_ids:
      seen_element_ids.add(eid)
      elements.append(
        SplitElement(
          id=eid,
          kind=kind,
          node=node,
          sub_id=sub_id,
          category=category,
          range_ids=range_ids,
          action1_set_index=action1_set_index,
        )
      )

  for node in tree_nodes:
    kind = node.kind

    if kind == "Define":
      args = NodeArguments(node).normalized
      feat_feature = normalize_feature_name(args.get("feature", "UNKNOWN"))
      item_id = args.get("id")
      if isinstance(item_id, int) and not isinstance(item_id, bool):
        add(
          "define",
          node,
          sub_id=item_id,
          category=owner_prefix_for_feature(feat_feature),
        )
      continue

    if kind == "DefineMultiple":
      dm_args: DefineMultipleArgs = NodeArguments(node).normalized
      feat_feature = normalize_feature_name(dm_args.get("feature", "UNKNOWN"))
      item_id = dm_args.get("first_id")
      if not (isinstance(item_id, int) and not isinstance(item_id, bool)):
        continue
      count = dm_args.get("count")
      range_ids = None
      if isinstance(count, int) and not isinstance(count, bool) and count > 0:
        range_ids = tuple(range(item_id, item_id + count))
      add(
        "define",
        node,
        sub_id=item_id,
        category=owner_prefix_for_feature(feat_feature),
        range_ids=range_ids,
      )
      continue

    if kind == "Action3":
      a3_args: Action3Args = NodeArguments(node).normalized
      feat_feature = normalize_feature_name(a3_args.get("feature", "UNKNOWN"))
      ids = a3_args.get("ids", [])
      if not isinstance(ids, (list, tuple)):
        continue
      if feat_feature == "FEAT_HOUSES":
        masters: list[int] = []
        for item_id in ids:
          if not isinstance(item_id, int) or isinstance(item_id, bool):
            continue
          master_id, _ = slave_map.get(item_id, (item_id, None))
          if master_id not in masters:
            masters.append(master_id)
        for master_id in masters:
          add("house_graphics", node, sub_id=master_id, category="house")
      else:
        category = owner_prefix_for_feature(feat_feature)
        kind_name = (
          "industry"
          if feat_feature == "FEAT_INDUSTRIES"
          else "industry_tile"
          if feat_feature == "FEAT_INDUSTRYTILES"
          else "action3"
        )
        for item_id in ids:
          if not isinstance(item_id, int) or isinstance(item_id, bool):
            continue
          add(kind_name, node, sub_id=item_id, category=category)
      continue

    if kind in {"Switch", "RandomSwitch"}:
      add("switch", node)
      continue

    if kind in {"BasicSpriteLayout", "ExtendedSpriteLayout", "SpriteLayout", "GenericSpriteLayout"}:
      add("layout", node)
      continue

    if kind == "Action1":
      counts = action1_counts(node)
      raw_feature = NodeArguments(node).normalized.get("feature", "UNKNOWN")
      if (
        counts is not None
        and counts[0] > 1
        and is_vehicle_feature(raw_feature if isinstance(raw_feature, str) else None)
      ):
        for set_index, entry in enumerate(build_action1_set_index([node])):
          add(
            "action1",
            node,
            sub_id=entry.set_id,
            action1_set_index=set_index,
          )
      else:
        add("action1", node)
      continue

    if kind == "ReplaceOldSprites":
      add("replace", node)
      continue

    if kind == "IndustryProductionCallback":
      add("produce", node)
      continue

    if kind == "Comment":
      add("comment", node)
      continue

    if kind in {"SetDescription", "ComputeParameters"}:
      add("global", node)
      continue

    add("global", node)

  return elements


# ---------------------------------------------------------------------------
# Dependency computation
# ---------------------------------------------------------------------------

_LAYOUT_KINDS = frozenset({"BasicSpriteLayout", "ExtendedSpriteLayout", "SpriteLayout", "GenericSpriteLayout"})

# Element kinds whose generated chunk does not depend on ``declare_items``
# and can therefore be reused directly from the standard generation pass.
_REUSABLE_KINDS = frozenset({"switch", "layout", "action1", "replace", "produce", "comment", "global"})


def _resolve_action2_or_layout_name(
  value: ast.AST,
  nodes_by_name: dict[str, object],
  action2_by_ref_id: dict[int, list[str]],
) -> str | None:
  """Resolve a name reference to an action2 node or a layout node."""
  target = resolve_action2_name(value, nodes_by_name, action2_by_ref_id)
  if target is not None:
    return target
  if isinstance(value, ast.Name):
    target_node = nodes_by_name.get(value.id)
    if target_node is not None and target_node.kind in _LAYOUT_KINDS:
      return value.id
  return None


def _action3_deps(
  node,
  nodes_by_name: dict[str, Node],
  action2_by_ref_id: dict[int, list[str]],
  object_new_names: dict[str, str] | None,
) -> set[str]:
  """Zwraca nazwy węzłów od których zależy Action3 (cele callbacków)."""
  deps: set[str] = set(
    iter_reference_edges(
      node,
      nodes_by_name,
      action2_by_ref_id,
      include_code=False,
    )
  )
  args = NodeArguments(node).normalized
  feat_feature = normalize_feature_name(args.get("feature", "UNKNOWN"))
  dispatcher = action3_dispatcher(node, feat_feature, nodes_by_name)

  if dispatcher is None:
    default_node = NodeArguments(node).raw.get("default")
    if default_node is not None:
      target = _resolve_action2_or_layout_name(default_node, nodes_by_name, action2_by_ref_id)
      if target is not None:
        deps.add(target)
    return deps

  _dispatcher_name, callback_ranges, dispatcher_default = dispatcher
  deps.add(_dispatcher_name)
  for _key_node, target_node in callback_ranges:
    target = _resolve_action2_or_layout_name(target_node, nodes_by_name, action2_by_ref_id)
    if target is not None:
      deps.add(target)
  if dispatcher_default is not None:
    target = _resolve_action2_or_layout_name(dispatcher_default, nodes_by_name, action2_by_ref_id)
    if target is not None:
      deps.add(target)
  return deps


def _house_graphics_deps(
  element: SplitElement,
  ctx: SplitContext,
  house_entries: dict[int, list[tuple[str, str]]],
  resolve_to_element_ids,
) -> set[str]:
  """Zależności elementu house_graphics: wpisy graphics + cele Action3."""
  deps: set[str] = set()
  master_id = element.sub_id
  if master_id is None:
    return deps
  for key, target in house_entries.get(master_id, []):
    if key == "__comment__":
      continue
    target_name = target.rstrip(";").strip()
    if target_name.startswith("// TODO:"):
      continue
    deps.update(resolve_to_element_ids(target_name))
  # Also include slave tile targets: slave defaults merged into the master
  # graphics block reference switches that must be tracked as dependencies
  # (and receive proper house context) for correct split file assignment.
  if ctx.house_graphics_data is not None:
    slave_map, _, _ = ctx.house_graphics_data
    for slave_id, (slave_master, slot) in slave_map.items():
      if slave_master != master_id:
        continue
      if slot not in {"graphics_west", "graphics_east", "graphics_south"}:
        continue
      for key, target in house_entries.get(slave_id, []):
        if key == "__comment__":
          continue
        target_name = target.rstrip(";").strip()
        if target_name.startswith("// TODO:"):
          continue
        deps.update(resolve_to_element_ids(target_name))
  target_names = _action3_deps(
    element.node,
    ctx.nodes_by_name,
    ctx.action2_by_ref_id,
    ctx.object_new_names,
  )
  for name in target_names:
    deps.update(resolve_to_element_ids(name))
  return deps


def _action1_following_deps(
  element: SplitElement,
  ctx: SplitContext,
  elements: list[SplitElement],
  resolve_to_element_ids,
) -> set[str]:
  """Zależności Action1: kolejne węzły ImageFile/FileSprite bezpośrednio po nim."""
  deps: set[str] = set()
  node = element.node
  node_index = next((i for i, c in enumerate(ctx.all_nodes) if c is node), None)
  if node_index is None:
    return deps
  for candidate in ctx.all_nodes[node_index + 1 :]:
    if candidate.kind == "Comment":
      continue
    if candidate.kind not in {"ImageFile", "FileSprite"}:
      break
    for elem in elements:
      if elem.node is candidate:
        deps.add(elem.id)
        break
  return deps


def _action3_style_deps(
  element: SplitElement,
  ctx: SplitContext,
  resolve_to_element_ids,
) -> set[str]:
  """Zależności Action3/industry/industry_tile: cele callbacków z dispatchera."""
  deps: set[str] = set()
  target_names = _action3_deps(
    element.node,
    ctx.nodes_by_name,
    ctx.action2_by_ref_id,
    ctx.object_new_names,
  )
  for name in target_names:
    deps.update(resolve_to_element_ids(name))
  return deps


def _reference_edge_deps(
  element: SplitElement,
  ctx: SplitContext,
  nodes_by_ref_id: dict[int, list[str]],
  resolve_to_element_ids,
  node_index_by_id: dict[int, int],
) -> set[str]:
  """Zależności switch/layout: cele z iteracji krawędzi referencji."""
  deps: set[str] = set()
  node_index = node_index_by_id.get(id(element.node))
  if node_index is None:
    targets = iter_reference_edges(element.node, ctx.nodes_by_name, nodes_by_ref_id, include_code=True)
  else:
    targets = iter_reference_edges_with_calls(
      element.node, ctx.nodes_by_name, nodes_by_ref_id, ctx.all_nodes, node_index
    )
  for target_name in targets:
    if target_name is None:
      continue
    deps.update(resolve_to_element_ids(target_name))
  return deps


def _sprite_ref_to_action1_deps(
  element: SplitElement,
  ctx: SplitContext,
  elements: list[SplitElement],
  nodes_by_ref_id: dict[int, list[str]],
  resolve_to_element_ids,
) -> set[str]:
  """Zależności layoutu: SpriteRef(id=N, is_global=False) → Action1 pokrywający N."""
  deps: set[str] = set()
  node = element.node
  args = NodeArguments(node).normalized
  feat_feature = normalize_feature_name(args.get("feature", "UNKNOWN"))
  feature_str = feat_feature if feat_feature != "UNKNOWN" else None
  for sprite_field in ("ground", "terrain", "building", "buildings", "childsprite"):
    sprite_value = args.get(sprite_field)
    if sprite_value is None:
      continue
    if isinstance(sprite_value, str):
      sprite_value = parse_eval(sprite_value)
    elif isinstance(sprite_value, (dict, list)):
      sprite_value = parse_eval(repr(sprite_value))
    if sprite_value is None:
      continue
    # Normalizacja: buildings to lista słowników; pozostałe pojedyncze wartości.
    sprite_items = list(sprite_value.elts) if isinstance(sprite_value, ast.List) else [sprite_value]
    for sprite_item in sprite_items:
      # Wyciągnij wartość pola 'sprite' jeśli element to słownik.
      sprite_val = sprite_item
      if isinstance(sprite_item, ast.Dict):
        for key_node, value_node in zip(sprite_item.keys, sprite_item.values):
          if isinstance(key_node, ast.Constant) and key_node.value == "sprite":
            sprite_val = value_node
            break
      # Nazwane referencje (np. house_11_sprites(0))
      for target_name in reference_targets_in_ast(sprite_item, ctx.nodes_by_name, nodes_by_ref_id):
        deps.update(resolve_to_element_ids(target_name))
      # SpriteRef(id=N, is_global=False) -> Action1
      refs_to_resolve: list[ast.AST] = []
      if isinstance(sprite_val, ast.Dict):
        refs_to_resolve.extend(sprite_val.values)
      else:
        refs_to_resolve.append(sprite_val)
      for ref_node in refs_to_resolve:
        if not (
          isinstance(ref_node, ast.Call) and isinstance(ref_node.func, ast.Name) and ref_node.func.id == "SpriteRef"
        ):
          continue
        fields = {kw.arg: kw.value for kw in ref_node.keywords if kw.arg is not None}
        id_node = fields.get("id")
        is_global_node = fields.get("is_global")
        if not (isinstance(is_global_node, ast.Constant) and type(is_global_node.value) is bool):
          continue
        if is_global_node.value:
          continue
        sprite_id = None
        if isinstance(id_node, ast.Constant) and isinstance(id_node.value, int):
          sprite_id = id_node.value
        if sprite_id is None:
          continue
        # Znajdź Action1 pasujący do feature i zakresu setów
        layout_line = node.line
        best_action1 = None
        best_line = -1
        for candidate in ctx.all_nodes:
          if candidate.kind != "Action1":
            continue
          try:
            c_args = NodeArguments(candidate).normalized
            c_feature = normalize_feature_name(c_args.get("feature", "UNKNOWN"))
          except RuntimeError:
            logger.debug("Skipping Action1 candidate with invalid arguments", exc_info=True)
            continue
          if candidate.line >= layout_line:
            continue
          c_args = NodeArguments(candidate).normalized
          c_feature = normalize_feature_name(c_args.get("feature", "UNKNOWN"))
          if feature_str is not None and c_feature != feature_str:
            continue
          counts = action1_counts(candidate)
          if counts is None:
            continue
          set_count, _sprite_count = counts
          first_set_node = c_args.get("first_set")
          if (
            first_set_node is None
            or first_set_node == "None"
            or (isinstance(first_set_node, ast.Constant) and first_set_node.value is None)
          ):
            first_set = 0
          else:
            try:
              first_set = int(ast.literal_eval(ast.unparse(first_set_node)))
            except (ValueError, SyntaxError, TypeError, RecursionError, MemoryError):
              first_set = None
          if first_set is None:
            continue
          if first_set <= sprite_id < first_set + set_count and candidate.line > best_line:
            best_line = candidate.line
            best_action1 = candidate
        if best_action1 is not None:
          if best_action1.name:
            deps.update(resolve_to_element_ids(best_action1.name))
          else:
            for elem in elements:
              if elem.node is best_action1:
                deps.add(elem.id)
  return deps


def _generic_spritegroup_action1_deps(
  element: SplitElement,
  ctx: SplitContext,
  action1_element_ids: dict[tuple[int, int | None], str],
) -> set[str]:
  """Map GenericSpriteLayout ent1/ent2 sets to their preceding Action1 nodes."""
  node = element.node
  args = NodeArguments(node).normalized
  feat_feature = args.get("feature")
  if not isinstance(feat_feature, str) or not is_vehicle_feature(feat_feature):
    return set()

  ent1 = parse_action1_set_ids(args.get("ent1"))
  ent2 = parse_action1_set_ids(args.get("ent2"))
  if ent1 is None or ent2 is None:
    return set()

  node_index = next((i for i, candidate in enumerate(ctx.all_nodes) if candidate is node), None)
  if node_index is None:
    return set()

  entries = build_action1_set_index(ctx.all_nodes, before_index=node_index)
  dependencies: set[str] = set()
  for set_ids in (ent1, ent2):
    names, error = resolve_action1_set_ids(set_ids, feat_feature, entries)
    if error is not None or names is None:
      return set()
    for set_id, name in zip(set_ids, names):
      matching = [entry for entry in entries if entry.feat_feature == feat_feature and entry.set_id == set_id]
      if not matching:
        return set()
      entry = max(matching, key=lambda candidate: candidate.line)
      if entry.spriteset_name != name:
        return set()
      element_id = action1_element_ids.get((id(entry.node), entry.set_id))
      if element_id is None:
        element_id = action1_element_ids.get((id(entry.node), None))
      if element_id is not None:
        dependencies.add(element_id)
  return dependencies


def build_element_id_index(
  elements: list[SplitElement],
) -> dict[str, list]:
  """Map: nazwa węzła -> id elementów generowanych przez ten węzeł."""
  index: dict[str, list] = defaultdict(list)
  for element in elements:
    key = element.node.name if element.node.name is not None else element.id
    index[key].append(element.id)
  return index


def compute_dependencies(
  elements: list[SplitElement],
  ctx: SplitContext,
) -> None:
  """Uzupełnia pole ``deps`` każdego elementu na podstawie struktury pośredniej."""
  node_name_to_element_ids = build_element_id_index(elements)

  def resolve_to_element_ids(target_name: str) -> list:
    return node_name_to_element_ids.get(target_name, [])

  house_entries: dict[int, list[tuple[str, str]]] = {}
  if ctx.house_graphics_data is not None:
    _, house_entries, _ = ctx.house_graphics_data

  nodes_by_ref_id = ctx.action2_by_ref_id
  action1_element_ids = {
    (id(element.node), element.sub_id): element.id
    for element in elements
    if element.kind == "action1"
  }
  node_index_by_id = {id(node): index for index, node in enumerate(ctx.all_nodes)}

  for element in elements:
    kind = element.kind

    if kind == "house_graphics":
      element.deps = _house_graphics_deps(element, ctx, house_entries, resolve_to_element_ids)
      continue

    if kind == "action1":
      element.deps = _action1_following_deps(element, ctx, elements, resolve_to_element_ids)
      continue

    deps: set = set()
    if kind in {"action3", "industry", "industry_tile"}:
      deps |= _action3_style_deps(element, ctx, resolve_to_element_ids)
    elif kind in {"switch", "layout"}:
      deps |= _reference_edge_deps(element, ctx, nodes_by_ref_id, resolve_to_element_ids, node_index_by_id)
      if kind == "layout":
        deps |= _sprite_ref_to_action1_deps(element, ctx, elements, nodes_by_ref_id, resolve_to_element_ids)
        if element.node.kind == "GenericSpriteLayout":
          deps |= _generic_spritegroup_action1_deps(element, ctx, action1_element_ids)

    element.deps = deps


# ---------------------------------------------------------------------------
# Owner assignment and propagation
# ---------------------------------------------------------------------------


def _build_range_owners(elements: list[SplitElement]) -> dict[tuple[str, int], str]:
  """Map (feature, id) -> owner for every id in a TRAIN DefineMultiple range."""
  range_owners: dict[tuple[str, int], str] = {}
  for element in elements:
    if element.kind != "define" or element.range_ids is None or element.category != "train":
      continue
    feat_feature = normalize_feature_name(NodeArguments(element.node).normalized.get("feature", "UNKNOWN"))
    if feat_feature != "FEAT_TRAINS":
      continue
    owner = f"{element.category}_{element.range_ids[0]}"
    for item_id in element.range_ids:
      range_owners[(feat_feature, item_id)] = owner
  return range_owners


def assign_initial_owners(elements: list[SplitElement]) -> None:
  """Nadaje początkowe właścicieli elementom głównym (defines, action3)."""
  range_owners = _build_range_owners(elements)
  for element in elements:
    if element.sub_id is None or element.category is None:
      continue
    if element.category == "train":
      feat_feature = normalize_feature_name(NodeArguments(element.node).normalized.get("feature", "UNKNOWN"))
      owner = range_owners.get((feat_feature, element.sub_id))
      if owner is None:
        owner = f"train_{element.sub_id}"
    else:
      owner = f"{element.category}_{element.sub_id}"
    element.owners.add(owner)


def propagate_owners(elements: list[SplitElement]) -> None:
  """Propaguje właścicieli wstecz przez graf zależności (BFS, cycle-safe)."""
  by_id: dict[str, SplitElement] = {e.id: e for e in elements}
  queue: deque = deque()
  for element in elements:
    if element.owners:
      queue.append(element.id)

  propagated_owners: dict[str, set[str]] = defaultdict(set)
  while queue:
    current_id = queue.popleft()
    current = by_id.get(current_id)
    if current is None:
      continue
    new_owners = current.owners - propagated_owners[current_id]
    if not new_owners:
      continue
    propagated_owners[current_id].update(new_owners)
    for dep_id in current.deps:
      dep = by_id.get(dep_id)
      if dep is None:
        continue
      before = len(dep.owners)
      dep.owners |= new_owners
      if len(dep.owners) > before:
        queue.append(dep_id)


# ---------------------------------------------------------------------------
# File classification
# ---------------------------------------------------------------------------


def _shared_train_group_numbers(elements: list[SplitElement]) -> dict[frozenset[str], int]:
  owner_groups = {
    frozenset(element.owners)
    for element in elements
    if len(element.owners) > 1 and all(owner_category(owner) == "train" for owner in element.owners)
  }
  return {
    owners: group_number
    for group_number, owners in enumerate(sorted(owner_groups, key=lambda group: tuple(sorted(group))), start=1)
  }


def file_for_owners(
  owners: set[str],
  shared_train_groups: dict[frozenset[str], int] | None = None,
) -> str:
  """Zwraca nazwę pliku docelowego dla zbioru właścicieli."""
  if not owners:
    return "shared.pnml"
  if len(owners) == 1:
    return f"{next(iter(owners))}.pnml"
  categories = {owner_category(o) for o in owners}
  categories.discard(None)
  if len(categories) == 1:
    category = next(iter(categories))
    if category == "train" and shared_train_groups is not None:
      group_number = shared_train_groups.get(frozenset(owners))
      if group_number is not None:
        return f"shared_group_train_{group_number}.pnml"
    return f"shared_{category}.pnml"
  return "shared.pnml"


_CONTEXTUAL_INSTRUCTION_KINDS = frozenset(
  {
    "ErrorMessage",
    "RealRemapSprite",
    "SetProperties",
    "If",
    "Label",
    "ReplaceOldSprites",
    "ComputeParameters",
    "SetDescription",
  }
)
_SEQUENCE_CONTEXT_TRANSPARENT_KINDS = frozenset(
  {"Comment", "DefineStrings", "FileSprite", "ImageFile", "ModifySprites", "SpriteSet"}
)


def classify_to_files(elements: list[SplitElement]) -> dict[str, list[SplitElement]]:
  """Assign files by owners and keep sequential instructions with prior content."""
  file_assignments: dict[str, list[SplitElement]] = defaultdict(list)
  shared_train_groups = _shared_train_group_numbers(elements)
  last_regular_file: str | None = None
  for element in elements:
    owner_file = file_for_owners(element.owners, shared_train_groups)
    if element.node.kind in _CONTEXTUAL_INSTRUCTION_KINDS and last_regular_file is not None:
      target_file = last_regular_file
    else:
      target_file = owner_file
      if (
        element.node.kind not in _CONTEXTUAL_INSTRUCTION_KINDS
        and element.node.kind not in _SEQUENCE_CONTEXT_TRANSPARENT_KINDS
      ):
        last_regular_file = target_file
    file_assignments[target_file].append(element)
  return dict(file_assignments)


# ---------------------------------------------------------------------------
# Per-file generation
# ---------------------------------------------------------------------------


def topological_sort(
  elements: list[SplitElement],
  by_id: dict[str, SplitElement],
  node_order: dict[int, int],
) -> list[SplitElement]:
  """Sortuje elementy topologicznie (zależności przed zależnymi).

  Cyki są łamane przez pominięcie już w-trakcie-przetwarzania węzłów.
  Kolejność secondaire: oryginalny indeks węzła w drzewie.
  """
  result: list[SplitElement] = []
  visited: set = set()
  visiting: set = set()

  def visit(element: SplitElement) -> None:
    if element.id in visited:
      return
    if element.id in visiting:
      return
    visiting.add(element.id)
    for dep_id in element.deps:
      dep = by_id.get(dep_id)
      if dep is not None:
        visit(dep)
    visiting.discard(element.id)
    visited.add(element.id)
    result.append(element)

  for element in sorted(elements, key=lambda e: (node_order.get(id(e.node), 0), e.id)):
    visit(element)

  return result


def generate_element_content(
  element: SplitElement,
  ctx: SplitContext,
  declared_items: set,
) -> str:
  """Generuje NML dla jednego elementu."""
  node = element.node
  kind = element.kind
  all_nodes = ctx.all_nodes

  if kind == "action1" and element.action1_set_index is not None:
    return generate_action1_set(node, all_nodes, element.action1_set_index)

  # Reutilizuj wygenerowany wcześniej fragment, jeśli nie zależy on od
  # declare_items i mapa fragmentów jest dostępna.
  if kind in _REUSABLE_KINDS and ctx.node_chunks is not None and id(node) in ctx.node_chunks:
    return ctx.node_chunks[id(node)]

  if kind == "define":
    return generate_node(
      node,
      all_nodes,
      declared_items=declared_items,
      cargo_labels=ctx.cargo_labels,
      conversion_tables=ctx.conversion_tables,
      action2_nodes_by_name=ctx.action2_nodes_by_name,
      action2_by_ref_id=ctx.action2_by_ref_id,
      size_config=ctx.size_config,
      switch_callback_names=ctx.switch_callback_names,
      object_new_names=ctx.object_new_names,
      switch_naming_diagnostics=ctx.switch_naming_diagnostics,
      sprite_index=ctx.sprite_index,
      sorted_sprites=ctx.sorted_sprites,
      label_sprite_map=ctx.label_sprite_map,
      industry_cargos=ctx.industry_cargos,
      name_to_industry=ctx.name_to_industry,
      production_callback_diagnostics=ctx.production_callback_diagnostics,
      house_graphics_data=ctx.house_graphics_data,
      house_graphics_emitted=set(),
    )

  if kind == "house_graphics":
    master_id = element.sub_id
    if master_id is None:
      return ""
    slave_map, entries, master_sizes = (
      ctx.house_graphics_data if ctx.house_graphics_data is not None else ({}, {}, None)
    )
    try:
      result = build_house_master_block(
        master_id,
        entries,
        slave_map,
        declared_items,
        master_sizes=master_sizes,
        mark_declared=True,
      )
      return result or ""
    except HouseGraphicsConflictError:
      logger.warning(
        "House graphics conflict for house %d during split generation",
        master_id,
      )
      return ""

  if kind in {"action3", "industry", "industry_tile"}:
    resolution = ResolutionContext(
      action2_nodes_by_name=ctx.action2_nodes_by_name,
      action2_by_ref_id=ctx.action2_by_ref_id,
      object_new_names=ctx.object_new_names,
    )
    mutation = MutationContext(
      house_graphics_data=ctx.house_graphics_data,
      house_graphics_emitted=set(),
    )
    inputs = Action3Inputs(
      node=node,
      all_nodes=all_nodes,
      declared_items=declared_items,
      resolution=resolution,
      mutation=mutation,
      only_item_id=element.sub_id,
      cargo_labels=ctx.cargo_labels,
      conversion_tables=ctx.conversion_tables,
    )
    return generate_action3_impl(inputs)

  return generate_node(
    node,
    all_nodes,
    declared_items=declared_items,
    cargo_labels=ctx.cargo_labels,
    conversion_tables=ctx.conversion_tables,
    action2_nodes_by_name=ctx.action2_nodes_by_name,
    action2_by_ref_id=ctx.action2_by_ref_id,
    size_config=ctx.size_config,
    switch_callback_names=ctx.switch_callback_names,
    object_new_names=ctx.object_new_names,
    switch_naming_diagnostics=ctx.switch_naming_diagnostics,
    sprite_index=ctx.sprite_index,
    sorted_sprites=ctx.sorted_sprites,
    label_sprite_map=ctx.label_sprite_map,
    industry_cargos=ctx.industry_cargos,
    name_to_industry=ctx.name_to_industry,
    production_callback_diagnostics=ctx.production_callback_diagnostics,
    house_graphics_data=ctx.house_graphics_data,
    house_graphics_emitted=set(),
  )


def generate_file_content(
  elements: list[SplitElement],
  ctx: SplitContext,
) -> str:
  """Generuje pełną zawartość jednego pliku PNML dla listy elementów."""
  if not elements:
    return ""

  by_id: dict[str, SplitElement] = {e.id: e for e in elements}
  node_order: dict[int, int] = {id(node): i for i, node in enumerate(ctx.all_nodes)}

  ordered = topological_sort(elements, by_id, node_order)

  declared_items: set = set()
  chunks: list = []
  for element in ordered:
    chunk = generate_element_content(element, ctx, declared_items)
    if chunk:
      if element.node.kind in _CONTEXTUAL_INSTRUCTION_KINDS:
        chunk = f"/// TODO: verify that instruction {element.node.kind}\n{chunk}"
      if ctx.line_numbers and element.node.line:
        chunk = f"/// line: {element.node.line}\n{chunk}"
      chunks.append(chunk)

  if not chunks:
    return ""

  return "\n".join(chunks) + "\n"


# ---------------------------------------------------------------------------
# all.pnml
# ---------------------------------------------------------------------------

_FILE_ORDER = [
  "shared.pnml",
  "shared_house.pnml",
  "shared_industry.pnml",
  "shared_industry_tile.pnml",
  "shared_train.pnml",
]
_SHARED_TRAIN_FILE_PREFIX = "shared_group_train_"


def _shared_train_file_sort_key(filename: str) -> int:
  return int(filename.removeprefix(_SHARED_TRAIN_FILE_PREFIX).removesuffix(".pnml"))


def object_file_sort_key(filename: str) -> tuple[int, int, str]:
  """Klucz sortowania dla plików obiektowych (deterministyczny)."""
  name = filename.removesuffix(".pnml")
  if name.startswith("house_"):
    prefix_order = 0
    rest = name[len("house_") :]
  elif name.startswith("industry_tile_"):
    prefix_order = 2
    rest = name[len("industry_tile_") :]
  elif name.startswith("industry_"):
    prefix_order = 1
    rest = name[len("industry_") :]
  elif name.startswith("train_"):
    prefix_order = 3
    rest = name[len("train_") :]
  else:
    prefix_order = 3
    rest = name
  try:
    numeric = int(rest)
  except ValueError:
    numeric = 0
  return (prefix_order, numeric, filename)


def generate_all_pnml(file_contents: dict[str, str]) -> str:
  """Generuje zawartość all.pnml z include'ami we właściwej kolejności."""
  lines: list = []

  lines.extend(f'#include "{fname}"' for fname in _FILE_ORDER if fname in file_contents)
  shared_train_files = sorted(
    (
      filename
      for filename in file_contents
      if filename.startswith(_SHARED_TRAIN_FILE_PREFIX) and filename.endswith(".pnml")
    ),
    key=_shared_train_file_sort_key,
  )
  lines.extend(f'#include "{fname}"' for fname in shared_train_files)

  object_files = sorted(
    (filename for filename in file_contents if filename not in _FILE_ORDER and filename not in shared_train_files),
    key=object_file_sort_key,
  )
  lines.extend(f'#include "{fname}"' for fname in object_files)

  if not lines:
    return ""

  return "\n".join(lines) + "\n"


# ---------------------------------------------------------------------------
# Writing
# ---------------------------------------------------------------------------


def _write_file_atomic(path: Path, content: str) -> None:
  """Zapisuje plik atomowo (tymczasowy + podmiana)."""
  path.parent.mkdir(parents=True, exist_ok=True)
  fd, tmp_path = tempfile.mkstemp(dir=str(path.parent), prefix=".grf2nml_split_", suffix=".tmp")
  try:
    with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
      handle.write(content)
    os.replace(tmp_path, path)
  except BaseException:
    try:
      os.unlink(tmp_path)
    except OSError:
      pass
    raise


def write_split_output(
  split_dir: str | Path,
  file_contents: dict[str, str],
  previous_manifest: set | None = None,
) -> set:
  """Zapisuje pliki podziału i zwraca zbiór wygenerowanych nazw plików."""
  split_path = Path(split_dir)
  split_path.mkdir(parents=True, exist_ok=True)

  generated: set = set()

  for fname, content in file_contents.items():
    target = split_path / fname
    _write_file_atomic(target, content)
    generated.add(fname)

  if previous_manifest is not None:
    for fname in previous_manifest:
      if fname not in generated:
        stale = split_path / fname
        if stale.exists():
          stale.unlink()

  return generated


# ---------------------------------------------------------------------------
# Top-level split entry point
# ---------------------------------------------------------------------------


def generate_split_files(
  tree_nodes: list,
  ctx: SplitContext,
) -> dict[str, str]:
  """Główny punkt wejścia podziału.

  Zwraca mapę nazwa_pliku -> zawartość NML. Nie zapisuje na dysk.
  """
  house_graphics_data = ctx.house_graphics_data

  # 1. Buduj elementy
  elements = build_elements(tree_nodes, house_graphics_data)
  if ctx.suppressed_node_ids:
    elements = [element for element in elements if id(element.node) not in ctx.suppressed_node_ids]

  # 2. Oblicz zależności
  compute_dependencies(elements, ctx)

  # 3. Przypisz początkowych właścicieli
  assign_initial_owners(elements)

  # 4. Propaguj właścicieli przez graf
  propagate_owners(elements)

  # 5. Klasyfikuj do plików
  file_assignments = classify_to_files(elements)

  # 6. Generuj zawartość każdego pliku
  file_contents: dict[str, str] = {}
  for fname, file_elements in file_assignments.items():
    content = generate_file_content(file_elements, ctx)
    file_contents[fname] = content

  return file_contents
