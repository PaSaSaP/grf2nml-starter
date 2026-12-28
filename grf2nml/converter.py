"""Konwersja pliku wyjścia dekompresora GRF na NML."""

import ast
import logging
from collections import deque
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path

from .cargotable import CargoTable, load_cargotable
from .project_logging import get_logger, Progress, setup_logging
from .parser import Node, _literal, parse_file, ParseError, get_arguments
from .generator import (
    _collect_object_callback_names,
    _collect_switch_callback_contexts,
    _collect_switch_callback_names,
    _collect_switch_naming_diagnostics,
    _build_object_new_names,
    build_label_sprite_map,
    build_sprite_index,
    generate_node,
    generate_stub,
    sorted_sprite_numbers,
)
from .generator.action3 import (
    _action3_dispatcher,
    _build_house_graphics_data,
    _feature,
    _is_current_callback_expression,
)
from .generator.ast_helpers import _ast_integer
from .generator.defines import _decode_industry_cargos
from .generator.references import build_action2_maps, resolve_action2_name
from .generator.sprites import generate_replace_old_sprites
from .generator.variable_sizes import resolve_size_override_set
from . import split as split_module

logger = get_logger("converter")


def _modify_sprites_replace_pair(
    modify_node, replace_node, all_nodes: list
) -> str:
    """Obsługa pary ModifySprites + ReplaceOldSprites.

    Tylko przypadek offset == 3 jest obsługiwany: modyfikuje pierwszy
    parametr pierwszego zestawu ReplaceOldSprites na param[0x{num-1:X}].
    """

    # ModifySprites ma argument pozycyjny (listę słowników), nie keyword
    modify_args = []
    for arg in modify_node.call.args:
        value = _literal(arg)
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
    param_ref = f"param[0x{num - 1:X}]"

    return generate_replace_old_sprites(
        replace_node,
        all_nodes,
        first_sprite_override=param_ref,
    )

    return generate_replace_old_sprites(modified_replace_node, all_nodes)


def _resolve_cargo_table(
    cargotable: str | Path | CargoTable | Mapping[int, str] | None,
    cargo_labels: CargoTable | Mapping[int, str] | None,
) -> CargoTable | None:
    if cargo_labels is not None:
        if isinstance(cargo_labels, CargoTable):
            return cargo_labels
        if isinstance(cargo_labels, Mapping):
            return CargoTable(cargo_labels)
        raise TypeError(
            "cargo_labels must be a CargoTable, a mapping of cargo indices "
            "to labels, or None"
        )
    if cargotable is None:
        return None
    if isinstance(cargotable, CargoTable):
        return cargotable
    if isinstance(cargotable, Mapping):
        return CargoTable(cargotable)
    if isinstance(cargotable, (str, Path)):
        return load_cargotable(cargotable)
    raise TypeError(
        "cargotable must be a path, a CargoTable, a mapping of cargo indices "
        "to labels, or None"
    )


def _resolve_target_name(
    target_node: ast.AST,
    nodes_by_name: dict[str, Node],
    action2_by_ref_id: dict[int, list[str]],
) -> str | None:
    """Rozwiąż węzeł celu Action3 do nazwy węzła (dowolnego rodzaju)."""
    if isinstance(target_node, ast.Name):
        candidate = nodes_by_name.get(target_node.id)
        if candidate is not None:
            return target_node.id
        return None
    if (
        isinstance(target_node, ast.Call)
        and isinstance(target_node.func, ast.Name)
        and target_node.func.id == "Ref"
        and len(target_node.args) == 1
    ):
        ref_id = _ast_integer(target_node.args[0])
        if ref_id is None:
            return None
        matches = action2_by_ref_id.get(ref_id, [])
        if len(matches) == 1:
            return matches[0]
        return None
    return None


@dataclass
class _NodeAnalysis:
    callbacks: dict[str, list[str]] = field(default_factory=dict)
    problems: list[tuple[list[str], str]] = field(default_factory=list)


