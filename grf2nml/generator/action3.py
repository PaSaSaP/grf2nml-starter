"""Generowanie konstrukcji Action3 (graphics / callback binding)."""

import ast
import logging
import re

from .ast_helpers import _ast_integer
from .callback_results import apply_callback_return_codes
from .comments import _feature, _mark_generator_comments, generate_stub
from .constants import ACTION3_FEATURE_NAMES, CALLBACK_VARIABLE_CONSTANT_CONTEXTS
from .defines import _build_house_slave_map, _format_item_header
from .defines import _build_house_slave_map, _format_item_header
from .loader import ACTION3_CALLBACK_NAMES, INDUSTRY_CALLBACK_NAMES
from .references import (
    build_action2_maps,
    build_reference_maps,
    is_referenceable_node,
    resolve_action2_name,
    resolve_reference_name,
)
from ..project_logging import get_logger, Progress
from ..parser import Node, get_arguments
from .switches import _switch_range_bounds

logger = get_logger("action3")


def _action3_target(
    value: ast.AST,
    nodes_by_name: dict[str, Node],
    action2_by_ref_id: dict[int, list[str]],
    object_new_names: dict[str, str] | None = None,
) -> str:
    target_name = resolve_action2_name(
        value, nodes_by_name, action2_by_ref_id
    )
    if target_name is not None:
        if object_new_names and target_name in object_new_names:
            target_name = object_new_names[target_name]
        return f"{target_name};"

    if isinstance(value, ast.Name):
        return f"// TODO: Unresolved Action2 switch reference {value.id!r}"

    if isinstance(value, ast.Call) and isinstance(value.func, ast.Name):
        if value.func.id == "CB" and len(value.args) == 1:
            return f"return {ast.unparse(value.args[0])};"
        if value.func.id == "Ref" and len(value.args) == 1:
            return (
                f"// TODO: Cannot resolve Action2 Ref({ast.unparse(value.args[0])}) "
                "to a unique Action2"
            )
        return f"// TODO: Unsupported Action3 target {ast.unparse(value)}"

    if isinstance(value, ast.Constant) and isinstance(value.value, int):
        return f"return {value.value};"
    return f"// TODO: Unsupported Action3 target {ast.unparse(value)}"


def _is_current_callback_expression(code: object) -> bool:
    if not isinstance(code, str):
        return False
    try:
        expression = ast.parse(code, mode="eval").body
    except SyntaxError:
        return False

    def is_callback_name(node: ast.AST) -> bool:
        return isinstance(node, ast.Name) and node.id in {
            "current_callback",
            "current_callback_byte",
        }

    if is_callback_name(expression):
        return True
    if (
        isinstance(expression, ast.Call)
        and isinstance(expression.func, ast.Name)
        and expression.func.id == "getbits"
        and len(expression.args) == 3
        and is_callback_name(expression.args[0])
        and _ast_integer(expression.args[1]) == 0
        and _ast_integer(expression.args[2]) == 8
    ):
        return True
    if (
        isinstance(expression, ast.Call)
        and isinstance(expression.func, ast.Name)
        and expression.func.id == "var"
        and len(expression.args) == 1
        and _ast_integer(expression.args[0]) == 0x0C
        and all(
            (
                keyword.arg == "shift"
                and _ast_integer(keyword.value) == 0
            )
            or (
                keyword.arg == "and"
                and _ast_integer(keyword.value) in {0xFF, 0xFFFF}
            )
            for keyword in expression.keywords
        )
    ):
        return True
    return False


def _action3_dispatcher(
    action3: Node,
    feature: str,
    nodes_by_name: dict[str, Node],
) -> tuple[str, list[tuple[ast.AST, ast.AST]], ast.AST | None] | None:
    default_node = next(
        (keyword.value for keyword in action3.call.keywords if keyword.arg == "default"),
        None,
    )
    if not isinstance(default_node, ast.Name):
        return None
    dispatcher = nodes_by_name.get(default_node.id)
    if dispatcher is None or dispatcher.kind != "Switch":
        return None
    dispatcher_args = get_arguments(dispatcher)
    if (
        _feature(dispatcher_args.get("feature", "UNKNOWN")) != feature
        or not _is_current_callback_expression(dispatcher_args.get("code"))
    ):
        return None

    ranges_node = next(
        (keyword.value for keyword in dispatcher.call.keywords if keyword.arg == "ranges"),
        None,
    )
    dispatcher_default = next(
        (
            keyword.value
            for keyword in dispatcher.call.keywords
            if keyword.arg == "default"
        ),
        None,
    )
    if not isinstance(ranges_node, ast.Dict):
        return default_node.id, [], dispatcher_default

    ranges = []
    for key_node, value_node in zip(ranges_node.keys, ranges_node.values):
        if key_node is not None:
            ranges.append((key_node, value_node))
    return default_node.id, ranges, dispatcher_default


