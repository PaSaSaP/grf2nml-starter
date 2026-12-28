"""Podzial wygenerowanego PNML na pliki per-obiekt (flaga --split).

Podzial opiera się na grafie zależności budowanym ze struktur pośrednich
generatora (Node, referencje Action2, slave mapy), a nie na analizie wygenero-
nego tekstu. Każdy wygenerowany element ma stabilną tożsamość, zbiór zależno-
ści i zbiór właścicieli (korzeni obiektowych). Elementy są klasyfikowane do
plików obiektowych (house_<id>.pnml, industry_<id>.pnml,
industry_tile_<id>.pnml) oraz plików współdzielonych (shared.pnml,
shared_house.pnml, shared_industry.pnml, shared_industry_tile.pnml).
"""

from __future__ import annotations

import ast
import logging
import os
import tempfile
from collections import defaultdict, deque
from dataclasses import dataclass, field
from pathlib import Path

from .parser import Node, get_arguments
from .project_logging import get_logger
from .generator import (
    generate_node,
)
from .generator.action3 import (
    HouseGraphicsConflictError,
    _action3_dispatcher,
    _build_house_graphics_data,
    _build_house_master_block,
    _code_from_node,
    _extract_names_from_ast,
    _extract_names_from_code,
    _feature,
    _feature_abbreviation,
    _generate_action3_impl,
    _is_current_callback_expression,
    _iter_reference_edges,
    _parse_eval,
    _reference_targets_in_ast,
    _reference_targets_in_text,
)
from .generator.inputs import Action3Inputs
from .generator.node_context import MutationContext, ResolutionContext
from .generator.references import (
    build_action2_maps,
    build_reference_maps,
    is_referenceable_node,
    resolve_action2_name,
)
from .generator.sprites_internal import _action1_counts

logger = get_logger("split")


# ---------------------------------------------------------------------------
# Element model
# ---------------------------------------------------------------------------

@dataclass
class SplitElement:
    """Jeden wygenerowany element z metadanymi potrzebnymi do podziału."""

    id: str
    kind: str
    node: Node
    sub_id: int | None = None
    deps: set[str] = field(default_factory=set)
    owners: set[str] = field(default_factory=set)
    category: str | None = None  # "house" | "industry" | "industry_tile" | None


@dataclass
class SplitContext:
    """Wszystkie konteksty potrzebne do generacji per-plik."""

    all_nodes: list[Node]
    nodes_by_name: dict[str, Node]
    action2_nodes_by_name: dict[str, Node]
    action2_by_ref_id: dict[int, list[str]]
    switch_callback_names: dict[str, frozenset] | None = None
    object_new_names: dict[str, str] | None = None
    switch_naming_diagnostics: dict[str, str] | None = None
    house_graphics_data: tuple[
        dict[int, tuple[int, str]],
        dict[int, list[tuple[str, str]]],
    ] | None = None
    cargo_labels: object = None
    size_config: object = None
    sprite_index: dict[int, int] | None = None
    sorted_sprites: list[int] | None = None
    label_sprite_map: dict[int, int] | None = None
    industry_cargos: dict[int, dict] | None = None
    name_to_industry: dict[str, int] | None = None
    production_callback_diagnostics: dict | None = None
    node_chunks: dict[int, str] | None = None


# ---------------------------------------------------------------------------
# Element id helpers
# ---------------------------------------------------------------------------

def _house_owner(master_id: int) -> str:
    return f"house_{master_id}"


def _industry_owner(industry_id: int) -> str:
    return f"industry_{industry_id}"


def _industry_tile_owner(tile_id: int) -> str:
    return f"industry_tile_{tile_id}"


def _owner_category(owner: str) -> str | None:
    if owner.startswith("house_"):
        return "house"
    if owner.startswith("industry_tile_"):
        return "industry_tile"
    if owner.startswith("industry_"):
        return "industry"
    return None


# ---------------------------------------------------------------------------
# Building elements from tree_nodes
# ---------------------------------------------------------------------------

