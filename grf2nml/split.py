"""Podzial wygenerowanego PNML na pliki per-obiekt (flaga --split).

Fasada re-eksportująca symbole z modułów split_context oraz split_engine.
Zachowuje dotychczasowe ścieżki importu (from .split import ...).
"""

from .split_context import (
    SplitContext,
    SplitElement,
    _house_owner,
    _industry_owner,
    _industry_tile_owner,
    _owner_category,
    build_split_context,
)

from .split_engine import (
    _LAYOUT_KINDS,
    _REUSABLE_KINDS,
    _FILE_ORDER,
    _build_element_id_index,
    _file_for_owners,
    _generate_element_content,
    _object_file_sort_key,
    _topological_sort,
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