def _generate_feature_action3(
    node: Node,
    args: dict[str, object],
    feature: str,
    dispatcher: tuple[
        str,
        list[tuple[ast.AST, ast.AST]],
        ast.AST | None,
    ]
    | None,
    callback_names: dict[int, str | None],
    nodes_by_name: dict[str, Node],
    action2_by_ref_id: dict[int, list[str]],
    declared_items: set[tuple[str, str]] | None = None,
    object_new_names: dict[str, str] | None = None,
    only_id: int | None = None,
) -> str:
    ids = args.get("ids", [])
    if not isinstance(ids, (list, tuple)) or not ids:
        return f"/// TODO: {feature} Action3 has no decodable IDs"

    default_node = next(
        (keyword.value for keyword in node.call.keywords if keyword.arg == "default"),
        None,
    )
    default_target = (
        _action3_target(
            default_node,
            nodes_by_name,
            action2_by_ref_id,
            object_new_names,
        )
        if default_node is not None
        else f"// TODO: {feature} Action3 has no default target"
    )
    lines = []
    for item_id in ids:
        if not isinstance(item_id, int) or isinstance(item_id, bool):
            lines.append(f"// TODO: Cannot decode {feature} item ID {item_id!r}")
            continue
        if only_id is not None and item_id != only_id:
            continue

        if feature == "FEAT_INDUSTRYTILES":
            item_name = f"industry_tile_{item_id}"
        elif feature == "FEAT_HOUSES":
            item_name = f"house_{item_id}"
        else:
            item_name = f"item_{item_id}"
        lines.extend(
            [
                _format_item_header(feature, item_name, item_id, declared_items),
                "    graphics {",
            ]
        )
        if args.get("wagon_override") is True:
            lines.append(f"        // TODO: {feature} wagon overrides are unsupported")
        if args.get("maps") not in ({}, None):
            lines.append(f"        // TODO: {feature} Action3 maps are unsupported")

        if dispatcher is None:
            if default_target.startswith("// TODO:"):
                lines.append(f"        {default_target}")
            elif feature == "FEAT_INDUSTRIES":
                lines.append(f"        produce_256_ticks: {default_target}")
            else:
                lines.append(f"        default: {default_target}")
        else:
            dispatcher_name, callback_ranges, dispatcher_default = dispatcher
            lines.append(
                f"        // Callback entries expanded from Action2 dispatcher "
                f"{dispatcher_name}."
            )
            for key_node, target_node in callback_ranges:
                callback_id = _ast_integer(key_node)
                if callback_id is None:
                    lines.append(
                        "        // TODO: Unsupported callback range "
                        f"{ast.unparse(key_node)}"
                    )
                    continue
                callback_name = callback_names.get(callback_id)
                if callback_name is None:
                    lines.append(
                        f"        // TODO: No unique NML callback name for "
                        f"{feature} callback ID 0x{callback_id:X}"
                    )
                    continue
                callback_target = _action3_target(
                    target_node,
                    nodes_by_name,
                    action2_by_ref_id,
                    object_new_names,
                )
                callback_target = apply_callback_return_codes(
                    callback_target, {callback_name}
                )
                lines.append(f"        {callback_name}: {callback_target}")
            if dispatcher_default is not None:
                item_default = _action3_target(
                    dispatcher_default,
                    nodes_by_name,
                    action2_by_ref_id,
                    object_new_names,
                )
                if (
                    feature == "FEAT_INDUSTRIES"
                    and not any(
                        _ast_integer(key_node) == 0
                        for key_node, _ in callback_ranges
                    )
                ):
                    lines.append(f"        produce_256_ticks: {item_default}")
                else:
                    lines.append(f"        default: {item_default}")

        lines.extend(["    }", "}"])
    return _mark_generator_comments("\n".join(lines))


class HouseGraphicsConflictError(ValueError):
    """Raised when a slave default would overwrite a master graphics slot."""


def _build_house_graphics_data(
    all_nodes: list[Node],
    nodes_by_name: dict[str, Node],
    action2_by_ref_id: dict[int, list[str]],
    object_new_names: dict[str, str] | None,
) -> tuple[dict[int, tuple[int, str]], dict[int, list[tuple[str, str]]]]:
    """Build slave mappings and per-ID graphics entries for FEAT_HOUSES.

    Entries are kept as ordered ``(callback, target)`` pairs, mirroring the
    lines that :func:`_generate_feature_action3` would emit. This lets slave
    defaults be merged into a master block without touching generated text.
    """
    slave_map = _build_house_slave_map(all_nodes)
    entries: dict[int, list[tuple[str, str]]] = {}
    callback_names = ACTION3_CALLBACK_NAMES.get("FEAT_HOUSES", {})

    for node in all_nodes:
        if node.kind != "Action3":
            continue
        args = get_arguments(node)
        if _feature(args.get("feature", "UNKNOWN")) != "FEAT_HOUSES":
            continue
        ids = args.get("ids", [])
        if not isinstance(ids, (list, tuple)) or not ids:
            continue

        dispatcher = _action3_dispatcher(node, "FEAT_HOUSES", nodes_by_name)
        per_id: list[tuple[str, str]] = []
        if args.get("wagon_override") is True:
            per_id.append(
                (
                    "__comment__",
                    "// TODO: FEAT_HOUSES wagon overrides are unsupported",
                )
            )
        if args.get("maps") not in ({}, None):
            per_id.append(
                (
                    "__comment__",
                    "// TODO: FEAT_HOUSES Action3 maps are unsupported",
                )
            )
        if dispatcher is None:
            default_node = next(
                (
                    keyword.value
                    for keyword in node.call.keywords
                    if keyword.arg == "default"
                ),
                None,
            )
            if default_node is None:
                per_id.append(
                    (
                        "__comment__",
                        "// TODO: FEAT_HOUSES Action3 has no default target",
                    )
                )
            else:
                default_target = _action3_target(
                    default_node,
                    nodes_by_name,
                    action2_by_ref_id,
                    object_new_names,
                )
                if default_target.startswith("// TODO:"):
                    per_id.append(("__comment__", default_target))
                else:
                    per_id.append(("default", default_target))
        else:
            dispatcher_name, callback_ranges, dispatcher_default = dispatcher
            per_id.append(
                (
                    "__comment__",
                    f"/// Callback entries expanded from Action2 dispatcher "
                    f"{dispatcher_name}.",
                )
            )
            for key_node, target_node in callback_ranges:
                callback_id = _ast_integer(key_node)
                if callback_id is None:
                    per_id.append(
                        (
                            "__comment__",
                            "// TODO: Unsupported callback range "
                            f"{ast.unparse(key_node)}",
                        )
                    )
                    continue
                callback_name = callback_names.get(callback_id)
                if callback_name is None:
                    per_id.append(
                        (
                            "__comment__",
                            f"// TODO: No unique NML callback name for "
                            f"FEAT_HOUSES callback ID 0x{callback_id:X}",
                        )
                    )
                    continue
                target = _action3_target(
                    target_node,
                    nodes_by_name,
                    action2_by_ref_id,
                    object_new_names,
                )
                target = apply_callback_return_codes(
                    target, {callback_name}
                )
                per_id.append((callback_name, target))
            if dispatcher_default is not None:
                item_default = _action3_target(
                    dispatcher_default,
                    nodes_by_name,
                    action2_by_ref_id,
                    object_new_names,
                )
                per_id.append(("default", item_default))

        for item_id in ids:
            if not isinstance(item_id, int) or isinstance(item_id, bool):
                continue
            existing = entries.get(item_id)
            if existing is None:
                entries[item_id] = list(per_id)
                continue
            existing_keys = {key for key, _ in existing}
            for key, target in per_id:
                if key == "__comment__":
                    continue
                if key in existing_keys:
                    continue
                existing.append((key, target))
                existing_keys.add(key)

    return slave_map, entries


