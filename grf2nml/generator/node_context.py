"""Konteksty budowania węzłów NML.

Małe, wyspecjalizowane konteksty grupujące parametry generate_node()
według obszaru odpowiedzialności. Każdy kontekst reprezentuje
konkretny rezultat lub pojęcie domenowe, nie ogólny kontener.
"""

from dataclasses import dataclass, field
from typing import Any

from ..label_tables import ConversionTables
from .callback_resolver import SwitchCallbackContext


@dataclass
class ResolutionContext:
  """Kontekst rozwiązywania referencji, nazw i powiązań węzłów.

  Grupuje dane używane do rozwiązywania referencji Action2, nazw
  callbacków, powiązań industry-cargo i diagnostyki nazw.
  """

  action2_nodes_by_name: dict[str, Any] | None = None
  action2_by_ref_id: dict[int, list[str]] | None = None
  switch_callback_contexts: dict[str, dict[str, str]] | None = None
  switch_callback_names: dict[str, SwitchCallbackContext] | None = None
  object_new_names: dict[str, str] | None = None
  switch_naming_diagnostics: dict[str, str] | None = None
  industry_cargos: dict[int, dict[str, list[int]] | None] | None = None
  name_to_industry: dict[str, int] | None = None
  production_callback_diagnostics: dict[str, object] | None = None


@dataclass
class SpriteContext:
  """Kontekst sprite'ów, indeksów i śledzenia zużycia.

  Grupuje indeksy sprite'ów i struktury śledzące zużyte sprite'y
  i węzły. Lazy buildy aktualizują te pola w miejscu.
  """

  sprite_index: dict[int, int] | None = None
  sorted_sprites: list[int] | None = None
  label_sprite_map: dict[int, int] | None = None
  consumed_sprites: set[int] | None = None
  modify_sprites: list[dict] | None = None


@dataclass
class MutationContext:
  """Kontekst współdzielonych struktur mutowanych podczas generowania.

  Grupuje struktury współdzielone między węzłami: śledzenie zużytych
  indeksów węzłów i emitowanych bloków house graphics.
  """

  consumed_node_indices: set[int] | None = None
  house_graphics_emitted: set[int] | None = None
  house_graphics_data: (
    tuple[
      dict[int, tuple[int, str]],
      dict[int, list[tuple[str, str]]],
      dict[int, str],
    ]
    | None
  ) = None


@dataclass
class NodeBuildContext:
  """Kontekst budowania węzła NML, łączący wyspecjalizowane konteksty.

  Łączy ResolutionContext, SpriteContext i MutationContext, które
  są rzeczywiście potrzebne do generowania węzła. Parametry
  używane przez wiele gałęzi (all_nodes, declared_items, cargo_labels,
  size_overrides) są przekazywane bezpośrednio, ponieważ nie należą
  do żadnego z wyspecjalizowanych obszarów.
  """

  resolution: ResolutionContext = field(default_factory=ResolutionContext)
  sprite: SpriteContext = field(default_factory=SpriteContext)
  mutation: MutationContext = field(default_factory=MutationContext)
  # Parametry przekazywane bezpośrednio (używane przez wiele gałęzi)
  all_nodes: list[Any] | None = None
  declared_items: set[tuple[str, str]] | None = None
  cargo_labels: Any = None
  conversion_tables: ConversionTables | None = None
  size_overrides: Any = None
