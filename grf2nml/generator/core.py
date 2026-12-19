"""Rozdyspetchowanie generowania NML dla poszczególnych typów węzłów."""

from .action3 import _collect_switch_callback_contexts, generate_action3
from .comments import generate_comment, generate_stub
from .defines import _prior_declared_items, generate_define, generate_industry_production_callback
from ..parser import Node
from .random_switches import generate_random_switch
from .sprites import (
    generate_action1,
    generate_replace_old_sprites,
    generate_sprite_layout,
)
from .switches import generate_switch


def generate_node(
    node: Node,
    all_nodes: list[Node],
    switch_callback_contexts: dict[str, dict[str, str]] | None = None,
    declared_items: set[tuple[str, str]] | None = None,
    cargo_labels=None,
) -> str:
    kind = node.kind

    if kind == "Comment":
        return generate_comment(node)

    if kind == "Define":
        return generate_define(node, declared_items, cargo_labels)

    if kind == "Action3":
        item_set = (
            declared_items
            if declared_items is not None
            else (_prior_declared_items(node, all_nodes) if all_nodes is not None else None)
        )
        return generate_action3(node, all_nodes, item_set)

    if kind == "Switch":
        if switch_callback_contexts is None and any(
            candidate.kind == "Action3" for candidate in all_nodes
        ):
            switch_callback_contexts = _collect_switch_callback_contexts(
                all_nodes
            )
        contexts = None
        if switch_callback_contexts and node.name:
            contexts = switch_callback_contexts.get(node.name)
        return generate_switch(node, contexts, cargo_labels)

    if kind == "RandomSwitch":
        return generate_random_switch(node)

    if kind == "Action1":
        return generate_action1(node, all_nodes)

    if kind in {"FileSprite", "ImageFile"}:
        return ""

    if kind in {"BasicSpriteLayout", "ExtendedSpriteLayout", "SpriteLayout"}:
        return generate_sprite_layout(node, all_nodes)

    if kind == "ReplaceOldSprites":
        return generate_replace_old_sprites(node, all_nodes)

    if kind == "IndustryProductionCallback":
        return generate_industry_production_callback(node, cargo_labels)

    return generate_stub(node, reason=f"no generator for kind '{kind}'")