def build_elements(
    tree_nodes: list[Node],
    house_graphics_data: tuple[dict[int, tuple[int, str]], dict[int, list[tuple[str, str]]]] | None,
) -> list[SplitElement]:
    """Buduje listę elementów ze węzłów drzewa.

    Dla FEAT_HOUSES Action3 tworzy jeden element per master (z scalonymi
    slave'ami). Dla pozostałych Action3 — jeden element per id. Dla pozostałych
    węzłów — jeden element per węzeł.
    """
    slave_map: dict[int, tuple[int, str]] = {}
    entries: dict[int, list[tuple[str, str]]] = {}
    if house_graphics_data is not None:
        slave_map, entries = house_graphics_data

    elements: list[SplitElement] = []
    seen_element_ids: set[str] = set()

    def add(kind: str, node: Node, sub_id: int | None = None,
            category: str | None = None) -> None:
        if node.name is not None:
            eid = f"{kind}:{node.name}"
        else:
            eid = f"{kind}:line{node.line}"
        if eid not in seen_element_ids:
            seen_element_ids.add(eid)
            elements.append(
                SplitElement(
                    id=eid, kind=kind, node=node, sub_id=sub_id,
                    category=category,
                )
            )

    for node in tree_nodes:
        kind = node.kind

        if kind == "Define":
            args = get_arguments(node)
            feature = _feature(args.get("feature", "UNKNOWN"))
            item_id = args.get("id")
            if isinstance(item_id, int) and not isinstance(item_id, bool):
                add("define", node, sub_id=item_id,
                    category=(
                        "house" if feature == "FEAT_HOUSES"
                        else "industry" if feature == "FEAT_INDUSTRIES"
                        else "industry_tile" if feature == "FEAT_INDUSTRYTILES"
                        else None
                    )
                )
            continue

        if kind == "DefineMultiple":
            args = get_arguments(node)
            feature = _feature(args.get("feature", "UNKNOWN"))
            item_id = args.get("first_id")
            if isinstance(item_id, int) and not isinstance(item_id, bool):
                add("define", node, sub_id=item_id,
                    category=(
                        "house" if feature == "FEAT_HOUSES"
                        else "industry" if feature == "FEAT_INDUSTRIES"
                        else "industry_tile" if feature == "FEAT_INDUSTRYTILES"
                        else None
                    )
                )
            continue

        if kind == "Action3":
            args = get_arguments(node)
            feature = _feature(args.get("feature", "UNKNOWN"))
            ids = args.get("ids", [])
            if not isinstance(ids, (list, tuple)):
                continue
            if feature == "FEAT_HOUSES":
                masters: list[int] = []
                for item_id in ids:
                    if not isinstance(item_id, int) or isinstance(item_id, bool):
                        continue
                    master_id, _ = slave_map.get(item_id, (item_id, None))
                    if master_id not in masters:
                        masters.append(master_id)
                for master_id in masters:
                    add("house_graphics", node, sub_id=master_id,
                        category="house")
            else:
                for item_id in ids:
                    if not isinstance(item_id, int) or isinstance(item_id, bool):
                        continue
                    category = (
                        "industry" if feature == "FEAT_INDUSTRIES"
                        else "industry_tile" if feature == "FEAT_INDUSTRYTILES"
                        else None
                    )
                    kind_name = (
                        "industry" if feature == "FEAT_INDUSTRIES"
                        else "industry_tile" if feature == "FEAT_INDUSTRYTILES"
                        else "action3"
                    )
                    add(kind_name, node, sub_id=item_id, category=category)
            continue

        if kind in {"Switch", "RandomSwitch"}:
            add("switch", node)
            continue

        if kind in {"BasicSpriteLayout", "ExtendedSpriteLayout", "SpriteLayout"}:
            add("layout", node)
            continue

        if kind == "Action1":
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

_LAYOUT_KINDS = frozenset(
    {"BasicSpriteLayout", "ExtendedSpriteLayout", "SpriteLayout", "GenericSpriteLayout"}
)