def _build_house_master_block(
    master_id: int,
    entries: dict[int, list[tuple[str, str]]],
    slave_map: dict[int, tuple[int, str]],
    declared_items: set[tuple[str, str]] | None,
    mark_declared: bool = True,
) -> str | None:
    """Build one graphics block for a house master, including slave defaults."""
    master_entries = list(entries.get(master_id, []))
    occupied = {key for key, _ in master_entries if key != "__comment__"}

    slave_defaults: list[tuple[str, str]] = []
    for slave_id, (slave_master, slot) in slave_map.items():
        if slave_master != master_id:
            continue
        slave_entries = entries.get(slave_id, [])
        default_entry = next(
            (entry for entry in slave_entries if entry[0] == "default"),
            None,
        )
        if default_entry is None:
            continue
        if slot in occupied:
            raise HouseGraphicsConflictError(
                f"House graphics conflict: house {master_id} already defines "
                f"{slot}, cannot merge default from house {slave_id}"
            )
        occupied.add(slot)
        slave_defaults.append((slot, default_entry[1]))

    if not master_entries and not slave_defaults:
        return None

    slot_order = {
        "graphics_east": 0,
        "graphics_west": 1,
        "graphics_south": 2,
    }
    slave_defaults.sort(
        key=lambda entry: slot_order.get(entry[0], 99)
    )
    merged = master_entries + slave_defaults

    master_key = ("FEAT_HOUSES", str(master_id))
    if declared_items is not None and master_key in declared_items:
        header = f"item(FEAT_HOUSES, house_{master_id}) {{"
    else:
        header = f"item(FEAT_HOUSES, house_{master_id}, {master_id}) {{"
        if mark_declared and declared_items is not None:
            declared_items.add(master_key)

    lines = [header, "    graphics {"]
    for key, target in merged:
        if key == "__comment__":
            lines.append(f"        {target}")
        else:
            lines.append(f"        {key}: {target}")
    lines.extend(["    }", "}"])
    return "\n".join(lines)


def _generate_house_action3(
    args: dict[str, object],
    declared_items: set[tuple[str, str]] | None,
    slave_map: dict[int, tuple[int, str]],
    entries: dict[int, list[tuple[str, str]]],
    emitted_masters: set[int],
) -> str:
    ids = args.get("ids", [])
    if not isinstance(ids, (list, tuple)) or not ids:
        return "/// TODO: FEAT_HOUSES Action3 has no decodable IDs"

    ordered_masters: list[int] = []
    current_ids = {
        item_id
        for item_id in ids
        if isinstance(item_id, int) and not isinstance(item_id, bool)
    }
    for item_id in ids:
        if not isinstance(item_id, int) or isinstance(item_id, bool):
            continue
        master_id, _ = slave_map.get(item_id, (item_id, None))
        if master_id in emitted_masters or master_id in ordered_masters:
            continue
        ordered_masters.append(master_id)

    chunks: list[str] = []
    for master_id in ordered_masters:
        if master_id in emitted_masters:
            continue
        block = _build_house_master_block(
            master_id,
            entries,
            slave_map,
            declared_items,
            mark_declared=(master_id in current_ids),
        )
        if block is None:
            continue
        emitted_masters.add(master_id)
        chunks.append(block)

    if not chunks:
        return ""
    return _mark_generator_comments("\n".join(chunks))


