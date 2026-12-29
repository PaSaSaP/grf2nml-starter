"""Generowanie bloków switch dla NML."""

import ast
import logging
import re
from dataclasses import dataclass

from .ast_helpers import _ast_integer
from .comments import _feature, _mark_generator_comments
from .constants import CARGO_ID_CALLBACK_EXTRACTIONS
from .expressions import (
    _action2_variable_feature,
    _constant_context_for_expression,
    _format_pseudo_operator,
    _format_switch_expression,
    _is_store_condition,
    _global_constant_name,
    _split_expression_arguments,
    _split_switch_statements,
)
from .callback_results import apply_callback_return_codes
from .loader import GLOBAL_CONSTANT_NUMBERS, GLOBAL_CONSTANT_NUMERIC_NAMES
from .references import resolve_action2_name
from .variable_sizes import resolve_size_override_set
from ..cargotable import resolve_cargo_label
from ..project_logging import get_logger
from ..parser import Node, _literal
from .node_args import SwitchArgs
from .variables import _parse_var_spec

logger = get_logger("switches")


def _switch_return_value(
    value: object,
    nodes_by_name: dict[str, Node] | None = None,
    action2_by_ref_id: dict[int, list[str]] | None = None,
    object_new_names: dict[str, str] | None = None,
) -> str:
    if value is None:
        return "return;"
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

    if isinstance(value, ast.Name):
        name = value.id
        if object_new_names and name in object_new_names:
            name = object_new_names[name]
        return f"{name};"
    if isinstance(value, ast.Constant):
        if value.value is None:
            return "return;"
        if isinstance(value.value, int):
            return f"return {value.value};"
        if isinstance(value.value, str):
            return f'return "{value.value}";'
    if isinstance(value, ast.Call):
        if (
            isinstance(value.func, ast.Name)
            and value.func.id == "CB"
            and len(value.args) == 1
        ):
            return f"return {ast.unparse(value.args[0])};"
        call = ast.unparse(value)
        if call.startswith("Ref("):
            return f"// TODO: Cannot decode Ref value: {call}"
        return f"return {call};"
    return f"// TODO: Cannot decode switch return: {ast.unparse(value)}"


def _is_cargo_id_extraction_expression(
    code: object, spec: tuple[int, int, int, str] | None = None
) -> bool:
    if not isinstance(code, str) or spec is None:
        return False
    variable_id, start, mask, name = spec
    # Direct getbits form: getbits(<name>, start, width)
    try:
        expression = ast.parse(code, mode="eval").body
    except SyntaxError:
        expression = None
    if expression is not None and isinstance(expression, ast.Call):
        if (
            isinstance(expression.func, ast.Name)
            and expression.func.id == "getbits"
            and len(expression.args) == 3
        ):
            first_arg, offset_arg, width_arg = expression.args
            if (
                isinstance(first_arg, ast.Name)
                and first_arg.id == name
                and _ast_integer(offset_arg) == start
                and _ast_integer(width_arg) == mask.bit_length()
            ):
                return True
    # var form: var(0x18, shift=0, and=0xff)
    parsed = _parse_var_spec(code, default_mask=mask)
    if parsed is not None:
        parsed_id, parsed_start, parsed_mask, _param, mask_explicit = parsed
        if (
            parsed_id == variable_id
            and parsed_start == start
            and parsed_mask == mask
            and mask_explicit
        ):
            return True
    return False


def _cargo_id_extraction_for_callback(
    callback_name: str | None, feature: str
) -> tuple[int, int, int, str] | None:
    if not callback_name:
        return None
    entry = CARGO_ID_CALLBACK_EXTRACTIONS.get(callback_name)
    if entry is None:
        return None
    features, variable_id, start, mask, name = entry
    if feature not in features:
        return None
    return variable_id, start, mask, name


def _cargo_id_extraction_for_callbacks(
    callback_names: frozenset[str] | None, feature: str
) -> tuple[int, int, int, str] | None:
    if not callback_names:
        return None
    for name in callback_names:
        spec = _cargo_id_extraction_for_callback(name, feature)
        if spec is not None:
            return spec
    return None