@dataclass
class _CallbackGraphStats:
    switch_nodes: int = 0
    edges: int = 0
    initial_pass: int = 0
    recomputes: int = 0
    worklist_pops: int = 0
    cycle_nodes: int = 0


def _build_callback_graph(
    nodes_by_name: dict[str, Node],
    action2_by_ref_id: dict[int, list[str]],
) -> tuple[dict[str, list[str | None]], set[str], set[str]]:
    """Resolve every switch target once, before any Action3 traversal."""
    edges: dict[str, list[str | None]] = {}
    dispatchers: set[str] = set()
    missing_dispatchers: set[str] = set()

    for name, node in nodes_by_name.items():
        if node.kind not in ("Switch", "RandomSwitch"):
            continue
        args = get_arguments(node)
        is_dispatcher = _is_current_callback_expression(args.get("code"))
        if is_dispatcher:
            dispatchers.add(name)

        ranges_node = next(
            (kw.value for kw in node.call.keywords if kw.arg == "ranges"),
            None,
        )
        ranges: list[tuple[object, object]] = []
        if isinstance(ranges_node, ast.Dict):
            for key_node, value_node in zip(ranges_node.keys, ranges_node.values):
                if key_node is not None:
                    ranges.append((key_node, value_node))
        default_node = next(
            (kw.value for kw in node.call.keywords if kw.arg == "default"),
            None,
        )

        if is_dispatcher:
            range_zero = next(
                ((key, value) for key, value in ranges if _ast_integer(key) == 0),
                None,
            )
            chosen = (
                range_zero[1]
                if range_zero is not None and range_zero[1] is not None
                else default_node
            )
            if chosen is None:
                missing_dispatchers.add(name)
                edges[name] = []
            else:
                edges[name] = [
                    _resolve_target_name(
                        chosen, nodes_by_name, action2_by_ref_id
                    )
                ]
            continue

        targets = [
            _resolve_target_name(value, nodes_by_name, action2_by_ref_id)
            if value is not None
            else None
            for _key, value in ranges
        ]
        if default_node is not None:
            targets.append(
                _resolve_target_name(
                    default_node, nodes_by_name, action2_by_ref_id
                )
            )
        seen: set[str | None] = set()
        deduped: list[str | None] = []
        for target in targets:
            if target not in seen:
                seen.add(target)
                deduped.append(target)
        edges[name] = deduped

    return edges, dispatchers, missing_dispatchers


def _combine_callback_analysis(
    node: str,
    analyses: dict[str, _NodeAnalysis],
    edges: dict[str, list[str | None]],
    nodes_by_name: dict[str, Node],
    missing_dispatchers: set[str],
    base_problems: list[tuple[list[str], str]] | None = None,
) -> _NodeAnalysis:
    callbacks: dict[str, list[str]] = {}
    problems: list[tuple[list[str], str]] = []
    seen_problems: set[tuple[tuple[str, ...], str]] = set()

    def add_problem(path: list[str], reason: str) -> None:
        if len(problems) >= 64:
            return
        key = (tuple(path), reason)
        if key in seen_problems:
            return
        seen_problems.add(key)
        problems.append((path, reason))

    for path, reason in base_problems or []:
        key = (tuple(path), reason)
        if key not in seen_problems:
            seen_problems.add(key)
            problems.append((path, reason))

    if node in missing_dispatchers:
        add_problem([node], "dispatcher has no range 0 or default")

    for target in edges.get(node, []):
        if target is None:
            add_problem([node], "unresolved reference")
            continue
        target_node = nodes_by_name.get(target)
        if target_node is None:
            add_problem([node], "unresolved node")
            continue
        if target_node.kind == "IndustryProductionCallback":
            candidate = [node, target]
            existing = callbacks.get(target)
            if existing is None or len(candidate) < len(existing):
                callbacks[target] = candidate
            continue
        if target_node.kind not in ("Switch", "RandomSwitch"):
            add_problem(
                [node, target],
                f"unexpected node kind: {target_node.kind}",
            )
            continue
        subanalysis = analyses.get(target)
        if subanalysis is None:
            add_problem([node, target], "unresolved reference")
            continue
        for callback, path in subanalysis.callbacks.items():
            candidate = [node] + path
            existing = callbacks.get(callback)
            if existing is None or len(candidate) < len(existing):
                callbacks[callback] = candidate
        for path, reason in subanalysis.problems:
            if reason == "cycle detected":
                add_problem(path, reason)
            else:
                add_problem([node] + path, reason)

    return _NodeAnalysis(callbacks, problems)