# Element kinds whose generated chunk does not depend on ``declare_items``
# and can therefore be reused directly from the standard generation pass.
_REUSABLE_KINDS = frozenset(
    {"switch", "layout", "action1", "replace", "produce", "comment", "global"}
)


def _resolve_action2_or_layout_name(
    value: ast.AST,
    nodes_by_name: dict[str, Node],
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
    node: Node,
    nodes_by_name: dict[str, Node],
    action2_by_ref_id: dict[int, list[str]],
    object_new_names: dict[str, str] | None,
) -> set[str]:
    """Zwraca nazwy węzłów od których zależy Action3 (cele callbacków)."""
    deps: set[str] = set()
    args = get_arguments(node)
    feature = _feature(args.get("feature", "UNKNOWN"))
    dispatcher = _action3_dispatcher(node, feature, nodes_by_name)

    if dispatcher is None:
        default_node = next(
            (kw.value for kw in node.call.keywords if kw.arg == "default"),
            None,
        )
        if default_node is not None:
            target = _resolve_action2_or_layout_name(
                default_node, nodes_by_name, action2_by_ref_id
            )
            if target is not None:
                deps.add(target)
        return deps

    _dispatcher_name, callback_ranges, dispatcher_default = dispatcher
    deps.add(_dispatcher_name)
    for _key_node, target_node in callback_ranges:
        target = _resolve_action2_or_layout_name(
            target_node, nodes_by_name, action2_by_ref_id
        )
        if target is not None:
            deps.add(target)
    if dispatcher_default is not None:
        target = _resolve_action2_or_layout_name(
            dispatcher_default, nodes_by_name, action2_by_ref_id
        )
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
    target_names = _action3_deps(
        element.node, ctx.nodes_by_name, ctx.action2_by_ref_id,
        ctx.object_new_names,
    )
    for name in target_names:
        deps.update(resolve_to_element_ids(name))
    return deps


def _action1_following_deps(
    element: SplitElement,
    ctx: SplitContext,
    resolve_to_element_ids,
) -> set[str]:
    """Zależności Action1: kolejne węzły ImageFile/FileSprite bezpośrednio po nim."""
    deps: set[str] = set()
    node = element.node
    node_index = next(
        (i for i, c in enumerate(ctx.all_nodes) if c is node), None
    )
    if node_index is None:
        return deps
    for candidate in ctx.all_nodes[node_index + 1:]:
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
        element.node, ctx.nodes_by_name, ctx.action2_by_ref_id,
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
) -> set[str]:
    """Zależności switch/layout: cele z iteracji krawędzi referencji."""
    deps: set[str] = set()
    for target_name in _iter_reference_edges(
        element.node, ctx.nodes_by_name, nodes_by_ref_id, include_code=True
    ):
        if target_name is None:
            continue
        deps.update(resolve_to_element_ids(target_name))
    return deps