def _switch_range_key(
    value: ast.AST, context: str | None = None
) -> str:
    if isinstance(value, ast.Constant) and isinstance(value.value, int):
        number = value.value
        constant_name = _global_constant_name(number, context)
        if constant_name is not None:
            return constant_name
        if 0 <= number <= 9:
            return str(number)
        return f"0x{number:X}"
    if isinstance(value, ast.Tuple) and len(value.elts) == 2:
        start = _switch_range_key(value.elts[0], context)
        end = _switch_range_key(value.elts[1], context)
        return f"{start} .. {end}"
    return ast.unparse(value)


def _switch_range_bounds(value: ast.AST) -> tuple[int, int] | None:
    integer = _ast_integer(value)
    if integer is not None:
        return integer, integer
    if isinstance(value, ast.Tuple) and len(value.elts) == 2:
        start = _ast_integer(value.elts[0])
        end = _ast_integer(value.elts[1])
        if start is not None and end is not None:
            return start, end
    return None


def _range_key_contains(key_node: ast.AST, result: int) -> bool:
    integer = _ast_integer(key_node)
    if integer is not None:
        return integer == result
    if isinstance(key_node, ast.Tuple) and len(key_node.elts) == 2:
        start = _ast_integer(key_node.elts[0])
        end = _ast_integer(key_node.elts[1])
        if start is not None and end is not None:
            return start <= result <= end
    return False


def _targets_equal(targets: set[str | None]) -> bool:
    return len(targets) == 1


def _parse_comparison_call(code: str) -> tuple[str, str, str] | None:
    expression = code.strip()
    match = re.fullmatch(r"(cmpu|cmps|cmp|ucmp)\s*\((.*)\)", expression, re.DOTALL)
    if not match:
        return None
    operator = match.group(1).lower()
    arguments = _split_expression_arguments(match.group(2))
    if len(arguments) != 2:
        return None
    left = _format_pseudo_operator(arguments[0].strip())
    right = _format_pseudo_operator(arguments[1].strip())
    return operator, left, right


def _optimize_comparison_switch(
    code: str,
    range_entries: list[tuple[ast.AST, str]],
    default_node: ast.AST | None,
    nodes_by_name: dict[str, Node] | None = None,
    action2_by_ref_id: dict[int, list[str]] | None = None,
    object_new_names: dict[str, str] | None = None,
) -> tuple[str, list[tuple[str, str]], str | None] | None:
    parsed = _parse_comparison_call(code)
    if parsed is None:
        return None
    if isinstance(default_node, ast.Constant) and default_node.value is None:
        return None

    _, left, right = parsed
    default_target = (
        _switch_return_value(
            default_node,
            nodes_by_name,
            action2_by_ref_id,
            object_new_names,
        )
        if default_node is not None
        else None
    )
    if default_target is not None and default_target.startswith("//"):
        return None

    result_targets: dict[int, str | None] = {}
    explicit_results = set()
    for result in (0, 1, 2):
        target = default_target
        for key_node, return_value in range_entries:
            if _range_key_contains(key_node, result):
                explicit_results.add(result)
                if not return_value.startswith("//"):
                    target = return_value
                else:
                    target = None
                break
        result_targets[result] = target

    if explicit_results in ({0, 2}, {0, 1, 2}):
        return None

    candidates_by_used = {
        frozenset({0}): (
            (f"({left} < {right})", {0}, {1, 2}),
        ),
        frozenset({1}): (
            (f"({left} == {right})", {1}, {0, 2}),
        ),
        frozenset({2}): (
            (f"({left} > {right})", {2}, {0, 1}),
        ),
        frozenset({0, 1}): (
            (f"({left} <= {right})", {0, 1}, {2}),
        ),
        frozenset({1, 2}): (
            (f"({left} >= {right})", {1, 2}, {0}),
        ),
    }
    candidates = candidates_by_used.get(frozenset(explicit_results))
    if candidates is None:
        candidates = (
            (f"({left} < {right})", {0}, {1, 2}),
            (f"({left} == {right})", {1}, {0, 2}),
            (f"({left} <= {right})", {0, 1}, {2}),
            (f"({left} >= {right})", {1, 2}, {0}),
            (f"({left} > {right})", {2}, {0, 1}),
        )

    for expression, true_results, false_results in candidates:
        true_targets = {result_targets[result] for result in true_results}
        false_targets = {result_targets[result] for result in false_results}
        if not _targets_equal(true_targets) or not _targets_equal(false_targets):
            continue

        true_target = next(iter(true_targets))
        false_target = next(iter(false_targets))
        optimized_ranges = []
        optimized_default = false_target

        if true_target is not None and true_target != false_target:
            optimized_ranges.append(("1", true_target))
        elif true_target is not None and true_target == false_target:
            optimized_default = true_target

        if true_target is None:
            optimized_ranges = []
            optimized_default = false_target

        if true_target is None and false_target is not None:
            continue

        return expression, optimized_ranges, optimized_default

    return None


