"""Rozdyspetchowanie generowania NML dla poszczególnych typów węzłów."""

from .action3 import (
    _collect_switch_callback_contexts,
    _collect_switch_callback_names,
    _collect_switch_naming_diagnostics,
    generate_action3,
)
from .action79 import (
    build_label_sprite_map,
    build_sprite_index,
    generate_if_action,
    generate_label_action,
    sorted_sprite_numbers,
)
from .comments import generate_comment, generate_stub
from .defines import _prior_declared_items, generate_define, generate_define_multiple, generate_compute_parameters, generate_industry_production_callback, generate_set_description
from .error_messages import generate_error_message
from ..parser import Node
from .random_switches import generate_random_switch
from .references import build_action2_maps
from .variable_sizes import resolve_size_override_set
from .sprites import (
    generate_action1,
    generate_replace_old_sprites,
    generate_sprite_layout,
    generate_spriteset_for_layout,
)
from .switches import generate_switch


def _determinable_industry_cargo_ids(
    industry_cargos: dict[int, dict[str, list[int]] | None] | None,
) -> tuple[list[int] | None, list[int] | None]:
    """Return cargo ID lists for a shared industry switch.

    Cargo tokens are only unambiguous when the GRF defines exactly one
    industry that supplies both acceptance and production cargo lists;
    otherwise the switch may serve multiple industries and the tokens
    must remain placeholders.
    """
    if not industry_cargos or len(industry_cargos) != 1:
        return None, None
    info = next(iter(industry_cargos.values()))
    if not info:
        return None, None
    return info.get("acceptance_cargo_ids"), info.get("production_cargo_ids")