def _sprite_ref_to_action1_deps(
    element: SplitElement,
    ctx: SplitContext,
    nodes_by_ref_id: dict[int, list[str]],
    resolve_to_element_ids,
) -> set[str]:
    """Zależności layoutu: SpriteRef(id=N, is_global=False) → Action1 pokrywający N."""
    deps: set[str] = set()
    node = element.node
    args = get_arguments(node)
    feature = _feature(args.get("feature", "UNKNOWN"))
    feature_str = feature if feature != "UNKNOWN" else None
    for sprite_field in ("ground", "terrain", "building", "childsprite"):
        sprite_value = args.get(sprite_field)
        if sprite_value is None:
            continue
        if isinstance(sprite_value, str):
            sprite_value = _parse_eval(sprite_value)
        if sprite_value is None:
            continue
        # Stare: rozwiąż nazwane referencje (np. house_0_sprites(0))
        for target_name in _reference_targets_in_ast(
            sprite_value, ctx.nodes_by_name, nodes_by_ref_id
        ):
            deps.update(resolve_to_element_ids(target_name))
        # Nowe: rozwiąż SpriteRef(id=N, is_global=False) → Action1
        refs_to_resolve: list[ast.AST] = []
        if isinstance(sprite_value, ast.Dict):
            for v in sprite_value.values:
                refs_to_resolve.append(v)
        else:
            refs_to_resolve.append(sprite_value)
        for ref_node in refs_to_resolve:
            if not (
                isinstance(ref_node, ast.Call)
                and isinstance(ref_node.func, ast.Name)
                and ref_node.func.id == "SpriteRef"
            ):
                continue
            fields = {
                kw.arg: kw.value
                for kw in ref_node.keywords
                if kw.arg is not None
            }
            id_node = fields.get("id")
            is_global_node = fields.get("is_global")
            if not (
                isinstance(is_global_node, ast.Constant)
                and type(is_global_node.value) is bool
            ):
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
                    c_args = get_arguments(candidate)
                    c_feature = _feature(c_args.get("feature", "UNKNOWN"))
                except Exception:
                    continue
                if candidate.line >= layout_line:
                    continue
                c_args = get_arguments(candidate)
                c_feature = _feature(c_args.get("feature", "UNKNOWN"))
                if feature_str is not None and c_feature != feature_str:
                    continue
                counts = _action1_counts(candidate)
                if counts is None:
                    continue
                set_count, _sprite_count = counts
                first_set_node = c_args.get("first_set")
                if (
                    first_set_node is None
                    or first_set_node == "None"
                    or (
                        isinstance(first_set_node, ast.Constant)
                        and first_set_node.value is None
                    )
                ):
                    first_set = 0
                else:
                    try:
                        first_set = int(
                            ast.literal_eval(ast.unparse(first_set_node))
                        )
                    except Exception:
                        first_set = None
                if first_set is None:
                    continue
                if first_set <= sprite_id < first_set + set_count:
                    if candidate.line > best_line:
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


def _build_element_id_index(
    elements: list[SplitElement],
) -> dict[str, list[str]]:
    """Map: nazwa węzła -> id elementów generowanych przez ten węzeł."""
    index: dict[str, list[str]] = defaultdict(list)
    for element in elements:
        key = element.node.name if element.node.name is not None else element.id
        index[key].append(element.id)
    return index


def compute_dependencies(
    elements: list[SplitElement],
    ctx: SplitContext,
) -> None:
    """Uzupełnia pole ``deps`` każdego elementu na podstawie struktury pośredniej."""
    node_name_to_element_ids = _build_element_id_index(elements)

    def resolve_to_element_ids(target_name: str) -> list[str]:
        return node_name_to_element_ids.get(target_name, [])

    house_entries: dict[int, list[tuple[str, str]]] = {}
    if ctx.house_graphics_data is not None:
        _, house_entries = ctx.house_graphics_data

    nodes_by_ref_id = ctx.action2_by_ref_id

    for element in elements:
        kind = element.kind

        if kind == "house_graphics":
            element.deps = _house_graphics_deps(
                element, ctx, house_entries, resolve_to_element_ids
            )
            continue

        if kind == "action1":
            element.deps = _action1_following_deps(
                element, ctx, resolve_to_element_ids
            )
            continue

        deps: set[str] = set()
        if kind in {"action3", "industry", "industry_tile"}:
            deps |= _action3_style_deps(element, ctx, resolve_to_element_ids)
        elif kind in {"switch", "layout"}:
            deps |= _reference_edge_deps(
                element, ctx, nodes_by_ref_id, resolve_to_element_ids
            )
            if kind == "layout":
                deps |= _sprite_ref_to_action1_deps(
                    element, ctx, nodes_by_ref_id, resolve_to_element_ids
                )

        element.deps = deps


# ---------------------------------------------------------------------------
# Owner assignment and propagation
# ---------------------------------------------------------------------------

