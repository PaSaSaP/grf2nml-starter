"""Formatowanie bitmasek i dekodowanie dźwięków losowych."""

import ast

from .constants import (
    INDUSTRY_TILE_ANIMATION_TRIGGERS,
    INDUSTRY_TILE_SPECIAL_FLAGS,
    LAND_SHAPE_FLAGS,
)


def _format_bitmask(
    value: object,
    named_flags: tuple[tuple[int, str], ...] = (),
    field_name: str = "flags",
    nml_bitmask: bool = False,
) -> tuple[str, str | None]:
    if nml_bitmask and isinstance(value, str):
        try:
            expression = ast.parse(value, mode="eval").body
        except SyntaxError:
            return value, None

        known_names = {name for _, name in named_flags}
        named_parts = []
        other_parts = []

        def collect_parts(node: ast.AST) -> None:
            if isinstance(node, ast.BinOp) and isinstance(node.op, ast.BitOr):
                collect_parts(node.left)
                collect_parts(node.right)
            elif isinstance(node, ast.Name) and node.id in known_names:
                named_parts.append(node.id)
            else:
                other_parts.append(ast.unparse(node))

        collect_parts(expression)
        if not named_parts:
            return value, None

        formatted = f"bitmask({', '.join(named_parts)})"
        if other_parts:
            formatted += " | " + " | ".join(other_parts)
        return formatted, None

    if not isinstance(value, int) or isinstance(value, bool) or value < 0:
        return str(value), None

    parts = []
    remaining = value
    for mask, name in named_flags:
        if value & mask:
            parts.append(name)
            remaining &= ~mask
    if not parts and not remaining:
        return "0x0", None

    todo = (
        f"// TODO: Unmapped {field_name} bits: 0x{remaining:X}"
        if remaining
        else None
    )
    if nml_bitmask and parts:
        formatted = f"bitmask({', '.join(parts)})"
    else:
        formatted = " | ".join(parts)
    if remaining:
        remaining_value = f"0x{remaining:X}"
        formatted = (
            f"{formatted} | {remaining_value}"
            if formatted
            else remaining_value
        )
    return formatted, todo


def _decode_random_sounds(value: object) -> list[int] | None:
    if isinstance(value, bytes):
        return list(value)
    if isinstance(value, (tuple, list)):
        if not value:
            return []
        if not all(
            isinstance(sound, int)
            and not isinstance(sound, bool)
            and 0 <= sound <= 0xFF
            for sound in value
        ):
            return None
        return list(value)
    if isinstance(value, (tuple, list)) and all(
        isinstance(sound, int)
        and not isinstance(sound, bool)
        and 0 <= sound <= 0xFF
        for sound in value
    ):
        return list(value)
    return None