def _find_cycle_in_scc(
    start: str,
    successors: dict[str, list[str]],
    allowed: set[str],
) -> list[str] | None:
    path = [start]
    index = {start}
    stack: list[tuple[str, iter[str]]] = [
        (start, iter(successors.get(start, [])))
    ]
    while stack:
        node, targets = stack[-1]
        advanced = False
        for target in targets:
            if target not in allowed:
                continue
            if target == start:
                return path + [start]
            if target not in index:
                index.add(target)
                path.append(target)
                stack.append((target, iter(successors.get(target, []))))
                advanced = True
                break
        if advanced:
            continue
        stack.pop()
        path.pop()
        index.discard(node)
    return None


def _detect_cycle_problems(
    nodes_by_name: dict[str, Node],
    edges: dict[str, list[str | None]],
    switch_set: set[str],
) -> dict[str, list[tuple[list[str], str]]]:
    successors = {
        name: [target for target in edges.get(name, []) if target in switch_set]
        for name in switch_set
    }
    indices: dict[str, int] = {}
    lowlink: dict[str, int] = {}
    on_stack: set[str] = set()
    stack: list[str] = []
    next_index = 0
    problems: dict[str, list[tuple[list[str], str]]] = {}

    for root in switch_set:
        if root in indices:
            continue
        indices[root] = next_index
        lowlink[root] = next_index
        next_index += 1
        stack.append(root)
        on_stack.add(root)
        work: list[tuple[str, iter[str]]] = [
            (root, iter(successors.get(root, [])))
        ]
        while work:
            node, targets = work[-1]
            advanced = False
            for target in targets:
                if target not in indices:
                    indices[target] = next_index
                    lowlink[target] = next_index
                    next_index += 1
                    stack.append(target)
                    on_stack.add(target)
                    work.append((target, iter(successors.get(target, []))))
                    advanced = True
                    break
                if target in on_stack:
                    lowlink[node] = min(lowlink[node], indices[target])
            if advanced:
                continue
            work.pop()
            if work:
                parent = work[-1][0]
                lowlink[parent] = min(lowlink[parent], lowlink[node])
            if lowlink[node] != indices[node]:
                continue
            component: list[str] = []
            while True:
                member = stack.pop()
                on_stack.discard(member)
                component.append(member)
                if member == node:
                    break
            if len(component) == 1 and node not in successors.get(node, []):
                continue
            cycle_path = _find_cycle_in_scc(
                component[0], successors, set(component)
            )
            if cycle_path is None:
                continue
            for member in component:
                problems.setdefault(member, []).append(
                    (cycle_path, "cycle detected")
                )
    return problems