def _generate_cargo_action3(
    node: Node,
    args: dict[str, object],
    feature: str,
    nodes_by_name: dict[str, Node],
    action2_by_ref_id: dict[int, list[str]],
    declared_items: set[tuple[str, str]] | None = None,
    object_new_names: dict[str, str] | None = None,
    only_id: int | None = None,
) -> str:
    dispatcher = _action3_dispatcher(node, feature, nodes_by_name)
    if dispatcher is not None:
        return _generate_feature_action3(
            node,
            args,
            feature,
            dispatcher,
            ACTION3_CALLBACK_NAMES.get(feature, {}),
            nodes_by_name,
            action2_by_ref_id,
            declared_items,
            object_new_names,
        )

    ids = args.get("ids", [])
    if not isinstance(ids, (list, tuple)) or not ids:
        return f"/// TODO: {feature} Action3 has no decodable IDs"

    default_node = next(
        (
            keyword.value
            for keyword in node.call.keywords
            if keyword.arg == "default"
        ),
        None,
    )
    default_target = (
        _action3_target(
            default_node,
            nodes_by_name,
            action2_by_ref_id,
            object_new_names,
        )
        if default_node is not None
        else f"// TODO: {feature} Action3 has no default target"
    )

    lines: list[str] = []
    for item_id in ids:
        if not isinstance(item_id, int) or isinstance(item_id, bool):
            lines.append(f"// TODO: Cannot decode {feature} item ID {item_id!r}")
            continue
        if only_id is not None and item_id != only_id:
            continue
        if declared_items is not None and (feature, str(item_id)) in declared_items:
            continue
        item_name = f"cargo_{item_id}"
        lines.extend(
            [
                _format_item_header(feature, item_name, item_id, declared_items),
                "    graphics {",
            ]
        )
        if default_target.startswith("// TODO:"):
            lines.append(f"        {default_target}")
        else:
            lines.append(f"        default: {default_target}")
        lines.extend(["    }", "}"])

    if not lines:
        return ""

    return _mark_generator_comments("\n".join(lines))


def generate_action3(
    node: Node,
    all_nodes: list[Node],
    declared_items: set[tuple[str, str]] | None = None,
    action2_nodes_by_name: dict[str, Node] | None = None,
    action2_by_ref_id: dict[int, list[str]] | None = None,
    object_new_names: dict[str, str] | None = None,
    house_graphics_data: tuple[
        dict[int, tuple[int, str]],
        dict[int, list[tuple[str, str]]],
    ] | None = None,
    house_graphics_emitted: set[int] | None = None,
    only_item_id: int | None = None,
) -> str:
    if action2_nodes_by_name is None or action2_by_ref_id is None:
        action2_nodes_by_name, action2_by_ref_id = build_action2_maps(all_nodes)
    nodes_by_name = action2_nodes_by_name

    feature_node = next(
        (keyword.value for keyword in node.call.keywords if keyword.arg == "feature"),
        None,
    )
    if feature_node is None:
        return generate_stub(node)

    args = get_arguments(node)
    feature = _feature(args.get("feature", "UNKNOWN"))
    if feature == "FEAT_HOUSES":
        if house_graphics_data is None:
            house_graphics_data = _build_house_graphics_data(
                all_nodes,
                nodes_by_name,
                action2_by_ref_id,
                object_new_names,
            )
        slave_map, entries = house_graphics_data
        if house_graphics_emitted is None:
            house_graphics_emitted = set()
        return _generate_house_action3(
            args,
            declared_items,
            slave_map,
            entries,
            house_graphics_emitted,
        )
    if feature == "FEAT_INDUSTRYTILES":
        dispatcher = _action3_dispatcher(
            node,
            feature,
            nodes_by_name,
        )
        return _generate_feature_action3(
            node,
            args,
            feature,
            dispatcher,
            ACTION3_CALLBACK_NAMES.get(feature, {}),
            nodes_by_name,
            action2_by_ref_id,
            declared_items,
            object_new_names,
            only_id=only_item_id,
        )
    if feature == "FEAT_CARGOS":
        return _generate_cargo_action3(
            node,
            args,
            feature,
            nodes_by_name,
            action2_by_ref_id,
            declared_items,
            object_new_names,
            only_id=only_item_id,
        )
    if feature not in ACTION3_FEATURE_NAMES.values():
        return generate_stub(node)

    callback_names = ACTION3_CALLBACK_NAMES.get(feature, {})

    dispatcher = _action3_dispatcher(
        node,
        feature,
        nodes_by_name,
    )
    if feature != "FEAT_INDUSTRIES":
        return _generate_feature_action3(
            node,
            args,
            feature,
            dispatcher,
            callback_names,
            nodes_by_name,
            action2_by_ref_id,
            declared_items,
            object_new_names,
            only_id=only_item_id,
        )
    ids = args.get("ids", [])
    if not isinstance(ids, (list, tuple)) or not ids:
        return "/// TODO: Industry Action3 has no decodable IDs"
    lines = []
    default_node = next(
        (
            keyword.value
            for keyword in node.call.keywords
            if keyword.arg == "default"
        ),
        None,
    )
    if dispatcher is not None:
        dispatcher_name, callback_ranges, dispatcher_default = dispatcher

    for industry_id in ids:
        if not isinstance(industry_id, int) or isinstance(industry_id, bool):
            lines.append(f"// TODO: Cannot decode industry ID {industry_id!r}")
            continue
        if only_item_id is not None and industry_id != only_item_id:
            continue

        lines.extend(
            [
                "// This item maps callback bindings from the original Action3.",
                _format_item_header(
                    "FEAT_INDUSTRIES",
                    f"industry_{industry_id}",
                    industry_id,
                    declared_items,
                ),
                "    graphics {",
            ]
        )
        if args.get("wagon_override") is True:
            lines.append("        // TODO: Industry wagon overrides are unsupported")
        if args.get("maps") not in ({}, None):
            lines.append("        // TODO: Industry Action3 maps are unsupported")

        if dispatcher is not None:
            lines.append(
                f"        // Callback entries expanded from Action2 dispatcher "
                f"{dispatcher_name}."
            )
            for key_node, target_node in callback_ranges:
                callback_id = _ast_integer(key_node)
                if callback_id is None:
                    lines.append(
                        "        // TODO: Unsupported callback range "
                        f"{ast.unparse(key_node)}"
                    )
                    continue
                callback_name = INDUSTRY_CALLBACK_NAMES.get(callback_id)
                if callback_name is None:
                    lines.append(
                        f"        // TODO: No unique NML callback name for "
                        f"industry callback ID 0x{callback_id:X}"
                    )
                    continue
                target = _action3_target(
                    target_node,
                    nodes_by_name,
                    action2_by_ref_id,
                    object_new_names,
                )
                target = apply_callback_return_codes(target, {callback_name})
                lines.append(f"        {callback_name}: {target}")

            if dispatcher_default is not None:
                default_target = _action3_target(
                    dispatcher_default,
                    nodes_by_name,
                    action2_by_ref_id,
                    object_new_names,
                )
                if (
                    feature == "FEAT_INDUSTRIES"
                    and not any(
                        _ast_integer(key_node) == 0
                        for key_node, _ in callback_ranges
                    )
                ):
                    lines.append(f"        produce_256_ticks: {default_target}")
                else:
                    lines.append(f"        default: {default_target}")
        else:
            if default_node is not None:
                default_target = _action3_target(
                    default_node,
                    nodes_by_name,
                    action2_by_ref_id,
                    object_new_names,
                )
                if default_target.startswith("// TODO:"):
                    lines.append(f"        {default_target}")
                else:
                    lines.append(f"        default: {default_target}")
            else:
                lines.append(
                    "        // TODO: Cannot resolve the Action3 callback dispatcher"
                )
        lines.extend(["    }", "}"])

    return _mark_generator_comments("\n".join(lines))