def _rewrite_industry_var_64_switch(
    feature: str,
    effective_code: object,
    ranges_node: ast.AST | None,
) -> tuple[str, list[tuple[int, int]], str | None] | None:
    if feature != "FEAT_INDUSTRIES" or not isinstance(ranges_node, ast.Dict):
        return None
    spec = _parse_var_spec(effective_code, default_mask=0xFFFFFFFF)
    if spec is None:
        return None
    variable_id, start, mask, param, _mask_explicit = spec
    if (
        variable_id != 0x64
        or start != 0
        or mask not in {0xFFFF, 0xFFFFFFFF}
        or not isinstance(param, int)
        or not 0 <= param <= 0xFF
    ):
        return None
    if not ranges_node.keys:
        return None

    parsed_ranges: list[tuple[int, int]] = []
    for key_node in ranges_node.keys:
        if key_node is None:
            return None
        bounds = _switch_range_bounds(key_node)
        if bounds is None:
            return None
        parsed_ranges.append(bounds)

    if param & 0x80:
        arg_text = str(param & 0x7F)
    else:
        arg_text = f"{param}, 0"

    if (
        len(parsed_ranges) == 1
        and parsed_ranges[0] == (mask, mask)
    ):
        note = (
            f"// TODO: Converted var[0x64] == 0x{mask:X} (no instance found) "
            f"to industry_count({arg_text}) == 0; var 0x64 ignores the "
            f"current industry instance if already built."
        )
        return f"industry_count({arg_text})", [(0, 0)], note

    remapped_ranges = [
        (
            0xFFFF if low == 0xFFFFFFFF else low,
            0xFFFF if high == 0xFFFFFFFF else high,
        )
        for low, high in parsed_ranges
    ]
    return f"industry_distance({arg_text})", remapped_ranges, None


def _is_raw_transported_pct_expression(
    feature: str,
    effective_code: object,
    ranges_node: ast.AST | None,
) -> bool:
    if feature != "FEAT_INDUSTRIES" or not isinstance(effective_code, str):
        return False
    stripped = effective_code.strip()
    if stripped in {
        "transported_last_month_pct_1",
        "transported_last_month_pct_2",
    }:
        return True
    spec = _parse_var_spec(stripped, default_mask=0xFF)
    if spec is not None:
        variable_id, start, mask, _param, _mask_explicit = spec
        if (
            variable_id in {0x9C, 0x9D, 0x71}
            and start == 0
            and mask in {0xFF, 0xFFFF, 0xFFFFFFFF}
        ):
            return True
    if (
        re.fullmatch(r"transported_last_month_pct\s*\(\s*CARGO_OUTPUT_[12]\s*\)", stripped)
        and isinstance(ranges_node, ast.Dict)
    ):
        for key_node in ranges_node.keys:
            if key_node is None:
                continue
            bounds = _switch_range_bounds(key_node)
            if bounds is not None and bounds[1] > 100:
                return True
    return False