def _analyze_callback_graph(
    nodes_by_name: dict[str, Node],
    edges: dict[str, list[str | None]],
    missing_dispatchers: set[str],
    stats: _CallbackGraphStats | None = None,
) -> dict[str, _NodeAnalysis]:
    switch_names = [
        name
        for name, node in nodes_by_name.items()
        if node.kind in ("Switch", "RandomSwitch")
    ]
    switch_set = set(switch_names)
    successors = {
        name: [target for target in edges.get(name, []) if target in switch_set]
        for name in switch_names
    }
    predecessors: dict[str, list[str]] = {name: [] for name in switch_names}
    out_degree = {name: len(successors[name]) for name in switch_names}
    for name, targets in successors.items():
        for target in targets:
            predecessors[target].append(name)

    # Sinks first (reverse topological order). Cycle nodes are appended last.
    queue = deque(name for name in switch_names if out_degree[name] == 0)
    order: list[str] = []
    emitted: set[str] = set()
    while queue:
        name = queue.popleft()
        order.append(name)
        emitted.add(name)
        for predecessor in predecessors[name]:
            out_degree[predecessor] -= 1
            if out_degree[predecessor] == 0:
                queue.append(predecessor)
    for name in switch_names:
        if name not in emitted:
            order.append(name)

    cycle_problems = _detect_cycle_problems(nodes_by_name, edges, switch_set)
    analyses: dict[str, _NodeAnalysis] = {
        name: _NodeAnalysis({}, list(cycle_problems.get(name, [])))
        for name in switch_names
    }
    if stats is not None:
        stats.switch_nodes = len(switch_names)
        stats.edges = sum(len(targets) for targets in edges.values())
        stats.initial_pass = len(order)
        stats.cycle_nodes = len(switch_names) - len(emitted)

    for name in order:
        analyses[name] = _combine_callback_analysis(
            name,
            analyses,
            edges,
            nodes_by_name,
            missing_dispatchers,
            base_problems=cycle_problems.get(name, []),
        )

    if stats is not None and len(switch_names) == len(emitted):
        return analyses

    # Fixpoint for nodes involved in cycles. DAGs finish in one pass.
    worklist = deque(order)
    in_worklist = set(order)
    max_pops = max(
        100,
        (len(switch_names) + sum(len(targets) for targets in edges.values()))
        * 4
        + 100,
    )
    pops = 0
    while worklist and pops < max_pops:
        name = worklist.popleft()
        in_worklist.discard(name)
        pops += 1
        if stats is not None:
            stats.worklist_pops = pops
        updated = _combine_callback_analysis(
            name,
            analyses,
            edges,
            nodes_by_name,
            missing_dispatchers,
            base_problems=cycle_problems.get(name, []),
        )
        old = analyses[name]
        if updated.callbacks != old.callbacks or updated.problems != old.problems:
            analyses[name] = updated
            if stats is not None:
                stats.recomputes += 1
            for predecessor in predecessors[name]:
                if predecessor not in in_worklist:
                    worklist.append(predecessor)
                    in_worklist.add(predecessor)
    return analyses