def _reference_targets_in_ast(
    node: ast.AST,
    nodes_by_name: dict[str, Node],
    nodes_by_ref_id: dict[int, list[str]],
):
    for child in ast.walk(node):
        if isinstance(child, ast.Name):
            target = nodes_by_name.get(child.id)
            if target is not None and is_referenceable_node(target):
                yield child.id
        elif (
            isinstance(child, ast.Call)
            and isinstance(child.func, ast.Name)
            and child.func.id == "Ref"
            and len(child.args) == 1
        ):
            ref_id = _ast_integer(child.args[0])
            if ref_id is None:
                continue
            matches = nodes_by_ref_id.get(ref_id, [])
            if len(matches) == 1:
                yield matches[0]


def _parse_eval(text: str) -> ast.AST | None:
    try:
        return ast.parse(text.strip(), mode="eval").body
    except (SyntaxError, ValueError):
        return None


def _reference_targets_in_text(
    text: str,
    nodes_by_name: dict[str, Node],
    nodes_by_ref_id: dict[int, list[str]],
):
    body = _parse_eval(text)
    if body is None:
        return
    yield from _reference_targets_in_ast(body, nodes_by_name, nodes_by_ref_id)


def _ranges_value_nodes(
    ranges_node: ast.AST | str,
) -> list[ast.AST]:
    if isinstance(ranges_node, ast.Dict):
        return list(ranges_node.values)
    if isinstance(ranges_node, str):
        body = _parse_eval(ranges_node)
        if isinstance(body, ast.Dict):
            return list(body.values)
        return [body] if body is not None else []
    return []


def _iter_reference_edges(
    node: Node,
    nodes_by_name: dict[str, Node],
    nodes_by_ref_id: dict[int, list[str]],
    include_code: bool,
):
    """Yield every object referenced by *node* through ranges/default/groups/code.

    ``ranges``/``default`` may be either AST nodes (switches) or source text
    (layouts), so both forms are handled.
    """
    args = get_arguments(node)

    ranges_node = args.get("ranges")
    if ranges_node is not None:
        for value_node in _ranges_value_nodes(ranges_node):
            yield from _reference_targets_in_ast(
                value_node, nodes_by_name, nodes_by_ref_id
            )

    default_node = args.get("default")
    if default_node is not None:
        if isinstance(default_node, str):
            yield from _reference_targets_in_text(
                default_node, nodes_by_name, nodes_by_ref_id
            )
        elif isinstance(default_node, ast.AST):
            yield from _reference_targets_in_ast(
                default_node, nodes_by_name, nodes_by_ref_id
            )

    groups_node = args.get("groups")
    if isinstance(groups_node, ast.List):
        for element in groups_node.elts:
            yield from _reference_targets_in_ast(
                element, nodes_by_name, nodes_by_ref_id
            )
    elif isinstance(groups_node, str):
        body = _parse_eval(groups_node)
        if isinstance(body, ast.List):
            for element in body.elts:
                yield from _reference_targets_in_ast(
                    element, nodes_by_name, nodes_by_ref_id
                )
        elif body is not None:
            yield from _reference_targets_in_ast(
                body, nodes_by_name, nodes_by_ref_id
            )

    if include_code:
        code = _code_from_node(node)
        if code:
            yield from _reference_targets_in_text(
                code, nodes_by_name, nodes_by_ref_id
            )