def _scale_raw_pct_value(value: int) -> int:
    clamped = max(0, min(255, value))
    return (clamped * 101) // 256


def _format_scaled_pct_key(bounds: tuple[int, int]) -> tuple[str, tuple[int, int]]:
    low = _scale_raw_pct_value(bounds[0])
    high = _scale_raw_pct_value(bounds[1])
    if low == high:
        return str(low), (low, high)
    return f"{low} .. {high}", (low, high)


def _format_range_bounds(bounds: tuple[int, int]) -> str:
    def format_one(number: int) -> str:
        if 0 <= number <= 9:
            return str(number)
        return f"0x{number:X}"

    low, high = bounds
    if low == high:
        return format_one(low)
    return f"{format_one(low)} .. {format_one(high)}"


@dataclass
class _SwitchContext:
    """Kontekst generowania switcha — dane wspólne dla wszystkich etapów.

    Grupuje argumenty, które wielokrotnie przekazywane są między helperami,
    aby generate_switch() mogła koordynować przepływ bez długich list parametrów.
    """

    feature: str
    scope: str
    switch_name: str
    original_switch_name: str
    code: str
    store_condition: bool
    ranges_node: ast.AST | None
    default_node: ast.AST | None
    cargo_extraction_spec: tuple[int, int, int, str] | None
    is_cargo_callback: bool
    variable_feature: str
    expr_acceptance_cargo_ids: list[int] | None
    expr_production_cargo_ids: list[int] | None
    action2_tables: object | None
    variable_index: object | None
    callback_variable_contexts: dict[str, str] | None
    cargo_labels: object | None
    callback_names: frozenset[str] | None
    action2_nodes_by_name: dict[str, Node] | None
    action2_by_ref_id: dict[int, list[str]] | None
    object_new_names: dict[str, str] | None
    naming_diagnostics: dict[str, str] | None


def _build_switch_context(
    node: Node,
    callback_variable_contexts: dict[str, str] | None,
    cargo_labels: object | None,
    action2_nodes_by_name: dict[str, Node] | None,
    action2_by_ref_id: dict[int, list[str]] | None,
    size_config: object | None,
    callback_names: frozenset[str] | None,
    object_new_names: dict[str, str] | None,
    naming_diagnostics: dict[str, str] | None,
    acceptance_cargo_ids: list[int] | None,
    production_cargo_ids: list[int] | None,
) -> _SwitchContext:
    size_overrides = resolve_size_override_set(size_config)
    action2_tables = (
        size_overrides.action2_tables if size_overrides is not None else None
    )
    variable_index = (
        size_overrides.variable_index if size_overrides is not None else None
    )

    args_node: dict[str, ast.AST] = {}
    args: dict[str, object] = {}
    for keyword in node.call.keywords:
        if keyword.arg is None:
            continue
        args_node[keyword.arg] = keyword.value
        args[keyword.arg] = _literal(keyword.value) or ast.unparse(keyword.value)

    _switch_args: SwitchArgs = {
        "feature": _feature(args.get("feature", "UNKNOWN")),
        "related_scope": args.get("related_scope") is True,
        "code": (
            args.get("code", "")
            if isinstance(args.get("code", ""), str)
            else str(args.get("code", ""))
        ),
    }
    feature = _switch_args["feature"]
    scope = "PARENT" if _switch_args["related_scope"] else "SELF"
    cargo_extraction_spec = _cargo_id_extraction_for_callbacks(
        callback_names, feature
    )
    is_cargo_callback = cargo_extraction_spec is not None
    variable_feature = _action2_variable_feature(feature, scope)
    expr_acceptance_cargo_ids = (
        acceptance_cargo_ids if feature == "FEAT_INDUSTRIES" else None
    )
    expr_production_cargo_ids = (
        production_cargo_ids if feature == "FEAT_INDUSTRIES" else None
    )
    original_switch_name = node.name or f"switch_{feature.lower()}_{node.line}"
    switch_name = (
        object_new_names.get(original_switch_name, original_switch_name)
        if object_new_names
        else original_switch_name
    )
    code = _switch_args["code"]
    store_condition = _is_store_condition(code)

    return _SwitchContext(
        feature=feature,
        scope=scope,
        switch_name=switch_name,
        original_switch_name=original_switch_name,
        code=code,
        store_condition=store_condition,
        ranges_node=args_node.get("ranges"),
        default_node=args_node.get("default"),
        cargo_extraction_spec=cargo_extraction_spec,
        is_cargo_callback=is_cargo_callback,
        variable_feature=variable_feature,
        expr_acceptance_cargo_ids=expr_acceptance_cargo_ids,
        expr_production_cargo_ids=expr_production_cargo_ids,
        action2_tables=action2_tables,
        variable_index=variable_index,
        callback_variable_contexts=callback_variable_contexts,
        cargo_labels=cargo_labels,
        callback_names=callback_names,
        action2_nodes_by_name=action2_nodes_by_name,
        action2_by_ref_id=action2_by_ref_id,
        object_new_names=object_new_names,
        naming_diagnostics=naming_diagnostics,
    )


