"""Wspólne rozwiązywanie referencji do obiektów Action2."""

import ast
from typing import Mapping

from ..parser import Node
from .ast_helpers import _ast_integer

ACTION2_KINDS = frozenset({"Switch", "RandomSwitch", "GenericSpriteLayout"})

# Every object kind that can be referenced from another object's ranges/default
# (and, for switches/layouts, from a code expression).  Layouts are part of the
# reference graph even though they are not Action2 nodes: a dispatcher may point
# at a layout, and the layout may reference further switches, so callback context
# has to be propagated through layouts as well.
REFERENCEABLE_KINDS = frozenset(
    {
        "Switch",
        "RandomSwitch",
        "BasicSpriteLayout",
        "ExtendedSpriteLayout",
        "SpriteLayout",
        "GenericSpriteLayout",
        "Action1",
    }
)


def is_referenceable_node(node: Node) -> bool:
    return node.kind in REFERENCEABLE_KINDS


def node_ref_id(node: Node) -> int | None:
    for keyword in node.call.keywords:
        if keyword.arg == "ref_id":
            return _ast_integer(keyword.value)
    return None


def is_action2_node(node: Node) -> bool:
    return node.kind in ACTION2_KINDS


def node_action2_ref_id(node: Node) -> int | None:
    if not is_action2_node(node):
        return None
    for keyword in node.call.keywords:
        if keyword.arg == "ref_id":
            return _ast_integer(keyword.value)
    return None


def build_action2_maps(
    all_nodes: list[Node],
) -> tuple[dict[str, Node], dict[int, list[str]]]:
    nodes_by_name = {
        candidate.name: candidate
        for candidate in all_nodes
        if candidate.name is not None
    }
    nodes_by_ref_id: dict[int, list[str]] = {}
    for candidate in all_nodes:
        ref_id = node_action2_ref_id(candidate)
        if ref_id is not None and candidate.name is not None:
            nodes_by_ref_id.setdefault(ref_id, []).append(candidate.name)
    return nodes_by_name, nodes_by_ref_id


def build_reference_maps(
    all_nodes: list[Node],
) -> tuple[dict[str, Node], dict[int, list[str]]]:
    """Build name/ref_id maps for every referenceable object, including layouts.

    Unlike :func:`build_action2_maps` this does not restrict entries to
    Action2 nodes, so dispatchers can point at layouts and the walk can continue
    through them.
    """
    nodes_by_name = {
        candidate.name: candidate
        for candidate in all_nodes
        if candidate.name is not None
    }
    nodes_by_ref_id: dict[int, list[str]] = {}
    for candidate in all_nodes:
        if candidate.name is None or not is_referenceable_node(candidate):
            continue
        ref_id = node_ref_id(candidate)
        if ref_id is not None:
            nodes_by_ref_id.setdefault(ref_id, []).append(candidate.name)
    return nodes_by_name, nodes_by_ref_id


def resolve_reference_name(
    value: ast.AST,
    nodes_by_name: Mapping[str, Node] | None,
    nodes_by_ref_id: Mapping[int, list[str]] | None,
) -> str | None:
    """Resolve a reference to any referenceable object (switch, rswitch, layout)."""
    if nodes_by_name is None or nodes_by_ref_id is None:
        return None

    if isinstance(value, ast.Name):
        target = nodes_by_name.get(value.id)
        if target is not None and is_referenceable_node(target):
            return value.id
        return None

    if (
        isinstance(value, ast.Call)
        and isinstance(value.func, ast.Name)
        and value.func.id == "Ref"
        and len(value.args) == 1
    ):
        ref_id = _ast_integer(value.args[0])
        if ref_id is None:
            return None
        matches = nodes_by_ref_id.get(ref_id, [])
        if len(matches) == 1:
            return matches[0]
        return None

    return None


def resolve_action2_name(
    value: ast.AST,
    nodes_by_name: Mapping[str, Node] | None,
    action2_by_ref_id: Mapping[int, list[str]] | None,
) -> str | None:
    if nodes_by_name is None or action2_by_ref_id is None:
        return None

    if isinstance(value, ast.Name):
        target = nodes_by_name.get(value.id)
        if target is not None and is_action2_node(target):
            return value.id
        return None

    if (
        isinstance(value, ast.Call)
        and isinstance(value.func, ast.Name)
        and value.func.id == "Ref"
        and len(value.args) == 1
    ):
        ref_id = _ast_integer(value.args[0])
        if ref_id is None:
            return None
        matches = action2_by_ref_id.get(ref_id, [])
        if len(matches) == 1:
            return matches[0]
        return None

    return None