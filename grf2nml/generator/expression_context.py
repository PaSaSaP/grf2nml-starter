"""Kontekst i rozwiązywanie zależności dla przetwarzania wyrażeń."""

import ast

import re

from .ast_helpers import _ast_integer
from .constants import (
    ACTION2_FEATURE_PARENTS,
    CALLBACK_VARIABLE_CONSTANT_CONTEXTS,
    CONSTANT_CONTEXT_PREFERENCES,
    CONSTANT_CONTEXT_PREFIXES,
    INDUSTRY_VARIABLE_ALIASES,
    VARIABLE_CONSTANT_CONTEXTS,
)
from .expression_stores import (
    _GLOBAL_CONSTANT_NAMES_BY_VALUE,
    _GROUND_SPRITE_FAMILIES,
    _SLOPE_OFFSET_TO_NAME,
    _STEEP_SLOPES,
    _VARIABLE_TABLE_INDEX,
)
from .global_variables import resolve_global_var
from .loader import GLOBAL_CONSTANT_NUMBERS, GLOBAL_CONSTANT_NUMERIC_NAMES


def _variable_constant_context(
    name: str,
    callback_variable_contexts: dict[str, str] | None = None,
) -> str | None:
    if callback_variable_contexts and name in callback_variable_contexts:
        return callback_variable_contexts[name]
    return VARIABLE_CONSTANT_CONTEXTS.get(name)


def _action2_variable_feature(feature: str, scope: str) -> str:
    """Return the feature whose variables an Action2 expression reads.

    A PARENT-scope switch reads variables of its parent feature, while the
    emitted NML block keeps the original feature and scope. Features without a
    distinct parent fall back to themselves.
    """

    if scope != "PARENT":
        return feature
    return ACTION2_FEATURE_PARENTS.get(feature, feature)


def _global_constant_name(value: int, context: str | None) -> str | None:
    prefixes = CONSTANT_CONTEXT_PREFIXES.get(context or "")
    if not prefixes:
        return None

    preferred = CONSTANT_CONTEXT_PREFERENCES.get((context, value))
    if preferred in _GLOBAL_CONSTANT_NAMES_BY_VALUE.get((context, value), []):
        return preferred

    candidates = _GLOBAL_CONSTANT_NAMES_BY_VALUE.get((context, value), [])
    if len(candidates) == 1:
        return candidates[0]
    return None


def _context_from_target(
    target: ast.AST,
    callback_variable_contexts: dict[str, str] | None,
) -> str | None:
    if isinstance(target, ast.Name):
        return _variable_constant_context(
            target.id, callback_variable_contexts
        )
    if (
        isinstance(target, ast.Call)
        and isinstance(target.func, ast.Name)
        and target.func.id not in {"var", "getbits"}
    ):
        return _variable_constant_context(
            target.func.id, callback_variable_contexts
        )
    return None


def _context_from_var_spec(
    variable_id: int,
    start: int,
    mask: int,
    param: object,
    index: dict[
        tuple[str, int], list[tuple[str, dict[str, object]]]
    ],
    feature: str,
    callback_variable_contexts: dict[str, str] | None,
    value_ranges: list[tuple[int, int]] | None,
    allow_logical_mask: bool,
) -> str | None:
    if mask <= 0 or mask & (mask + 1):
        return None
    end = start + mask.bit_length() - 1
    for name, entry in index.get((feature, variable_id), []):
        entry_start = entry.get("start", 0)
        entry_size = entry.get("size", 8)
        if (
            isinstance(entry_start, int)
            and isinstance(entry_size, int)
            and entry_start == start
            and entry_start + entry_size - 1 == end
        ):
            return _variable_constant_context(
                name, callback_variable_contexts
            )

    if value_ranges:
        candidates = []
        for name, entry in index.get((feature, variable_id), []):
            context = _variable_constant_context(
                name, callback_variable_contexts
            )
            entry_start = entry.get("start", 0)
            entry_size = entry.get("size", 8)
            if (
                context is None
                or entry_start != start
                or not isinstance(entry_size, int)
                or any(
                    lower < 0 or upper >= 1 << entry_size
                    for lower, upper in value_ranges
                )
            ):
                continue
            candidates.append((entry_size, context))
        if candidates:
            narrowest_size = min(size for size, _ in candidates)
            contexts = {
                context
                for size, context in candidates
                if size == narrowest_size
            }
            if len(contexts) == 1:
                return next(iter(contexts))

    global_name = resolve_global_var(
        variable_id,
        start,
        mask,
        True,
        param,
        action79=None if feature == "FEAT_GLOBALVARS" else False,
        allow_logical_mask=allow_logical_mask,
    )
    if global_name is not None:
        return _variable_constant_context(
            global_name, callback_variable_contexts
        )
    return None