def _process_ranges(
    ctx: _SwitchContext,
) -> tuple[
    list[tuple[str, str]],
    list[tuple[int, int]] | None,
    list[str],
    list[tuple[ast.AST, str | None]],
    str,
]:
    range_entries: list[tuple[str, str]] = []
    switch_notes: list[str] = []
    switch_ranges: list[tuple[int, int]] | None = None
    code = ctx.code
    effective_code = code
    code_statements: list[str] = []
    if isinstance(code, str):
        code_statements = _split_switch_statements(code.strip())
        if len(code_statements) > 1:
            effective_code = code_statements[-1]

    range_values: dict[ast.AST, str] = {}
    var64_rewrite = _rewrite_industry_var_64_switch(
        ctx.variable_feature, effective_code, ctx.ranges_node
    )
    if var64_rewrite is not None:
        replacement_expr, remapped_bounds, var64_note = var64_rewrite
        if len(code_statements) > 1:
            code = "\n".join(code_statements[:-1] + [replacement_expr])
        else:
            code = replacement_expr
        effective_code = replacement_expr
        if var64_note:
            switch_notes.append(var64_note)
        if isinstance(ctx.ranges_node, ast.Dict):
            for bounds, value_node in zip(remapped_bounds, ctx.ranges_node.values):
                range_entries.append(
                    (
                        _format_range_bounds(bounds),
                        _switch_return_value(
                            value_node,
                            ctx.action2_nodes_by_name,
                            ctx.action2_by_ref_id,
                            ctx.object_new_names,
                        ),
                    )
                )
    else:
        if (
            isinstance(effective_code, str)
            and re.fullmatch(
                r"\s*var\s*\(.*\)\s*|\s*var\s*\[.*\]\s*",
                effective_code,
                re.DOTALL,
            )
            and ctx.default_node is not None
            and isinstance(ctx.ranges_node, ast.Dict)
            and ctx.ranges_node.keys
        ):
            parsed_ranges = [
                _switch_range_bounds(key_node)
                for key_node in ctx.ranges_node.keys
                if key_node is not None
            ]
            if len(parsed_ranges) == len(ctx.ranges_node.keys) and all(
                bounds is not None for bounds in parsed_ranges
            ):
                switch_ranges = [
                    bounds for bounds in parsed_ranges if bounds is not None
                ]

        code_constant_context = _constant_context_for_expression(
            effective_code,
            ctx.variable_feature,
            switch_ranges,
            ctx.callback_variable_contexts,
            ctx.variable_index,
        )
        scale_pct = _is_raw_transported_pct_expression(
            ctx.variable_feature, effective_code, ctx.ranges_node
        )
        if scale_pct:
            pct_spec = _parse_var_spec(effective_code, default_mask=0xFF)
            if pct_spec is not None and pct_spec[0] in {0x9C, 0x9D}:
                replacement_expr = (
                    "transported_last_month_pct(CARGO_OUTPUT_1)"
                    if pct_spec[0] == 0x9C
                    else "transported_last_month_pct(CARGO_OUTPUT_2)"
                )
                if len(code_statements) > 1:
                    code = "\n".join(code_statements[:-1] + [replacement_expr])
                else:
                    code = replacement_expr
                effective_code = replacement_expr

        scaled_bounds_seen: list[tuple[int, int]] = []
        if isinstance(ctx.ranges_node, ast.Dict):
            total_ranges = len(ctx.ranges_node.keys)
            logger.debug(
                "Switch %s: processing %d range entries", ctx.switch_name, total_ranges
            )
            for key_node, value_node in zip(ctx.ranges_node.keys, ctx.ranges_node.values):
                if key_node is None:
                    continue
                bounds = _switch_range_bounds(key_node) if scale_pct else None
                if scale_pct and bounds is not None:
                    key_text, scaled_bounds = _format_scaled_pct_key(bounds)
                    if any(
                        not (scaled_bounds[1] < prev[0] or scaled_bounds[0] > prev[1])
                        for prev in scaled_bounds_seen
                    ):
                        overlap_note = (
                            "// TODO: Overlapping percentage ranges after "
                            "0..255 -> 0..100% conversion (adjust boundary manually)."
                        )
                        if overlap_note not in switch_notes:
                            switch_notes.append(overlap_note)
                    scaled_bounds_seen.append(scaled_bounds)
                else:
                    key_text = _switch_range_key(key_node, code_constant_context)
                    if (
                        ctx.is_cargo_callback
                        and ctx.cargo_labels is not None
                        and _is_cargo_id_extraction_expression(
                            code, ctx.cargo_extraction_spec
                        )
                    ):
                        integer = _ast_integer(key_node)
                        if integer is not None:
                            key_text, _replaced = resolve_cargo_label(
                                ctx.cargo_labels,
                                integer,
                                quoted=False,
                                fallback=key_text,
                            )
                return_value = _switch_return_value(
                    value_node,
                    ctx.action2_nodes_by_name,
                    ctx.action2_by_ref_id,
                    ctx.object_new_names,
                )
                range_values[value_node] = return_value
                range_entries.append((key_text, return_value))
        elif isinstance(ctx.ranges_node, ast.Constant) and isinstance(
            ctx.ranges_node.value, dict
        ):
            for key, value in ctx.ranges_node.value.items():
                range_entries.append((str(key), str(value)))

    ast_range_entries: list[tuple[ast.AST, str | None]] = []
    if isinstance(ctx.ranges_node, ast.Dict):
        ast_range_entries = [
            (key_node, range_values.get(value_node))
            for key_node, value_node in zip(ctx.ranges_node.keys, ctx.ranges_node.values)
            if key_node is not None
        ]

    return range_entries, switch_ranges, switch_notes, ast_range_entries, code


