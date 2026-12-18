"""Generowanie bloków random_switch dla NML."""

import ast
import re

from ..parser import Node, get_arguments
from .comments import _feature
from .expressions import _format_switch_expression
from .references import resolve_action2_name
from .variable_sizes import resolve_size_override_set


def _format_random_switch_var(
    value: ast.AST,
    feature: str,
    action2_tables=None,
    variable_index=None,
) -> str | None:
    """Format a var() group expression using the switch's own scope."""

    formatted, todo = _format_switch_expression(
        ast.unparse(value),
        feature,
        variable_index=variable_index,
        action2_tables=action2_tables,
    )
    if todo is not None:
        return None
    if re.search(r"\bvar\s*\[", formatted):
        return None
    return formatted


def _is_var_subscript(value: object) -> bool:
    return (
        isinstance(value, ast.Subscript)
        and isinstance(value.value, ast.Name)
        and value.value.id == "var"
    )


def _random_switch_return_value(
    value: object,
    nodes_by_name: dict[str, Node] | None = None,
    action2_by_ref_id: dict[int, list[str]] | None = None,
    feature: str | None = None,
    action2_tables=None,
    variable_index=None,
    object_new_names: dict[str, str] | None = None,
) -> str:
    """Convert a random_switch group reference to NML return value."""
    if isinstance(value, ast.Name):
        name = value.id
        if object_new_names and name in object_new_names:
            name = object_new_names[name]
        return f"{name};"
    if isinstance(value, ast.Constant):
        if isinstance(value.value, int):
            return f"return {value.value};"
        if isinstance(value.value, str):
            return f'return "{value.value}";'
    if _is_var_subscript(value):
        formatted = _format_random_switch_var(
            value,
            feature or "",
            action2_tables=action2_tables,
            variable_index=variable_index,
        )
        if formatted is not None:
            return f"return {formatted};"
        return f"// TODO: Cannot decode random switch group: {ast.unparse(value)}"
    if (
        isinstance(value, ast.Call)
        and isinstance(value.func, ast.Name)
        and value.func.id == "var"
    ):
        formatted = _format_random_switch_var(
            value,
            feature or "",
            action2_tables=action2_tables,
            variable_index=variable_index,
        )
        if formatted is not None:
            return f"return {formatted};"
    if isinstance(value, ast.Call) and isinstance(value.func, ast.Name):
        if value.func.id == "Ref" and len(value.args) == 1:
            target_name = resolve_action2_name(
                value, nodes_by_name, action2_by_ref_id
            )
            if target_name is not None:
                if object_new_names and target_name in object_new_names:
                    target_name = object_new_names[target_name]
                return f"{target_name};"
            try:
                result = ast.literal_eval(value.args[0])
            except (ValueError, TypeError):
                result = ast.unparse(value.args[0])
            if (
                isinstance(result, int)
                and not isinstance(result, bool)
                and 0 <= result <= 0xFF
            ):
                reference = f"ref_{result}_XX"
                if object_new_names and reference in object_new_names:
                    reference = object_new_names[reference]
                return (
                    f"{reference}; // TODO: Manually find the matching "
                    f"switch with ref_id={result} and replace {reference}."
                )
            return f"// TODO: Cannot decode Ref target {result!r}"
        call = ast.unparse(value)
        if call.startswith("Ref("):
            return f"// TODO: Cannot decode Ref value: {call}"
        return f"return {call};"
    if isinstance(value, ast.List):
        return f"// TODO: Cannot decode list group: {ast.unparse(value)}"
    return f"// TODO: Cannot decode random switch group: {ast.unparse(value) if hasattr(value, 'lineno') else str(value)}"


def generate_random_switch(
    node: Node,
    nodes_by_name: dict[str, Node] | None = None,
    action2_by_ref_id: dict[int, list[str]] | None = None,
    size_config=None,
    switch_callback_names: dict[str, frozenset[str | None]] | None = None,
    object_new_names: dict[str, str] | None = None,
) -> str:
    size_overrides = resolve_size_override_set(size_config)
    action2_tables = (
        size_overrides.action2_tables if size_overrides is not None else None
    )
    variable_index = (
        size_overrides.variable_index if size_overrides is not None else None
    )
    args_node = {keyword.arg: keyword.value for keyword in node.call.keywords}
    args = get_arguments(node)

    feature = _feature(args.get("feature", "UNKNOWN"))

    scope_value = args.get("scope", "self")
    if isinstance(scope_value, str):
        scope = "PARENT" if scope_value.lower() == "parent" else "SELF"
    else:
        scope = "SELF"

    original_switch_name = node.name or f"random_switch_{feature.lower()}_{node.line}"
    switch_name = (
        object_new_names.get(original_switch_name, original_switch_name)
        if object_new_names
        else original_switch_name
    )

    triggers = args.get("triggers", 0)
    cmp_all = args.get("cmp_all", False)

    trigger_expr = ""
    if isinstance(triggers, int) and triggers != 0:
        if cmp_all:
            trigger_expr = f", bitmask(TRIGGER_ALL_NEEDED, 0x{triggers:X})"
        else:
            trigger_expr = f", bitmask(0x{triggers:X})"

    groups_node = args_node.get("groups")
    group_entries: list[tuple[str, str]] = []
    if isinstance(groups_node, ast.List):
        for elt in groups_node.elts:
            return_value = _random_switch_return_value(
                elt,
                nodes_by_name,
                action2_by_ref_id,
                feature=feature,
                action2_tables=action2_tables,
                variable_index=variable_index,
                object_new_names=object_new_names,
            )
            group_entries.append(("1", return_value))

    lines = [
        f"random_switch({feature}, {scope}, {switch_name}{trigger_expr}) {{"
    ]

    for prob, return_value in group_entries:
        lines.append(f"    {prob}: {return_value}")

    lines.append("}")
    return "\n".join(lines)
