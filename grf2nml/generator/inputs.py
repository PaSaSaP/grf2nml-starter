"""Wyspecjalizowane obiekty wejściowe dla generatorów Action3 i Switch.

Grupują spójne, powtarzalne zestawy parametrów, wykorzystując
istniejące konteksty z Etapu 9B (ResolutionContext, MutationContext).
Nie duplikują danych — przechowują referencje do kontekstów.
"""

from dataclasses import dataclass
from typing import Any

from .node_context import MutationContext, ResolutionContext
from ..parser import Node
from ..label_tables import ConversionTables


@dataclass
class Action3Inputs:
  """Grupa wejściowa dla generate_action3.

  Łączy node, all_nodes i declared_items z istniejącymi kontekstami
  ResolutionContext i MutationContext.
  """

  node: Node
  all_nodes: list[Node]
  declared_items: set[tuple[str, str]] | None = None
  resolution: ResolutionContext | None = None
  mutation: MutationContext | None = None
  only_item_id: int | None = None
  cargo_labels: Any = None
  conversion_tables: Any = None


@dataclass
class SwitchInputs:
  """Grupa wejściowa dla generate_switch.

  Łączy node, cargo_labels i size_config z istniejącym
  ResolutionContext z Etapu 9B.
  """

  node: Node
  cargo_labels: Any = None
  conversion_tables: ConversionTables | None = None
  resolution: ResolutionContext | None = None
  size_config: Any = None
  callback_variable_contexts: dict[str, str] | None = None
  callback_names: frozenset[str] | None = None
  acceptance_cargo_ids: list[int] | None = None
  production_cargo_ids: list[int] | None = None
  modify_sprites: list[dict[str, int]] | None = None
  all_nodes: list[Node] | None = None
  node_index: int | None = None