def _apply_callback_codes_to_entries(
    ctx: _SwitchContext, range_entries: list[tuple[str, str]]
) -> list[tuple[str, str]]:
    return [
        (key, apply_callback_return_codes(value, ctx.callback_names, ctx.cargo_labels))
        for key, value in range_entries
    ]


def _apply_callback_code_to_default(
    ctx: _SwitchContext, optimized_default: str | None
) -> str | None:
    if optimized_default is None:
        return None
    return apply_callback_return_codes(
        optimized_default, ctx.callback_names, ctx.cargo_labels
    )


def _compute_default_return_value(
    ctx: _SwitchContext,
    default_node: ast.AST | None,
    optimized: object | None,
    optimized_default: str | None,
) -> str | None:
    if optimized is not None:
        return optimized_default
    if default_node is None:
        return None
    dv = _switch_return_value(
        default_node,
        ctx.action2_nodes_by_name,
        ctx.action2_by_ref_id,
        ctx.object_new_names,
    )
    return apply_callback_return_codes(
        dv, ctx.callback_names, ctx.cargo_labels
    )


def _deduplicate_switch_cases(
    range_entries: list[tuple[str, str]],
    default_return_value: str | None,
) -> list[tuple[str, str]]:
    if default_return_value is None:
        return range_entries
    if all(rv == default_return_value for _, rv in range_entries):
        return []
    return range_entries