def assign_initial_owners(elements: list[SplitElement]) -> None:
    """Nadaje początkowe właścicieli elementom głównym (defines, action3)."""
    for element in elements:
        if element.kind == "define":
            args = get_arguments(element.node)
            feature = _feature(args.get("feature", "UNKNOWN"))
            item_id = element.sub_id
            if item_id is None:
                continue
            if feature == "FEAT_HOUSES":
                element.owners.add(_house_owner(item_id))
            elif feature == "FEAT_INDUSTRIES":
                element.owners.add(_industry_owner(item_id))
            elif feature == "FEAT_INDUSTRYTILES":
                element.owners.add(_industry_tile_owner(item_id))

        elif element.kind == "house_graphics":
            master_id = element.sub_id
            if master_id is not None:
                element.owners.add(_house_owner(master_id))

        elif element.kind in {"industry", "industry_tile"}:
            if element.sub_id is not None:
                if element.kind == "industry":
                    element.owners.add(_industry_owner(element.sub_id))
                else:
                    element.owners.add(_industry_tile_owner(element.sub_id))


def propagate_owners(elements: list[SplitElement]) -> None:
    """Propaguje właścicieli wstecz przez graf zależności (BFS, cycle-safe)."""
    by_id: dict[str, SplitElement] = {e.id: e for e in elements}

    queue: deque[str] = deque()
    for element in elements:
        if element.owners:
            queue.append(element.id)

    visited: set[str] = set()
    while queue:
        current_id = queue.popleft()
        if current_id in visited:
            continue
        visited.add(current_id)
        current = by_id.get(current_id)
        if current is None:
            continue
        for dep_id in current.deps:
            dep = by_id.get(dep_id)
            if dep is None:
                continue
            before = len(dep.owners)
            dep.owners |= current.owners
            if len(dep.owners) > before:
                queue.append(dep_id)


# ---------------------------------------------------------------------------
# File classification
# ---------------------------------------------------------------------------

def _file_for_owners(owners: set[str]) -> str:
    """Zwraca nazwę pliku docelowego dla zbioru właścicieli."""
    if not owners:
        return "shared.pnml"
    if len(owners) == 1:
        return f"{next(iter(owners))}.pnml"
    categories = {_owner_category(o) for o in owners}
    categories.discard(None)
    if len(categories) == 1:
        return f"shared_{next(iter(categories))}.pnml"
    return "shared.pnml"


def classify_to_files(elements: list[SplitElement]) -> dict[str, list[SplitElement]]:
    """Przypisuje elementy do plików na podstawie właścicieli."""
    file_assignments: dict[str, list[SplitElement]] = defaultdict(list)
    for element in elements:
        target_file = _file_for_owners(element.owners)
        file_assignments[target_file].append(element)
    return dict(file_assignments)


# ---------------------------------------------------------------------------
# Per-file generation
# ---------------------------------------------------------------------------

def _topological_sort(
    elements: list[SplitElement],
    by_id: dict[str, SplitElement],
    node_order: dict[int, int],
) -> list[SplitElement]:
    """Sortuje elementy topologicznie (zależności przed zależnymi).

    Cyki są łamane przez pominięcie już w-trakcie-przetwarzania węzłów.
    Kolejność secondaire: oryginalny indeks węzła w drzewie.
    """
    result: list[SplitElement] = []
    visited: set[str] = set()
    visiting: set[str] = set()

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


