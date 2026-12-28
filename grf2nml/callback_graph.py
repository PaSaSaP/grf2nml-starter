"""Analysis of Action2 callback graphs used to link production callbacks.

This module is a pure move of former converter.py helpers: ``_resolve_target_name``
and the callback-analysis cluster. Public behavior is unchanged.
"""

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