def _collect_boundary_info(
    all_nodes: list[Node],
    nodes_by_name: dict[str, Node],
    nodes_by_ref_id: dict[int, list[str]],
) -> tuple[dict[str, set[str]], set[str]]:
    """Map dispatcher switches to their callback targets and collect boundaries.

    ``dispatcher_targets`` holds, for every ``current_callback`` dispatcher, the
    switches it points to.  ``boundaries`` are the switches directly referenced
    by an Action3 (its dispatcher plus that dispatcher's targets): context must
    not be carried through plain, non-callback dependencies into them.  A plain
    switch that merely shares a node with a dispatcher chain is not a boundary
    and keeps propagating normally.
    """
    dispatcher_targets: dict[str, set[str]] = {}
    for node in all_nodes:
        if node.kind not in {"Switch", "RandomSwitch"}:
            continue
        args = get_arguments(node)
        if not _is_current_callback_expression(args.get("code")):
            continue
        targets: set[str] = set()
        ranges_node = args.get("ranges")
        for value_node in _ranges_value_nodes(ranges_node):
            target = resolve_reference_name(
                value_node, nodes_by_name, nodes_by_ref_id
            )
            if target is not None:
                targets.add(target)
        default_node = args.get("default")
        if default_node is not None:
            if isinstance(default_node, ast.AST):
                target = resolve_reference_name(
                    default_node, nodes_by_name, nodes_by_ref_id
                )
                if target is not None:
                    targets.add(target)
            elif isinstance(default_node, str):
                parsed = _parse_eval(default_node)
                if isinstance(parsed, ast.AST):
                    target = resolve_reference_name(
                        parsed, nodes_by_name, nodes_by_ref_id
                    )
                    if target is not None:
                        targets.add(target)
        dispatcher_targets[node.name] = targets

    boundaries: set[str] = set()
    for node in all_nodes:
        if node.kind != "Action3":
            continue
        args = get_arguments(node)
        feature = _feature(args.get("feature", "UNKNOWN"))
        dispatcher = _action3_dispatcher(node, feature, nodes_by_name)
        if dispatcher is None:
            continue
        dispatcher_name = dispatcher[0]
        boundaries.add(dispatcher_name)
        boundaries.update(dispatcher_targets.get(dispatcher_name, set()))
    return dispatcher_targets, boundaries


def _collect_contexts_by_node(
    all_nodes: list[Node],
    plan_seeds,
    include_code: bool,
) -> dict[str, list[object]]:
    """Propagate per-Action3 callback contexts through the reference graph.

    ``plan_seeds(action3, nodes_by_name, nodes_by_ref_id)`` returns
    ``(root, context)`` pairs for one Action3.  Contexts are inherited unchanged
    along every reference edge, but an edge into a switch that is directly
    referenced by an Action3 (a context boundary) is only followed when it is a
    callback edge from that Action3's dispatcher.  This stops plain dependencies
    from extending a context beyond the Action3 boundary.
    """
    nodes_by_name, nodes_by_ref_id = build_reference_maps(all_nodes)
    dispatcher_targets, boundaries = _collect_boundary_info(
        all_nodes, nodes_by_name, nodes_by_ref_id
    )
    contexts_by_node: dict[str, list[object]] = {}

    def add(node_name: str, context: object) -> None:
        bucket = contexts_by_node.setdefault(node_name, [])
        if context not in bucket:
            bucket.append(context)

    def walk(root_name: str, context: object) -> None:
        stack = [(root_name, context)]
        visited: set[str] = set()
        while stack:
            current, current_context = stack.pop()
            if current in visited:
                continue
            visited.add(current)
            add(current, current_context)
            candidate = nodes_by_name.get(current)
            if candidate is None:
                continue
            for target in _iter_reference_edges(
                candidate, nodes_by_name, nodes_by_ref_id, include_code
            ):
                if target in boundaries and target in dispatcher_targets:
                    # Plain (non-callback) dependency into a dispatcher
                    # boundary must not carry context into it.
                    if target not in dispatcher_targets.get(current, set()):
                        continue
                stack.append((target, current_context))

    for node in all_nodes:
        if node.kind != "Action3":
            continue
        node_seeds = plan_seeds(node, nodes_by_name, nodes_by_ref_id)
        logger.debug(
            "Action3 %s: seeds=%r", getattr(node, "name", None), node_seeds
        )
        for root_name, context in node_seeds:
            walk(root_name, context)

    # Item graphics sections (e.g. ``graphics { default: ref; }``) also
    # reference switches.  Treat each entry as a callback-context seed so
    # that a switch used only as ``graphics.default`` receives the
    # ``default`` context (and other graphic callbacks receive theirs).
    for node in all_nodes:
        if node.kind != "Define":
            continue
        source = getattr(node, "source", None)
        if not isinstance(source, str):
            continue
        for graphics_match in re.finditer(
            r"graphics\s*\{([^}]*)\}", source
        ):
            block = graphics_match.group(1)
            for entry_match in re.finditer(
                r"(\w+)\s*:\s*(\w+)\s*;", block
            ):
                key = entry_match.group(1)
                ref_name = entry_match.group(2)
                if ref_name not in nodes_by_name:
                    continue
                context = "default" if key == "default" else key
                walk(ref_name, context)

    for name, contexts in contexts_by_node.items():
        logger.debug("callback context for %s: %r", name, contexts)

    return contexts_by_node