def _build_production_callback_links(
    tree_nodes: list[Node],
    nodes_by_name: dict[str, Node],
    action2_by_ref_id: dict[int, list[str]],
    stats: _CallbackGraphStats | None = None,
) -> tuple[
    dict[str, dict],
    dict[int, dict[str, list[str]]],
    dict[str, dict[int, list[str]]],
    dict[int, tuple[list[str], str]],
    dict[str, int],
    dict[str, int],
]:
    edges, _dispatchers, missing_dispatchers = _build_callback_graph(
        nodes_by_name, action2_by_ref_id
    )
    analyses = _analyze_callback_graph(
        nodes_by_name, edges, missing_dispatchers, stats
    )

    industry_to_callback_paths: dict[int, dict[str, list[str]]] = {}
    callback_to_industry_paths: dict[str, dict[int, list[str]]] = {}
    industry_unresolved: dict[int, tuple[list[str], str]] = {}

    for action3_node in tree_nodes:
        if action3_node.kind != "Action3":
            continue
        args = get_arguments(action3_node)
        if _feature(args.get("feature", "UNKNOWN")) != "FEAT_INDUSTRIES":
            continue
        ids = args.get("ids", [])
        if not isinstance(ids, (list, tuple)):
            continue

        dispatcher = _action3_dispatcher(
            action3_node, "FEAT_INDUSTRIES", nodes_by_name
        )
        if dispatcher is not None:
            start_name: str | None = dispatcher[0]
        else:
            start_node = next(
                (
                    keyword.value
                    for keyword in action3_node.call.keywords
                    if keyword.arg == "default"
                ),
                None,
            )
            start_name = (
                _resolve_target_name(
                    start_node, nodes_by_name, action2_by_ref_id
                )
                if start_node is not None
                else None
            )

        if start_name is None:
            analysis = _NodeAnalysis({}, [([], "unresolved reference")])
        else:
            start_node_obj = nodes_by_name.get(start_name)
            if start_node_obj is None:
                analysis = _NodeAnalysis({}, [([], "unresolved node")])
            elif start_node_obj.kind == "IndustryProductionCallback":
                analysis = _NodeAnalysis({start_name: [start_name]}, [])
            elif start_node_obj.kind not in ("Switch", "RandomSwitch"):
                analysis = _NodeAnalysis(
                    {},
                    [([start_name], f"unexpected node kind: {start_node_obj.kind}")],
                )
            else:
                analysis = analyses.get(
                    start_name,
                    _NodeAnalysis({}, [([], "unresolved reference")]),
                )

        for industry_id in ids:
            if not isinstance(industry_id, int) or isinstance(industry_id, bool):
                continue
            if analysis.callbacks:
                for callback, path in analysis.callbacks.items():
                    industry_to_callback_paths.setdefault(industry_id, {})[
                        callback
                    ] = path
                    callback_to_industry_paths.setdefault(callback, {})[
                        industry_id
                    ] = path
            elif analysis.problems:
                industry_unresolved[industry_id] = analysis.problems[0]

    callback_diagnostics: dict[str, dict] = {}
    for callback, industry_paths in callback_to_industry_paths.items():
        if len(industry_paths) > 1:
            reason = "shared_callback"
        else:
            # Jeden callback powiązany z dokładnie jedną branżą to nie jest
            # niejednoznaczność, nawet gdy branża ma kilka własnych callbacków.
            # Każdy z nich generuje własny blok produce() z danymi tej branży.
            reason = "unique"
        callback_diagnostics[callback] = {
            "industries": industry_paths,
            "reason": reason,
        }

    name_to_industry: dict[str, int] = {}
    for callback, diagnostic in callback_diagnostics.items():
        if diagnostic["reason"] == "shared_callback":
            continue
        name_to_industry[callback] = next(iter(diagnostic["industries"]))

    callback_ref_ids: dict[str, int] = {}
    for node in tree_nodes:
        if node.kind != "IndustryProductionCallback" or node.name is None:
            continue
        args = get_arguments(node)
        ref_id = args.get("ref_id")
        if isinstance(ref_id, int) and not isinstance(ref_id, bool):
            callback_ref_ids[node.name] = ref_id

    return (
        callback_diagnostics,
        industry_to_callback_paths,
        callback_to_industry_paths,
        industry_unresolved,
        name_to_industry,
        callback_ref_ids,
    )


def _explore_produce_256_ticks(
    start_node: ast.AST,
    nodes_by_name: dict[str, Node],
    action2_by_ref_id: dict[int, list[str]],
) -> tuple[list[tuple[str, list[str]]], list[tuple[list[str], str]]]:
    """Return representative paths and problems for the graph from ``start_node``.

    The implementation uses a once-built graph and memoized per-node analyses,
    so it does not enumerate all paths.
    """
    edges, _dispatchers, missing_dispatchers = _build_callback_graph(
        nodes_by_name, action2_by_ref_id
    )
    analyses = _analyze_callback_graph(
        nodes_by_name, edges, missing_dispatchers
    )
    start_name = _resolve_target_name(
        start_node, nodes_by_name, action2_by_ref_id
    )
    if start_name is None:
        return [], [([], "unresolved reference")]
    start_node_obj = nodes_by_name.get(start_name)
    if start_node_obj is None:
        return [], [([], "unresolved node")]
    if start_node_obj.kind == "IndustryProductionCallback":
        return [(start_name, [start_name])], []
    if start_node_obj.kind not in ("Switch", "RandomSwitch"):
        return [], [([start_name], f"unexpected node kind: {start_node_obj.kind}")]
    analysis = analyses.get(start_name)
    if analysis is None:
        return [], [([], "unresolved reference")]
    return list(analysis.callbacks.items()), analysis.problems