def _substitute_object_names(
    ctx: _SwitchContext, expression: str
) -> str:
    if not ctx.object_new_names:
        return expression
    for old_name, new_name in ctx.object_new_names.items():
        if old_name in expression:
            expression = re.sub(
                r"\b" + re.escape(old_name) + r"\b", new_name, expression
            )
    return expression


def _build_switch_output(
    ctx: _SwitchContext,
    expression: str,
    expression_todo: str | None,
    range_entries: list[tuple[str, str]],
    optimized: object | None,
    optimized_default: str | None,
    default_node: ast.AST | None,
    switch_notes: list[str],
) -> str:
    lines: list[str] = []
    if expression_todo:
        for todo_line in expression_todo.split("\n"):
            lines.append(todo_line)
        lines.append("")
    if ctx.naming_diagnostics is not None:
        diagnostic = ctx.naming_diagnostics.get(ctx.original_switch_name)
        if diagnostic:
            lines.append(
                f"// Switch {ctx.original_switch_name}: no callback name - {diagnostic}"
            )
    lines.append(
        f"switch({ctx.feature}, {ctx.scope}, {ctx.switch_name}, {expression}) {{"
    )
    for note in switch_notes:
        lines.append(f"    {note}")
    for range_key, return_value in range_entries:
        if return_value.startswith("//"):
            lines.append(f"    {range_key}: {return_value}")
        else:
            lines.append(f"    {range_key}: {return_value}")
    if optimized is not None:
        if optimized_default is not None:
            if optimized_default.startswith("//"):
                lines.append(f"    {optimized_default}")
            else:
                lines.append(f"    {optimized_default}")
    else:
        if default_node is not None:
            return_value = _switch_return_value(
                default_node,
                ctx.action2_nodes_by_name,
                ctx.action2_by_ref_id,
                ctx.object_new_names,
            )
            return_value = apply_callback_return_codes(
                return_value, ctx.callback_names, ctx.cargo_labels
            )
            if return_value.startswith("//"):
                lines.append(f"    {return_value}")
            else:
                lines.append(f"    {return_value}")
        else:
            lines.append("    // TODO: Switch has no default value")
    lines.append("}")
    return _mark_generator_comments("\n".join(lines))


