"""Podzial wygenerowanego PNML na pliki per-obiekt (flaga --split).

Fasada re-eksportująca symbole z modułów split_context oraz split_engine.
Zachowuje dotychczasowe ścieżki importu (from .split import ...).
"""

from .split_context import (
  SplitContext,
  SplitElement,
  house_owner,
  industry_owner,
  industry_tile_owner,
  owner_category,
  build_split_context,
)

from .split_engine import (
  _LAYOUT_KINDS,
  _REUSABLE_KINDS,
  _FILE_ORDER,
  build_element_id_index,
  file_for_owners,
  generate_element_content,
  object_file_sort_key,
  topological_sort,
  assign_initial_owners,
  build_elements,
  classify_to_files,
  compute_dependencies,
  generate_all_pnml,
  generate_file_content,
  generate_split_files,
  propagate_owners,
  write_split_output,
)