def _generate_element_content(
    element: SplitElement,
    ctx: SplitContext,
    declared_items: set[tuple[str, str]],
) -> str:
    """Generuje NML dla jednego elementu."""
    node = element.node
    kind = element.kind
    all_nodes = ctx.all_nodes

    # Reutilizuj wygenerowany wcześniej fragment, jeśli nie zależy on od
    # declare_items i mapa fragmentów jest dostępna.
    if (
        kind in _REUSABLE_KINDS
        and ctx.node_chunks is not None
        and id(node) in ctx.node_chunks
    ):
        return ctx.node_chunks[id(node)]

    if kind == "define":
        return generate_node(
            node, all_nodes,
            declared_items=declared_items,
            cargo_labels=ctx.cargo_labels,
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
        slave_map, entries = (
            ctx.house_graphics_data if ctx.house_graphics_data is not None
            else ({}, {})
        )
        try:
            result = _build_house_master_block(
                master_id, entries, slave_map, declared_items,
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
            )
            return _generate_action3_impl(inputs)

    return generate_node(
        node, all_nodes,
        declared_items=declared_items,
        cargo_labels=ctx.cargo_labels,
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

    ordered = _topological_sort(elements, by_id, node_order)

    declared_items: set[tuple[str, str]] = set()
    chunks: list[str] = []
    for element in ordered:
        chunk = _generate_element_content(element, ctx, declared_items)
        if chunk:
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
]


def _object_file_sort_key(filename: str) -> tuple[int, int, str]:
    """Klucz sortowania dla plików obiektowych (deterministyczny)."""
    name = filename.removesuffix(".pnml")
    if name.startswith("house_"):
        prefix_order = 0
        rest = name[len("house_"):]
    elif name.startswith("industry_tile_"):
        prefix_order = 2
        rest = name[len("industry_tile_"):]
    elif name.startswith("industry_"):
        prefix_order = 1
        rest = name[len("industry_"):]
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
    lines: list[str] = []

    for fname in _FILE_ORDER:
        if fname in file_contents:
            lines.append(f'#include "{fname}"')

    object_files = sorted(
        (f for f in file_contents if f not in _FILE_ORDER),
        key=_object_file_sort_key,
    )
    for fname in object_files:
        lines.append(f'#include "{fname}"')

    if not lines:
        return ""

    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------------------
# Writing
# ---------------------------------------------------------------------------

def _write_file_atomic(path: Path, content: str) -> None:
    """Zapisuje plik atomowo (tymczasowy + podmiana)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_path = tempfile.mkstemp(
        dir=str(path.parent), prefix=".grf2nml_split_", suffix=".tmp"
    )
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
    previous_manifest: set[str] | None = None,
) -> set[str]:
    """Zapisuje pliki podziału i zwraca zbiór wygenerowanych nazw plików."""
    split_path = Path(split_dir)
    split_path.mkdir(parents=True, exist_ok=True)

    generated: set[str] = set()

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

def build_split_context(
    tree_nodes: list[Node],
    action2_nodes_by_name: dict[str, Node],
    action2_by_ref_id: dict[int, list[str]],
    switch_callback_names: dict[str, frozenset] | None = None,
    object_new_names: dict[str, str] | None = None,
    switch_naming_diagnostics: dict[str, str] | None = None,
    house_graphics_data: tuple[
        dict[int, tuple[int, str]],
        dict[int, list[tuple[str, str]]],
    ] | None = None,
    cargo_labels: object = None,
    size_config: object = None,
    sprite_index: dict[int, int] | None = None,
    sorted_sprites: list[int] | None = None,
    label_sprite_map: dict[int, int] | None = None,
    industry_cargos: dict[int, dict] | None = None,
    name_to_industry: dict[str, int] | None = None,
    production_callback_diagnostics: dict | None = None,
    node_chunks: dict[int, str] | None = None,
) -> SplitContext:
    reference_nodes_by_name, _ = build_reference_maps(tree_nodes)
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
        size_config=size_config,
        sprite_index=sprite_index,
        sorted_sprites=sorted_sprites,
        label_sprite_map=label_sprite_map,
        industry_cargos=industry_cargos,
        name_to_industry=name_to_industry,
        production_callback_diagnostics=production_callback_diagnostics,
        node_chunks=node_chunks,
    )


def generate_split_files(
    tree_nodes: list[Node],
    ctx: SplitContext,
) -> dict[str, str]:
    """Główny punkt wejścia podziału.

    Zwraca mapę nazwa_pliku -> zawartość NML. Nie zapisuje na dysk.
    """
    house_graphics_data = ctx.house_graphics_data

    # 1. Buduj elementy
    elements = build_elements(tree_nodes, house_graphics_data)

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