def generate_node(
    node: Node,
    all_nodes: list[Node],
    switch_callback_contexts: dict[str, dict[str, str]] | None = None,
    declared_items: set[tuple[str, str]] | None = None,
    cargo_labels=None,
    action2_nodes_by_name: dict[str, Node] | None = None,
    action2_by_ref_id: dict[int, list[str]] | None = None,
    size_config=None,
    switch_callback_names: dict[str, frozenset[str | None]] | None = None,
    object_new_names: dict[str, str] | None = None,
    switch_naming_diagnostics: dict[str, str] | None = None,
    sprite_index: dict[int, int] | None = None,
    sorted_sprites: list[int] | None = None,
    label_sprite_map: dict[int, int] | None = None,
    consumed_sprites: set[int] | None = None,
    node_index: int | None = None,
    consumed_node_indices: set[int] | None = None,
    industry_cargos: dict[int, dict[str, list[int]] | None] | None = None,
    name_to_industry: dict[str, int] | None = None,
    production_callback_diagnostics: dict[str, object] | None = None,
    modify_sprites: list[dict] | None = None,
    house_graphics_data: tuple[
        dict[int, tuple[int, str]],
        dict[int, list[tuple[str, str]]],
    ] | None = None,
    house_graphics_emitted: set[int] | None = None,
) -> str:
    from .comments import generate_stub

    kind = node.kind
    size_overrides = resolve_size_override_set(size_config)

    if (
        consumed_node_indices is not None
        and node_index is not None
        and node_index in consumed_node_indices
    ):
        return ""

    if action2_nodes_by_name is None or action2_by_ref_id is None:
        if all_nodes is not None:
            action2_nodes_by_name, action2_by_ref_id = build_action2_maps(
                all_nodes
            )
        else:
            action2_nodes_by_name = None
            action2_by_ref_id = None

    node_sprite = node.sprite_number

    if kind == "Comment":
        return generate_comment(node)

    if kind == "GLOBAL_VAR":
        return generate_stub(
            node, reason=f"{kind} does not generate an NML item"
        )

    if kind == "DefineStrings":
        return ""

    if kind == "ErrorMessage":
        if consumed_sprites is not None and node_sprite is not None:
            if node_sprite in consumed_sprites:
                return ""
        return generate_error_message(node, all_nodes)

    if kind == "Define":
        return generate_define(node, declared_items, cargo_labels, all_nodes)

    if kind == "DefineMultiple":
        return generate_define_multiple(node, declared_items, cargo_labels, all_nodes)

    if kind == "ComputeParameters":
        return generate_compute_parameters(node)

    if kind == "SetDescription":
        return generate_set_description(node)

    if kind == "Action3":
        item_set = (
            declared_items
            if declared_items is not None
            else (_prior_declared_items(node, all_nodes) if all_nodes is not None else None)
        )
        return generate_action3(
            node,
            all_nodes,
            item_set,
            action2_nodes_by_name,
            action2_by_ref_id,
            object_new_names=object_new_names,
            house_graphics_data=house_graphics_data,
            house_graphics_emitted=house_graphics_emitted,
        )

    if kind == "Switch":
        if switch_callback_contexts is None and any(
            candidate.kind == "Action3" for candidate in all_nodes
        ):
            switch_callback_contexts = _collect_switch_callback_contexts(
                all_nodes
            )
        if switch_callback_names is None and any(
            candidate.kind == "Action3" for candidate in all_nodes
        ):
            switch_callback_names = _collect_switch_callback_names(all_nodes)
        if switch_naming_diagnostics is None:
            switch_naming_diagnostics = _collect_switch_naming_diagnostics(
                all_nodes, switch_callback_names, object_new_names
            )
        contexts = None
        if switch_callback_contexts and node.name:
            contexts = switch_callback_contexts.get(node.name)
        callback_names = None
        if switch_callback_names and node.name:
            raw_names = switch_callback_names.get(node.name)
            if raw_names is not None and None not in raw_names:
                callback_names = frozenset(raw_names)
        acceptance_cargo_ids, production_cargo_ids = _determinable_industry_cargo_ids(
            industry_cargos
        )
        return generate_switch(
            node,
            contexts,
            cargo_labels,
            action2_nodes_by_name,
            action2_by_ref_id,
            size_config=size_overrides,
            callback_names=callback_names,
            object_new_names=object_new_names,
            naming_diagnostics=switch_naming_diagnostics,
            acceptance_cargo_ids=acceptance_cargo_ids,
            production_cargo_ids=production_cargo_ids,
        )

    if kind == "RandomSwitch":
        return generate_random_switch(
            node,
            action2_nodes_by_name,
            action2_by_ref_id,
            size_config=size_overrides,
            switch_callback_names=switch_callback_names,
            object_new_names=object_new_names,
        )

    if kind == "Action1":
        return generate_action1(node, all_nodes)

    if kind in {"FileSprite", "ImageFile"}:
        return ""

    if kind in {"BasicSpriteLayout", "ExtendedSpriteLayout", "SpriteLayout"}:
        return generate_sprite_layout(
            node,
            all_nodes,
            object_new_names=object_new_names,
            modify_sprites=modify_sprites,
        )

    if kind == "ReplaceOldSprites":
        return generate_replace_old_sprites(node, all_nodes)

    if kind == "IndustryProductionCallback":
        industry_id = (
            name_to_industry.get(node.name)
            if name_to_industry is not None and node.name is not None
            else None
        )
        cargo_info = (
            industry_cargos.get(industry_id)
            if industry_id is not None and industry_cargos is not None
            else None
        )
        production_cargo_ids = (
            cargo_info.get("production_cargo_ids") if cargo_info else None
        )
        acceptance_cargo_ids = (
            cargo_info.get("acceptance_cargo_ids") if cargo_info else None
        )
        industry_present = (
            industry_cargos is not None and len(industry_cargos) > 0
        )
        return generate_industry_production_callback(
            node,
            cargo_labels,
            production_cargo_ids=production_cargo_ids,
            acceptance_cargo_ids=acceptance_cargo_ids,
            industry_present=industry_present,
            industry_id=industry_id,
            production_callback_diagnostics=production_callback_diagnostics,
        )

    if kind == "If":
        if consumed_sprites is not None and node_sprite is not None:
            if node_sprite in consumed_sprites:
                return ""
        if sprite_index is None:
            sprite_index = build_sprite_index(all_nodes) if all_nodes else {}
        if sorted_sprites is None:
            sorted_sprites = sorted_sprite_numbers(all_nodes) if all_nodes else []
        if label_sprite_map is None:
            label_sprite_map = build_label_sprite_map(all_nodes) if all_nodes else {}
        if consumed_sprites is None:
            consumed_sprites = set()
        return generate_if_action(
            node,
            all_nodes,
            sprite_index,
            sorted_sprites,
            label_sprite_map,
            consumed_sprites,
            node_sprite,
            node_index=node_index,
            consumed_node_indices=consumed_node_indices,
            switch_callback_contexts=switch_callback_contexts,
            declared_items=declared_items,
            cargo_labels=cargo_labels,
            action2_nodes_by_name=action2_nodes_by_name,
            action2_by_ref_id=action2_by_ref_id,
            size_config=size_overrides,
            switch_callback_names=switch_callback_names,
            object_new_names=object_new_names,
        )

    if kind == "Label":
        if consumed_sprites is not None and node_sprite is not None:
            if node_sprite in consumed_sprites:
                return ""
        return generate_label_action(node)

    if kind == "SpriteSet":
        return ""

    if kind == "GenericSpriteLayout":
        return generate_spriteset_for_layout(node, all_nodes)

    return generate_stub(node, reason=f"no generator for kind '{kind}'")