def _follow_produce_256_ticks_path(
    start_node: ast.AST,
    nodes_by_name: dict[str, Node],
    action2_by_ref_id: dict[int, list[str]],
) -> str | None:
    """Zwracaj nazwę jednego produkcji ``produce_256_ticks`` lub None.

    Użyteczne jako prosty helper; pełna diagnostyka opiera się na
    ``_explore_produce_256_ticks``.
    """
    reachable, _problems = _explore_produce_256_ticks(
        start_node, nodes_by_name, action2_by_ref_id
    )
    return reachable[0][0] if reachable else None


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


def convert(
    input_path: str,
    output_path: str,
    log_file: str | None = None,
    log_level: str = "INFO",
    cargotable: str | Path | CargoTable | Mapping[int, str] | None = None,
    cargo_table: str | Path | CargoTable | Mapping[int, str] | None = None,
    cargo_labels: CargoTable | Mapping[int, str] | None = None,
    size_config=None,
    split_dir: str | Path | None = None,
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
        size_config: Opcjonalna ścieżka do pliku lub mapa {nazwa: rozmiar},
            nadpisująca tylko pole ``size`` zmiennych NML.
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

    chunks = []
    counts = {}

    # Etap 1: parsowanie na węzły AST (postęp raportowany w parser.py)
    logger.info("Rozpoczynam parsowanie pliku: %s", input_path)
    try:
        tree_nodes = list(parse_file(input_path))
    except ParseError:
        logger.exception("Błąd podczas parsowania pliku %s", input_path)
        raise
    total = len(tree_nodes)
    logger.info("Znalezione %d węzłów AST", total)

    # Etap 2: zbieranie kontekstów callbacków Action3 (postęp w action3.py)
    logger.debug("Rozpoczynam zbieranie kontekstów callbacków Action3")
    switch_callback_contexts = _collect_switch_callback_contexts(tree_nodes)
    switch_callback_names = _collect_switch_callback_names(tree_nodes)
    object_callback_names = _collect_object_callback_names(tree_nodes)
    object_new_names = _build_object_new_names(tree_nodes, object_callback_names)
    switch_naming_diagnostics = _collect_switch_naming_diagnostics(
        tree_nodes, switch_callback_names, object_new_names
    )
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
    house_graphics_data = _build_house_graphics_data(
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
        args = get_arguments(node)
        if _feature(args.get("feature", "UNKNOWN")) != "FEAT_INDUSTRIES":
            continue
        industry_id = args.get("id")
        if not isinstance(industry_id, int) or isinstance(industry_id, bool):
            continue
        props_node = next(
            (
                keyword.value
                for keyword in node.call.keywords
                if keyword.arg == "props"
            ),
            None,
        )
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
            decoded = _decode_industry_cargos(production_value, 2, 2)
            if decoded is not None:
                production_cargo_ids = decoded
        if acceptance_value is not None:
            decoded = _decode_industry_cargos(acceptance_value, 4, 3)
            if decoded is not None:
                acceptance_cargo_ids = decoded
        new_props = {
            "production_cargo_ids": production_cargo_ids,
            "acceptance_cargo_ids": acceptance_cargo_ids,
        }
        industry_cargos[industry_id] = _merge_object_properties(
            industry_cargos.get(industry_id), new_props
        )

    # Callback-to-industry linkage: build the graph once and memoize one
    # analysis per node instead of per-Action3 exploration.
    (
        callback_diagnostics,
        industry_to_callback_paths,
        callback_to_industry_paths,
        industry_unresolved,
        name_to_industry,
        callback_ref_ids,
    ) = _build_production_callback_links(
        tree_nodes, action2_nodes_by_name, action2_by_ref_id
    )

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

        counts[node.kind] = counts.get(node.kind, 0) + 1

        # Obsługa pary ModifySprites + ExtendedSpriteLayout.
        if (
            node.kind == "ModifySprites"
            and index < total
            and tree_nodes[index].kind == "ExtendedSpriteLayout"
        ):
            modify_args = []
            for arg in node.call.args:
                value = _literal(arg)
                if value is None:
                    value = ast.unparse(arg)
                modify_args.append(value)

            modify_sprites: list[dict] | None = None
            if modify_args and isinstance(modify_args[0], list):
                modify_sprites = [
                    m for m in modify_args[0] if isinstance(m, dict)
                ]

            chunk = generate_node(
                tree_nodes[index],
                tree_nodes,
                switch_callback_contexts,
                declared_items,
                cargo_labels=cargo_table_obj,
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
            consumed_node_indices.add(index)
        # Obsługa pary ModifySprites + ReplaceOldSprites (offset == 3).
        elif (
            node.kind == "ModifySprites"
            and index < total
            and tree_nodes[index].kind == "ReplaceOldSprites"
        ):
            consumed_node_indices.add(index)  # 0-based: skip the paired node
            chunk = _modify_sprites_replace_pair(
                node, tree_nodes[index], tree_nodes
            )
        else:
            chunk = generate_node(
                node,
                tree_nodes,
                switch_callback_contexts,
                declared_items,
                cargo_labels=cargo_table_obj,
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
        if chunk:
            chunks.append(chunk)

        if node.kind in sprite_kinds:
            if chunk and "TODO" not in chunk:
                sprite_ok += 1
            else:
                sprite_fail += 1

        if index % 50 == 0 or index == total:
            progress.tick(
                index,
                f"{node.kind} (name={node.name}) "
                f"sprites: ok={sprite_ok} failed={sprite_fail}",
            )

        index += 1

    logger.info("Wygenerowano %d fragmentów NML", len(chunks))

    # Zapisz wyjście
    header = [
        "/// Generated by grf2nml-starter",
        "/// This is a partial conversion. Review every TODO before compiling.",
        "",
    ]
    output = "\n".join(header + chunks) + "\n"
    Path(output_path).write_bytes(output.encode("utf-8"))

    logger.info("Zapisano wynik do: %s", output_path)
    print(f"Saved: {output_path}")
    print("Recognized constructs:")
    for kind, count in sorted(counts.items()):
        print(f"  {kind}: {count}")
    print(f"Sprites: ok={sprite_ok} failed={sprite_fail}")

    # Opcjonalny podział wygenerowanego PNML na pliki per-obiekt (--split).
    if split_dir is not None:
        logger.info("Rozpoczynam podział PNML do katalogu: %s", split_dir)
        split_ctx = split_module.build_split_context(
            tree_nodes=tree_nodes,
            action2_nodes_by_name=action2_nodes_by_name,
            action2_by_ref_id=action2_by_ref_id,
            switch_callback_names=switch_callback_names,
            object_new_names=object_new_names,
            switch_naming_diagnostics=switch_naming_diagnostics,
            house_graphics_data=house_graphics_data,
            cargo_labels=cargo_table_obj,
            size_config=size_overrides,
            sprite_index=sprite_index,
            sorted_sprites=sorted_sprites,
            label_sprite_map=label_sprite_map,
            industry_cargos=industry_cargos,
            name_to_industry=name_to_industry,
            production_callback_diagnostics=production_callback_diagnostics,
            node_chunks=node_chunks,
        )
        file_contents = split_module.generate_split_files(tree_nodes, split_ctx)
        all_pnml = split_module.generate_all_pnml(file_contents)
        if all_pnml:
            file_contents["all.pnml"] = all_pnml
        manifest_path = Path(split_dir) / ".grf2nml_split_manifest"
        previous_manifest: set[str] | None = None
        if manifest_path.exists():
            try:
                previous_manifest = set(
                    manifest_path.read_text(encoding="utf-8").splitlines()
                )
            except OSError:
                previous_manifest = None
        generated = split_module.write_split_output(
            split_dir, file_contents, previous_manifest=previous_manifest
        )
        try:
            manifest_path.write_text(
                "\n".join(sorted(generated)) + "\n", encoding="utf-8"
            )
        except OSError:
            pass
        logger.info(
            "Zapisano %d plików podziału w katalogu: %s",
            len(file_contents), split_dir,
        )
