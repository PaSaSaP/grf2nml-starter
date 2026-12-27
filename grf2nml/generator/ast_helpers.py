"""Pomocnicze funkcje do pracy z drzewami AST dekompilatora.

Funkcje w tym module są czyste — nie wykonują kodu z pliku wejściowego,
tylko odczytują literały i przetwarzają reprezentację składniową.
"""

import ast
import json
import re
from typing import Any

from ..cargotable import CargoTable, resolve_cargo_label


def _ast_integer(value: ast.AST) -> int | None:
    if isinstance(value, ast.Constant) and isinstance(value.value, int):
        return value.value
    if isinstance(value, ast.UnaryOp) and isinstance(value.op, ast.USub):
        operand = _ast_integer(value.operand)
        return -operand if operand is not None else None
    if isinstance(value, ast.BinOp):
        left = _ast_integer(value.left)
        right = _ast_integer(value.right)
        if left is not None and right is not None:
            if isinstance(value.op, ast.BitOr):
                return left | right
            if isinstance(value.op, ast.BitAnd):
                return left & right
            if isinstance(value.op, ast.BitXor):
                return left ^ right
    return None


def _integer_expression(node: ast.AST) -> int | None:
    if isinstance(node, ast.Constant) and type(node.value) is int:
        return node.value
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
        operand = _integer_expression(node.operand)
        if operand is not None:
            return operand if isinstance(node.op, ast.UAdd) else -operand
    if isinstance(node, ast.BinOp) and isinstance(
        node.op, (ast.BitOr, ast.BitAnd, ast.BitXor)
    ):
        left = _integer_expression(node.left)
        right = _integer_expression(node.right)
        if left is not None and right is not None:
            if isinstance(node.op, ast.BitOr):
                return left | right
            if isinstance(node.op, ast.BitAnd):
                return left & right
            return left ^ right
    return None


def _expression_value(node: ast.AST) -> object:
    try:
        return ast.literal_eval(node)
    except (ValueError, TypeError):
        return ast.unparse(node)


def _literal_integer(expression: str) -> int | None:
    return _parse_integer_literal(expression.strip())


def _parse_integer_literal(value: str) -> int | None:
    value = value.strip()
    sign = 1
    if value.startswith(("-", "+")):
        if value[0] == "-":
            sign = -1
        value = value[1:].strip()
    try:
        return sign * int(value, 16 if value.lower().startswith("0x") else 10)
    except ValueError:
        return None


def _format_register_address(address: str) -> str:
    address = address.strip()
    if address.lower().startswith("0x"):
        digits = address[2:]
        if len(digits) >= 2:
            return address
        number = int(address, 16)
        return f"0x{number:02X}"
    elif address.isdigit():
        number = int(address, 10)
        return f"0x{number:02X}"
    else:
        return address


def _parse_packed_tile_offset(
    value: int, signed: bool = True
) -> tuple[int, int]:
    x = value & 0xF
    y = (value >> 4) & 0xF
    if signed:
        x = x - 16 if x >= 8 else x
        y = y - 16 if y >= 8 else y
    return x, y


def _signed_byte(value: int) -> int:
    if 0x80 <= value <= 0xFF:
        return value - 0x100
    return value


def _find_call_end(expression: str, open_index: int) -> int | None:
    depth = 0
    quote = None
    escaped = False
    for index in range(open_index, len(expression)):
        character = expression[index]
        if quote is not None:
            if escaped:
                escaped = False
            elif character == "\\":
                escaped = True
            elif character == quote:
                quote = None
            continue
        if character in {"'", '"'}:
            quote = character
        elif character == "(":
            depth += 1
        elif character == ")":
            depth -= 1
            if depth == 0:
                return index + 1
    return None


def _matching_delimiter(text: str, open_index: int) -> int | None:
    opening = text[open_index]
    closing = {"(": ")", "[": "]"}.get(opening)
    if closing is None:
        return None

    depth = 1
    quote = None
    escaped = False
    for index in range(open_index + 1, len(text)):
        character = text[index]
        if quote is not None:
            if escaped:
                escaped = False
            elif character == "\\":
                escaped = True
            elif character == quote:
                quote = None
            continue
        if character in {"'", '"'}:
            quote = character
        elif character == opening:
            depth += 1
        elif character == closing:
            depth -= 1
            if depth == 0:
                return index
    return None


def _split_expression_arguments(text: str) -> list[str]:
    arguments = []
    start = 0
    depth = 0
    quote = None
    escaped = False
    for index, char in enumerate(text):
        if quote is not None:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == quote:
                quote = None
            continue
        if char in {"'", '"'}:
            quote = char
            continue
        if char in "([":
            depth += 1
        elif char in ")]":
            depth -= 1
        elif char == "," and depth == 0:
            arguments.append(text[start:index].strip())
            start = index + 1
    arguments.append(text[start:].strip())
    return arguments