def _callback_name_for_feature(feature: str, callback_id: int) -> str | None:
    if feature == "FEAT_INDUSTRIES":
        return INDUSTRY_CALLBACK_NAMES.get(callback_id)
    return ACTION3_CALLBACK_NAMES.get(feature, {}).get(callback_id)


def _plan_callback_name_seeds(
    action3: Node,
    nodes_by_name: dict[str, Node],
    nodes_by_ref_id: dict[int, list[str]],
):
    args = get_arguments(action3)
    feature = _feature(args.get("feature", "UNKNOWN"))
    dispatcher = _action3_dispatcher(action3, feature, nodes_by_name)
    seeds: list[tuple[str, str | None]] = []

    if dispatcher is not None:
        _, callback_ranges, dispatcher_default = dispatcher
        if dispatcher_default is not None:
            default_target = resolve_reference_name(
                dispatcher_default, nodes_by_name, nodes_by_ref_id
            )
            if default_target is not None:
                default_name = "default"
                if feature == "FEAT_INDUSTRIES":
                    has_produce_256_ticks = any(
                        _ast_integer(key_node) == 0
                        for key_node, _ in callback_ranges
                    )
                    if not has_produce_256_ticks:
                        default_name = "produce_256_ticks"
                seeds.append((default_target, default_name))
        for key_node, target_node in callback_ranges:
            target_name = resolve_reference_name(
                target_node, nodes_by_name, nodes_by_ref_id
            )
            if target_name is None:
                continue
            bounds = _switch_range_bounds(key_node)
            if bounds is None or bounds[1] - bounds[0] > 0xFFFF:
                seeds.append((target_name, None))
                continue
            low, high = bounds
            for callback_id in range(low, high + 1):
                callback_name = _callback_name_for_feature(feature, callback_id)
                if callback_name is None and callback_id == 0:
                    callback_name = "default"
                seeds.append(
                    (target_name, callback_name)
                )
    else:
        # Action3 bez rozpoznawanego dyspozytora (nie jest current_callback
        # dispatcherem) nie wyznacza kontekstu callbacku: jego 'default' nie
        # jest konkretnym callbackiem i nie powinien tworzyć kontekstu
        # "default" dla współdzielonych switchy (zgodnie z
        # _plan_variable_context_seeds, który dla takich Action3 nie ma seedów).
        logger.debug(
            "Action3 %s: brak dyspozytora - brak kontekstu callbacku",
            getattr(action3, "name", None),
        )

    return seeds


def _collect_switch_callback_names(
    all_nodes: list[Node],
) -> dict[str, frozenset[str | None]]:
    def plan(action3, nodes_by_name, nodes_by_ref_id):
        return _plan_callback_name_seeds(
            action3, nodes_by_name, nodes_by_ref_id
        )

    contexts_by_node = _collect_contexts_by_node(
        all_nodes, plan, include_code=True
    )
    return {
        name: frozenset(contexts)
        for name, contexts in contexts_by_node.items()
    }


def _plan_variable_context_seeds(
    action3: Node,
    nodes_by_name: dict[str, Node],
    nodes_by_ref_id: dict[int, list[str]],
):
    args = get_arguments(action3)
    feature = _feature(args.get("feature", "UNKNOWN"))
    dispatcher = _action3_dispatcher(action3, feature, nodes_by_name)
    if dispatcher is None:
        return []
    _, callback_ranges, dispatcher_default = dispatcher
    seeds: list[tuple[str, dict[str, str] | None]] = []

    if dispatcher_default is not None:
        default_target = resolve_reference_name(
            dispatcher_default, nodes_by_name, nodes_by_ref_id
        )
        if default_target is not None:
            seeds.append((default_target, None))

    for key_node, target_node in callback_ranges:
        target_name = resolve_reference_name(
            target_node, nodes_by_name, nodes_by_ref_id
        )
        if target_name is None:
            continue
        bounds = _switch_range_bounds(key_node)
        if bounds is None or bounds[1] - bounds[0] > 16:
            seeds.append((target_name, None))
            continue
        low, high = bounds
        contexts = [
            CALLBACK_VARIABLE_CONSTANT_CONTEXTS.get((feature, cb_id))
            for cb_id in range(low, high + 1)
        ]
        if (
            contexts
            and contexts[0] is not None
            and all(ctx == contexts[0] for ctx in contexts)
        ):
            seeds.append((target_name, contexts[0]))
        else:
            seeds.append((target_name, None))

    return seeds


def _collect_switch_naming_diagnostics(
    all_nodes: list[Node],
    switch_callback_names: dict[str, frozenset[str | None]] | None,
    object_new_names: dict[str, str] | None,
) -> dict[str, str]:
    """Return a reason string for every Switch that did not receive a callback name."""
    if switch_callback_names is None:
        switch_callback_names = {}
    if object_new_names is None:
        object_new_names = {}

    diagnostics: dict[str, str] = {}
    for node in all_nodes:
        if node.kind != "Switch" or not node.name:
            continue
        name = node.name
        if name in object_new_names:
            continue
        contexts = switch_callback_names.get(name, frozenset())
        non_none = {c for c in contexts if c is not None}
        if not contexts:
            diagnostics[name] = "no callback context"
        elif len(non_none) == 0:
            diagnostics[name] = "context lost on all paths"
        elif len(non_none) >= 2:
            diagnostics[name] = "ambiguous callback contexts: " + ", ".join(
                sorted(str(c) for c in non_none)
            )
        else:
            diagnostics[name] = "context not assigned"
    return diagnostics


