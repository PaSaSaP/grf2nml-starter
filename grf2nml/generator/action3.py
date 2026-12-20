"""Generowanie konstrukcji Action3 (graphics / callback binding)."""

import ast
import logging

from .ast_helpers import _ast_integer
from .callback_results import apply_callback_return_codes
from .comments import _feature, _mark_generator_comments, generate_stub
from .constants import ACTION3_FEATURE_NAMES, CALLBACK_VARIABLE_CONSTANT_CONTEXTS
from .defines import _format_item_header
from .loader import ACTION3_CALLBACK_NAMES, INDUSTRY_CALLBACK_NAMES
from .references import (
    build_action2_maps,
    is_action2_node,
    resolve_action2_name,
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
    if not isinstance(ranges_node, ast.Dict):
        return default_node.id, [], next(
            (
                keyword.value
                for keyword in dispatcher.call.keywords
                if keyword.arg == "default"
            ),
            None,
        )

    ranges = []
    for key_node, value_node in zip(ranges_node.keys, ranges_node.values):
        if key_node is not None:
            ranges.append((key_node, value_node))
    dispatcher_default = next(
        (
            keyword.value
            for keyword in dispatcher.call.keywords
            if keyword.arg == "default"
        ),
        None,
    )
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

        item_name = (
            f"industry_tile_{item_id}"
            if feature == "FEAT_INDUSTRYTILES"
            else f"item_{item_id}"
        )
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


def _generate_cargo_action3(
    node: Node,
    args: dict[str, object],
    feature: str,
    nodes_by_name: dict[str, Node],
    action2_by_ref_id: dict[int, list[str]],
    declared_items: set[tuple[str, str]] | None = None,
    object_new_names: dict[str, str] | None = None,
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
        )
    if feature not in ACTION3_FEATURE_NAMES.values():
        return generate_stub(node)

    callback_names = ACTION3_CALLBACK_NAMES.get(feature, {})
    # Cargo-mapped feature graphics need their own Action3 mapping path.
    if feature != "FEAT_INDUSTRIES" and not callback_names:
        return generate_stub(node)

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


def _walk_action2_contexts(
    root_name: str,
    nodes_by_name: dict[str, Node],
    action2_by_ref_id: dict[int, list[str]],
    contexts_by_action2: dict[str, list[dict[str, str] | None]],
    context: dict[str, str] | None,
) -> None:
    stack = [root_name]
    visited: set[str] = set()
    while stack:
        current_name = stack.pop()
        if current_name in visited:
            continue
        visited.add(current_name)
        candidate = nodes_by_name.get(current_name)
        if candidate is None or not is_action2_node(candidate):
            continue
        contexts_by_action2.setdefault(current_name, []).append(context)
        for keyword in candidate.call.keywords:
            if keyword.arg == "default":
                target = resolve_action2_name(
                    keyword.value, nodes_by_name, action2_by_ref_id
                )
                if target is not None:
                    stack.append(target)
            elif keyword.arg == "ranges" and isinstance(keyword.value, ast.Dict):
                for value_node in keyword.value.values:
                    target = resolve_action2_name(
                        value_node, nodes_by_name, action2_by_ref_id
                    )
                    if target is not None:
                        stack.append(target)
            elif keyword.arg == "groups" and isinstance(keyword.value, ast.List):
                for element in keyword.value.elts:
                    target = resolve_action2_name(
                        element, nodes_by_name, action2_by_ref_id
                    )
                    if target is not None:
                        stack.append(target)


def _callback_name_for_feature(feature: str, callback_id: int) -> str | None:
    if feature == "FEAT_INDUSTRIES":
        return INDUSTRY_CALLBACK_NAMES.get(callback_id)
    return ACTION3_CALLBACK_NAMES.get(feature, {}).get(callback_id)


def _walk_action2_callback_names(
    root_name: str,
    nodes_by_name: dict[str, Node],
    action2_by_ref_id: dict[int, list[str]],
    names_by_action2: dict[str, set[str | None]],
    callback_name: str | None,
) -> None:
    stack = [root_name]
    visited: set[str] = set()
    while stack:
        current_name = stack.pop()
        if current_name in visited:
            continue
        visited.add(current_name)
        candidate = nodes_by_name.get(current_name)
        if candidate is None or not is_action2_node(candidate):
            continue
        names_by_action2.setdefault(current_name, set()).add(callback_name)
        for keyword in candidate.call.keywords:
            if keyword.arg == "default":
                target = resolve_action2_name(
                    keyword.value, nodes_by_name, action2_by_ref_id
                )
                if target is not None:
                    stack.append(target)
            elif keyword.arg == "ranges" and isinstance(keyword.value, ast.Dict):
                for value_node in keyword.value.values:
                    target = resolve_action2_name(
                        value_node, nodes_by_name, action2_by_ref_id
                    )
                    if target is not None:
                        stack.append(target)
            elif keyword.arg == "groups" and isinstance(keyword.value, ast.List):
                for element in keyword.value.elts:
                    target = resolve_action2_name(
                        element, nodes_by_name, action2_by_ref_id
                    )
                    if target is not None:
                        stack.append(target)


def _collect_switch_callback_names(
    all_nodes: list[Node],
) -> dict[str, frozenset[str | None]]:
    nodes_by_name, action2_by_ref_id = build_action2_maps(all_nodes)
    names_by_action2: dict[str, set[str | None]] = {}

    for node in all_nodes:
        if node.kind != "Action3":
            continue
        args = get_arguments(node)
        feature = _feature(args.get("feature", "UNKNOWN"))
        dispatcher = _action3_dispatcher(node, feature, nodes_by_name)
        if dispatcher is not None:
            _, callback_ranges, dispatcher_default = dispatcher
            default_target = resolve_action2_name(
                dispatcher_default, nodes_by_name, action2_by_ref_id
            )
            if default_target is not None:
                default_callback_name = "default"
                if feature == "FEAT_INDUSTRIES":
                    # Sprawdź czy istnieje zakres dla produce_256_ticks (callback_id 0x00)
                    has_produce_256_ticks = any(
                        _ast_integer(key_node) == 0
                        for key_node, _ in callback_ranges
                    )
                    if not has_produce_256_ticks:
                        default_callback_name = "produce_256_ticks"
                _walk_action2_callback_names(
                    default_target,
                    nodes_by_name,
                    action2_by_ref_id,
                    names_by_action2,
                    default_callback_name,
                )
            for key_node, target_node in callback_ranges:
                target_name = resolve_action2_name(
                    target_node, nodes_by_name, action2_by_ref_id
                )
                if target_name is None:
                    continue
                bounds = _switch_range_bounds(key_node)
                if bounds is None:
                    _walk_action2_callback_names(
                        target_name,
                        nodes_by_name,
                        action2_by_ref_id,
                        names_by_action2,
                        None,
                    )
                    continue
                low, high = bounds
                if high - low > 0xFFFF:
                    _walk_action2_callback_names(
                        target_name,
                        nodes_by_name,
                        action2_by_ref_id,
                        names_by_action2,
                        None,
                    )
                    continue
                callback_names = {
                    _callback_name_for_feature(feature, callback_id)
                    for callback_id in range(low, high + 1)
                }
                for callback_name in callback_names:
                    _walk_action2_callback_names(
                        target_name,
                        nodes_by_name,
                        action2_by_ref_id,
                        names_by_action2,
                        callback_name,
                    )
        else:
            # Action3 bez dyspozytora - obsłuż własny keyword 'default'
            default_node = next(
                (
                    keyword.value
                    for keyword in node.call.keywords
                    if keyword.arg == "default"
                ),
                None,
            )
            if default_node is not None:
                default_target = resolve_action2_name(
                    default_node, nodes_by_name, action2_by_ref_id
                )
                if default_target is not None:
                    _walk_action2_callback_names(
                        default_target,
                        nodes_by_name,
                        action2_by_ref_id,
                        names_by_action2,
                        "default",
                    )

    return {
        name: frozenset(contexts)
        for name, contexts in names_by_action2.items()
    }


def _collect_switch_callback_contexts(
    all_nodes: list[Node],
) -> dict[str, dict[str, str]]:
    nodes_by_name, action2_by_ref_id = build_action2_maps(all_nodes)
    contexts_by_action2: dict[str, list[dict[str, str] | None]] = {}

    action3_nodes = [n for n in all_nodes if n.kind == "Action3"]
    logger.debug("Found %d Action3 nodes for callback context collection", len(action3_nodes))
    progress = Progress(logger, "callback contexts", total=len(action3_nodes))

    def walk_switches(root_name: str, context: dict[str, str] | None) -> None:
        _walk_action2_contexts(
            root_name,
            nodes_by_name,
            action2_by_ref_id,
            contexts_by_action2,
            context,
        )

    action3_index = 0
    for node in all_nodes:
        if node.kind != "Action3":
            continue
        action3_index += 1
        args = get_arguments(node)
        feature = _feature(args.get("feature", "UNKNOWN"))
        dispatcher = _action3_dispatcher(node, feature, nodes_by_name)
        if dispatcher is None:
            continue
        _, callback_ranges, dispatcher_default = dispatcher
        default_target = resolve_action2_name(
            dispatcher_default, nodes_by_name, action2_by_ref_id
        )
        if default_target is not None:
            walk_switches(default_target, None)
        for key_node, target_node in callback_ranges:
            target_name = resolve_action2_name(
                target_node, nodes_by_name, action2_by_ref_id
            )
            if target_name is None:
                continue
            bounds = _switch_range_bounds(key_node)
            if bounds is None:
                walk_switches(target_name, None)
                continue
            low, high = bounds
            if high - low > 16:
                walk_switches(target_name, None)
                continue
            contexts = [
                CALLBACK_VARIABLE_CONSTANT_CONTEXTS.get((feature, cb_id))
                for cb_id in range(low, high + 1)
            ]
            if (
                contexts
                and contexts[0] is not None
                and all(ctx == contexts[0] for ctx in contexts)
            ):
                walk_switches(target_name, contexts[0])
            else:
                walk_switches(target_name, None)
        progress.tick(action3_index, f"processed Action3 {node.name}")

    resolved: dict[str, dict[str, str]] = {}
    for action2_name, context_list in contexts_by_action2.items():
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