def _constant_context_for_expression(
    code: object,
    feature: str = "",
    value_ranges: list[tuple[int, int]] | None = None,
    callback_variable_contexts: dict[str, str] | None = None,
    variable_index: dict[
        tuple[str, int], list[tuple[str, dict[str, object]]]
    ]
    | None = None,
    allow_logical_mask: bool = True,
) -> str | None:
    if not isinstance(code, str):
        return None
    try:
        parseable_code = re.sub(r"\band(?=\s*=)", "msk", code.strip())
        expression = ast.parse(parseable_code, mode="eval").body
    except SyntaxError:
        return None

    index = (
        variable_index
        if variable_index is not None
        else _VARIABLE_TABLE_INDEX
    )

    direct_context = _context_from_target(expression, callback_variable_contexts)
    if direct_context is not None:
        return direct_context

    if (
        isinstance(expression, ast.Call)
        and isinstance(expression.func, ast.Name)
        and expression.func.id == "getbits"
        and len(expression.args) == 3
    ):
        start = _ast_integer(expression.args[1])
        size = _ast_integer(expression.args[2])
        if start != 0 or size is None or size <= 0:
            return None
        context = _context_from_target(expression.args[0], callback_variable_contexts)
        prefixes = CONSTANT_CONTEXT_PREFIXES.get(context or "")
        values = [
            GLOBAL_CONSTANT_NUMBERS[name]
            for name in GLOBAL_CONSTANT_NUMERIC_NAMES
            if prefixes and name.startswith(prefixes)
        ]
        if values and max(values) < 1 << size:
            return context
        return None

    if (
        isinstance(expression, ast.Subscript)
        and isinstance(expression.value, ast.Name)
        and expression.value.id == "var"
    ):
        elts = (
            expression.slice.elts
            if isinstance(expression.slice, ast.Tuple)
            else [expression.slice]
        )
        if not elts:
            return None
        variable_id = _ast_integer(elts[0])
        if variable_id is None:
            return None
        start = _ast_integer(elts[1]) if len(elts) >= 2 else 0
        mask = _ast_integer(elts[2]) if len(elts) >= 3 else 0xFFFFFFFF
        if start is None or mask is None:
            return None
        param = elts[3] if len(elts) >= 4 else None
        return _context_from_var_spec(
            variable_id, start, mask, param,
            index, feature, callback_variable_contexts,
            value_ranges, allow_logical_mask,
        )

    if not (
        isinstance(expression, ast.Call)
        and isinstance(expression.func, ast.Name)
        and expression.func.id == "var"
        and expression.args
    ):
        return None

    variable_id = _ast_integer(expression.args[0])
    if variable_id is None:
        return None
    start = 0
    mask = 0xFF
    param = None
    positional = ["shift", "mask", "param"]
    positional_index = 0
    for argument in expression.args[1:]:
        if positional_index >= len(positional):
            break
        key = positional[positional_index]
        positional_index += 1
        if key == "param":
            param = argument
            continue
        value = _ast_integer(argument)
        if value is None:
            return None
        if key == "shift":
            start = value
        else:
            mask = value
    for keyword in expression.keywords:
        if keyword.arg in {"shift", "and", "mask", "msk"}:
            value = _ast_integer(keyword.value)
            if value is None:
                return None
            if keyword.arg == "shift":
                start = value
            else:
                mask = value
        elif keyword.arg == "param":
            param = keyword.value
    return _context_from_var_spec(
        variable_id, start, mask, param,
        index, feature, callback_variable_contexts,
        value_ranges, allow_logical_mask,
    )