def _generate_switch_impl(inputs) -> str:
    node = inputs.node
    resolution = inputs.resolution
    cargo_labels = inputs.cargo_labels
    size_config = inputs.size_config
    acceptance_cargo_ids = inputs.acceptance_cargo_ids
    production_cargo_ids = inputs.production_cargo_ids
    callback_variable_contexts = inputs.callback_variable_contexts

    action2_nodes_by_name = resolution.action2_nodes_by_name if resolution is not None else None
    action2_by_ref_id = resolution.action2_by_ref_id if resolution is not None else None
    callback_names = inputs.callback_names
    object_new_names = resolution.object_new_names if resolution is not None else None
    naming_diagnostics = resolution.switch_naming_diagnostics if resolution is not None else None

    ctx = _build_switch_context(
        node,
        callback_variable_contexts,
        cargo_labels,
        action2_nodes_by_name,
        action2_by_ref_id,
        size_config,
        callback_names,
        object_new_names,
        naming_diagnostics,
        acceptance_cargo_ids,
        production_cargo_ids,
    )

    # Etap 1: przetwarzanie zakresów (ranges) switcha.
    range_entries, switch_ranges, switch_notes, ast_range_entries, code = (
        _process_ranges(ctx)
    )

    # Etap 2: optymalizacja switcha porównawczego (cmpu/cmps/cmp/ucmp).
    optimized = _optimize_comparison_switch(
        code,
        ast_range_entries,
        ctx.default_node,
        ctx.action2_nodes_by_name,
        ctx.action2_by_ref_id,
        ctx.object_new_names,
    )

    # Etap 3: sformatowanie wyrażenia switcha.
    optimized_range_entries: list[tuple[str, str]] | None = None
    optimized_default: str | None = None
    if optimized is not None:
        expression, optimized_range_entries, optimized_default = optimized
        expression, expression_todo = _format_switch_expression(
            expression,
            ctx.feature,
            callback_variable_contexts=ctx.callback_variable_contexts,
            cargo_labels=ctx.cargo_labels,
            variable_feature=ctx.variable_feature,
            variable_index=ctx.variable_index,
            action2_tables=ctx.action2_tables,
            format_store_condition=ctx.store_condition,
            acceptance_cargo_ids=ctx.expr_acceptance_cargo_ids,
            production_cargo_ids=ctx.expr_production_cargo_ids,
        )
        range_entries = optimized_range_entries or []
    else:
        expression, expression_todo = _format_switch_expression(
            code,
            ctx.feature,
            switch_ranges,
            ctx.default_node is not None,
            callback_variable_contexts=ctx.callback_variable_contexts,
            cargo_labels=ctx.cargo_labels,
            variable_feature=ctx.variable_feature,
            variable_index=ctx.variable_index,
            action2_tables=ctx.action2_tables,
            format_store_condition=ctx.store_condition,
            acceptance_cargo_ids=ctx.expr_acceptance_cargo_ids,
            production_cargo_ids=ctx.expr_production_cargo_ids,
        )

    # Etap 4: zastosowanie kodów zwrotnych callbacków.
    range_entries = _apply_callback_codes_to_entries(ctx, range_entries)
    if optimized is not None and optimized_default is not None:
        optimized_default = _apply_callback_code_to_default(ctx, optimized_default)

    # Etap 5: deduplikacja przypadków gdy wszystkie gałęzie zwracają to samo.
    if ctx.default_node is not None and range_entries:
        default_return_value = _compute_default_return_value(
            ctx, ctx.default_node, optimized, optimized_default
        )
        range_entries = _deduplicate_switch_cases(
            range_entries, default_return_value
        )

    # Etap 6: podstawienie nowych nazw obiektów w wyrażeniu.
    expression = _substitute_object_names(ctx, expression)

    # Etap 7: zbudowanie wynikowych linii wyjścia.
    return _build_switch_output(
        ctx,
        expression,
        expression_todo,
        range_entries,
        optimized,
        optimized_default,
        ctx.default_node,
        switch_notes,
    )

def generate_switch(
    node: Node,
    callback_variable_contexts: dict[str, str] | None = None,
    cargo_labels=None,
    action2_nodes_by_name: dict[str, Node] | None = None,
    action2_by_ref_id: dict[int, list[str]] | None = None,
    size_config=None,
    callback_names: frozenset[str] | None = None,
    object_new_names: dict[str, str] | None = None,
    naming_diagnostics: dict[str, str] | None = None,
    acceptance_cargo_ids: list[int] | None = None,
    production_cargo_ids: list[int] | None = None,
) -> str:
    """Publiczny wrapper zachowujący dotychczasową sygnaturę."""
    from .inputs import SwitchInputs
    from .node_context import ResolutionContext

    resolution = ResolutionContext(
        switch_callback_contexts=callback_variable_contexts,
        action2_nodes_by_name=action2_nodes_by_name,
        action2_by_ref_id=action2_by_ref_id,
        switch_callback_names=callback_names,
        object_new_names=object_new_names,
        switch_naming_diagnostics=naming_diagnostics,
    )
    inputs = SwitchInputs(
        node=node,
        cargo_labels=cargo_labels,
        resolution=resolution,
        size_config=size_config,
        callback_variable_contexts=callback_variable_contexts,
        callback_names=callback_names,
        acceptance_cargo_ids=acceptance_cargo_ids,
        production_cargo_ids=production_cargo_ids,
    )
    return _generate_switch_impl(inputs)
