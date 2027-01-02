"""Przygotowanie i assembly kontekstu dla podziału wygenerowanego PNML."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from .generator.references import build_reference_maps

if TYPE_CHECKING:
  from ..parser import Node
  from .generator.callback_resolver import SwitchCallbackContext


@dataclass
class SplitElement:
  """Jeden wygenerowany element z metadanymi potrzebnymi do podziału."""

  id: str
  kind: str
  node: Node
  sub_id: int | None = None
  deps: set[str] = field(default_factory=set)
  owners: set[str] = field(default_factory=set)
  category: str | None = None  # "house" | "industry" | "industry_tile" | "train" | None
  range_ids: tuple[int, ...] | None = None  # full id range for DefineMultiple
  action1_set_index: int | None = None  # for split Action1 spritesets


@dataclass
class SplitContext:
  """Wszystkie konteksty potrzebne do generacji per-plik."""

  all_nodes: list[Node]
  nodes_by_name: dict[str, Node]
  action2_nodes_by_name: dict[str, Node]
  action2_by_ref_id: dict[int, list[str]]
  switch_callback_names: dict[str, SwitchCallbackContext] | None = None
  object_new_names: dict[str, str] | None = None
  switch_naming_diagnostics: dict[str, str] | None = None
  house_graphics_data: (
    tuple[
      dict[int, tuple[int, str]],
      dict[int, list[tuple[str, str]]],
      dict[int, str],
    ]
    | None
  ) = None
  cargo_labels: object = None
  conversion_tables: object = None
  size_config: object = None
  sprite_index: dict[int, int] | None = None
  sorted_sprites: list[int] | None = None
  label_sprite_map: dict[int, int] | None = None
  industry_cargos: dict[int, dict] | None = None
  name_to_industry: dict[str, int] | None = None
  production_callback_diagnostics: dict | None = None
  node_chunks: dict[int, str] | None = None
  suppressed_node_ids: set[int] | None = None
  line_numbers: bool = False


# ---------------------------------------------------------------------------
# Owner helpers
# ---------------------------------------------------------------------------


def house_owner(master_id: int) -> str:
  return f"house_{master_id}"


def industry_owner(industry_id: int) -> str:
  return f"industry_{industry_id}"


def industry_tile_owner(tile_id: int) -> str:
  return f"industry_tile_{tile_id}"


def train_owner(train_id: int) -> str:
  return f"train_{train_id}"


FEATURE_OWNER_PREFIXES = {
  "FEAT_HOUSES": "house",
  "FEAT_INDUSTRIES": "industry",
  "FEAT_INDUSTRYTILES": "industry_tile",
  "FEAT_TRAINS": "train",
}


def owner_prefix_for_feature(feat_feature: str) -> str | None:
  """Return the split file prefix for a normalized feature, if owned."""
  return FEATURE_OWNER_PREFIXES.get(feat_feature)


def owner_category(owner: str) -> str | None:
  if owner.startswith("house_"):
    return "house"
  if owner.startswith("industry_tile_"):
    return "industry_tile"
  if owner.startswith("industry_"):
    return "industry"
  if owner.startswith("train_"):
    return "train"
  return None


# ---------------------------------------------------------------------------
# Context assembly
# ---------------------------------------------------------------------------


def build_split_context(
  tree_nodes: list[Node],
  action2_nodes_by_name: dict[str, Node],
  action2_by_ref_id: dict[int, list[str]],
  switch_callback_names: dict[str, SwitchCallbackContext] | None = None,
  object_new_names: dict[str, str] | None = None,
  switch_naming_diagnostics: dict[str, str] | None = None,
  house_graphics_data: tuple[
    dict[int, tuple[int, str]],
    dict[int, list[tuple[str, str]]],
    dict[int, str],
  ]
  | None = None,
  cargo_labels: object = None,
  conversion_tables: object = None,
  size_config: object = None,
  sprite_index: dict[int, int] | None = None,
  sorted_sprites: list[int] | None = None,
  label_sprite_map: dict[int, int] | None = None,
  industry_cargos: dict[int, dict] | None = None,
  name_to_industry: dict[str, int] | None = None,
  production_callback_diagnostics: dict | None = None,
  node_chunks: dict[int, str] | None = None,
  suppressed_node_ids: set[int] | None = None,
  line_numbers: bool = False,
) -> SplitContext:
  """Buduje SplitContext z danych wyjściowych standardowego generatora."""
  reference_nodes_by_name, _ = build_reference_maps(tree_nodes)
  if conversion_tables is not None and cargo_labels is None:
    cargo_labels = getattr(conversion_tables, "cargotable", None)
  return SplitContext(
    all_nodes=tree_nodes,
    nodes_by_name=reference_nodes_by_name,
    action2_nodes_by_name=action2_nodes_by_name,
    action2_by_ref_id=action2_by_ref_id,
    switch_callback_names=switch_callback_names,
    object_new_names=object_new_names,
    switch_naming_diagnostics=switch_naming_diagnostics,
    house_graphics_data=house_graphics_data,
    cargo_labels=cargo_labels,
    conversion_tables=conversion_tables,
    size_config=size_config,
    sprite_index=sprite_index,
    sorted_sprites=sorted_sprites,
    label_sprite_map=label_sprite_map,
    industry_cargos=industry_cargos,
    name_to_industry=name_to_industry,
    production_callback_diagnostics=production_callback_diagnostics,
    node_chunks=node_chunks,
    suppressed_node_ids=suppressed_node_ids,
    line_numbers=line_numbers,
  )