def _split_top_level_operator(
    expression: str,
    operator: str,
) -> list[str] | None:
    parts = []
    start = 0
    depth = 0
    quote = None
    escaped = False
    for index, character in enumerate(expression):
        if quote is not None:
            if escaped:
                escaped = False
            elif character == "\\":
                escaped = True
            elif character == quote:
                quote = None
            continue
        if character in {"'", '"'}:
            quote = character
        elif character in "([":
            depth += 1
        elif character in ")]":
            depth -= 1
        elif depth == 0 and expression.startswith(operator, index):
            if operator in {"+", "*"} and index == start:
                continue
            if operator == "+" and expression[index - 1:index] in {
                "=",
                "!",
                "<",
                ">",
            }:
                continue
            if operator == "+" and expression[index + 1:index + 2] == "=":
                continue
            if operator == "*" and expression[index + 1:index + 2] == "*":
                continue
            parts.append(expression[start:index].strip())
            start = index + len(operator)
    if not parts:
        return None
    parts.append(expression[start:].strip())
    return parts


def _known_expression_bitmask(expression: str) -> int | None:
    expression = expression.strip()
    while (
        expression.startswith("(")
        and _matching_delimiter(expression, 0) == len(expression) - 1
    ):
        expression = expression[1:-1].strip()

    literal = _literal_integer(expression)
    if literal is not None:
        return literal & 0xFFFFFFFF if literal >= 0 else None

    and_parts = _split_top_level_operator(expression, "&")
    if and_parts is not None and len(and_parts) == 2:
        for possible_mask in (and_parts[1], and_parts[0]):
            mask = _literal_integer(possible_mask)
            if mask is not None and 0 <= mask <= 0xFFFFFFFF:
                return mask
        return None

    shift_parts = _split_top_level_operator(expression, "<<")
    if shift_parts is not None and len(shift_parts) == 2:
        shift = _literal_integer(shift_parts[1])
        value_mask = _known_expression_bitmask(shift_parts[0])
        if shift is not None and 0 <= shift < 32 and value_mask is not None:
            return (value_mask << shift) & 0xFFFFFFFF

    if expression.startswith("getbits("):
        open_index = expression.find("(")
        if _matching_delimiter(expression, open_index) == len(expression) - 1:
            arguments = _split_expression_arguments(expression[open_index + 1:-1])
            if len(arguments) == 3:
                first = _literal_integer(arguments[1])
                amount = _literal_integer(arguments[2])
                if (
                    first is not None
                    and amount is not None
                    and 0 <= first < 32
                    and 0 <= amount <= 32 - first
                ):
                    return (1 << amount) - 1
    return None


def _decode_action2_parameter(
    param_function: str,
    value: int,
    cargo_labels: CargoTable | dict[int, str] | None = None,
) -> list[str] | None:
    if param_function in {"signed_tile_offset", "unsigned_tile_offset"}:
        signed = param_function == "signed_tile_offset"
        x, y = _parse_packed_tile_offset(value & 0xFF, signed)
        return [str(x), str(y)]
    if param_function == "signed_byte_parameter":
        value &= 0xFF
        return [str(value - 0x100 if value >= 0x80 else value)]
    if param_function in {"industry_cargotype", "cargo_accepted_nearby"}:
        fallback = f"CARGO_0x{value & 0xFF:02X}"
        if cargo_labels is None:
            return [fallback]
        text, replaced = resolve_cargo_label(
            cargo_labels, value & 0xFF, quoted=True, fallback=fallback
        )
        if not replaced:
            return [fallback]
        return [text]
    if param_function == "nearest_house_matching_criterion":
        value &= 0xFF
        criterion = {
            0: "SEARCH_HOUSE_BY_TYPE",
            1: "SEARCH_HOUSE_BY_CLASS",
            2: "SEARCH_HOUSE_BY_GRFID",
        }.get((value >> 6) & 0x03)
        if criterion is None:
            return None
        radius = value & 0x3F
        if radius == 0:
            return None
        return [str(radius), criterion]
    if param_function == "platform_info_param":
        platform = {
            0x40: "PLATFORM_SAME_STATION",
            0x41: "PLATFORM_SAME_SECTION",
            0x46: "PLATFORM_SAME_STATION",
            0x47: "PLATFORM_SAME_SECTION",
            0x49: "PLATFORM_SAME_DIRECTION",
        }.get(value & 0xFF)
        return [platform] if platform is not None else None
    if param_function in {
        "badge_parameter",
        "vehicle_railtype",
        "vehicle_roadtype",
        "vehicle_tramtype",
    }:
        label = (value & 0xFFFFFFFF).to_bytes(4, "little")
        try:
            text = label.decode("ascii")
        except UnicodeDecodeError:
            return None
        if not all(" " <= character <= "~" for character in text):
            return None
        if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", text):
            return [text]
        return [json.dumps(text)]
    return None


# Re-export for convenience (kept as a single public surface).
__all__ = [
    "_ast_integer",
    "_integer_expression",
    "_expression_value",
    "_literal_integer",
    "_parse_integer_literal",
    "_format_register_address",
    "_parse_packed_tile_offset",
    "_signed_byte",
    "_find_call_end",
    "_matching_delimiter",
    "_split_expression_arguments",
    "_split_top_level_operator",
    "_known_expression_bitmask",
    "_decode_action2_parameter",
]