def _collect_switch_callback_contexts(
    all_nodes: list[Node],
) -> dict[str, dict[str, str]]:
    def plan(action3, nodes_by_name, nodes_by_ref_id):
        return _plan_variable_context_seeds(
            action3, nodes_by_name, nodes_by_ref_id
        )

    contexts_by_node = _collect_contexts_by_node(
        all_nodes, plan, include_code=False
    )
    resolved: dict[str, dict[str, str]] = {}
    for action2_name, context_list in contexts_by_node.items():
        first = context_list[0]
        if first is not None and all(ctx == first for ctx in context_list):
            resolved[action2_name] = first
    return resolved


def _extract_names_from_ast(node: ast.AST | None) -> set[str]:
    """Extract all ast.Name ids from an AST node."""
    names: set[str] = set()
    if node is None:
        return names
    for child in ast.walk(node):
        if isinstance(child, ast.Name):
            names.add(child.id)
    return names


def _extract_names_from_code(code: str | None) -> set[str]:
    """Extract all ast.Name ids from a switch code expression string."""
    if not code or not isinstance(code, str):
        return set()
    try:
        tree = ast.parse(code.strip(), mode="eval")
    except (SyntaxError, ValueError):
        return set()
    return _extract_names_from_ast(tree.body)


def _collect_spritelayout_names(all_nodes: list[Node]) -> set[str]:
    """Return the set of spritelayout node names."""
    return {
        node.name
        for node in all_nodes
        if node.name is not None
        and node.kind in {"BasicSpriteLayout", "ExtendedSpriteLayout", "SpriteLayout"}
    }


def _collect_object_callback_names(
    all_nodes: list[Node],
) -> dict[str, frozenset[str | None]]:
    """Build a mapping of object name -> set of callback names.

    Extends :func:`_collect_switch_callback_names` with spritelayouts.
    A spritelayout inherits the callback name of any switch that references
    it in its code expression or range/default values.  If multiple callbacks
    reference the same spritelayout, all names are collected (ambiguity is
    resolved later by the caller).
    """
    switch_names = _collect_switch_callback_names(all_nodes)
    spritelayout_names = _collect_spritelayout_names(all_nodes)

    names_by_object: dict[str, set[str | None]] = {}
    for name, names in switch_names.items():
        names_by_object.setdefault(name, set()).update(names)

    node_by_name = {n.name: n for n in all_nodes if n.name is not None}

    for node in all_nodes:
        if node.kind not in {"Switch", "RandomSwitch"}:
            continue
        obj_names = switch_names.get(node.name)
        if obj_names is None:
            continue
        callback_names = {n for n in obj_names if n is not None}
        if not callback_names:
            continue

        referenced: set[str] = set()
        referenced |= _extract_names_from_code(
            _code_from_node(node)
        )
        args_node = {kw.arg: kw.value for kw in node.call.keywords}
        ranges_node = args_node.get("ranges")
        if isinstance(ranges_node, ast.Dict):
            for value_node in ranges_node.values:
                referenced |= _extract_names_from_ast(value_node)
        default_node = args_node.get("default")
        if default_node is not None:
            referenced |= _extract_names_from_ast(default_node)

        for ref in referenced & spritelayout_names:
            for cb in callback_names:
                names_by_object.setdefault(ref, set()).add(cb)

    return {
        name: frozenset(names) for name, names in names_by_object.items()
    }


def _code_from_node(node: Node) -> str | None:
    """Extract the code string from a Switch or RandomSwitch node."""
    for keyword in node.call.keywords:
        if keyword.arg == "code":
            if isinstance(keyword.value, ast.Constant) and isinstance(
                keyword.value.value, str
            ):
                return keyword.value.value
    return None


def _object_type_for_node(node: Node) -> str | None:
    """Return the object type name used in callback-qualified names."""
    if node.kind == "Switch":
        return "switch"
    if node.kind == "RandomSwitch":
        return "rswitch"
    if node.kind in {"BasicSpriteLayout", "ExtendedSpriteLayout", "SpriteLayout"}:
        return "tilelayout"
    return None


def _feature_abbreviation(feature: str) -> str:
    """Return the short feature abbreviation for a feature name."""
    from .constants import FEATURE_ABBREVIATIONS

    return FEATURE_ABBREVIATIONS.get(feature, feature.lower())


def _build_object_new_names(
    all_nodes: list[Node],
    object_callback_names: dict[str, frozenset[str | None]],
) -> dict[str, str]:
    """Build a mapping of original object name -> callback-qualified new name.

    Only objects with exactly one non-None callback name are renamed.
    Objects with no callback context or ambiguous context keep their original
    name (i.e. they are not included in the mapping).
    """
    node_by_name = {n.name: n for n in all_nodes if n.name is not None}
    new_names: dict[str, str] = {}
    for name, names in object_callback_names.items():
        non_none = {n for n in names if n is not None}
        if len(non_none) != 1:
            continue
        callback_name = non_none.pop()
        node = node_by_name.get(name)
        if node is None:
            continue
        obj_type = _object_type_for_node(node)
        if obj_type is None:
            continue
        args = get_arguments(node)
        feature = _feature(args.get("feature", "UNKNOWN"))
        abbrev = _feature_abbreviation(feature)
        new_names[name] = f"cb_{callback_name}_{obj_type}_{abbrev}_{name}"
    return new_names
