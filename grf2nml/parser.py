import ast
from dataclasses import dataclass
from typing import Any, Iterator


@dataclass
class Node:
    kind: str
    name: str | None
    call: ast.Call
    line: int
    source: str


SUPPORTED_KINDS = {
    "Comment",
    "Define",
    "Action1",
    "Action3",
    "BasicSpriteLayout",
    "ExtendedSpriteLayout",
    "Switch",
    "RandomSwitch",
    "IndustryProductionCallback",
    "ReplaceOldSprites",
    "FileSprite",
    "ImageFile",
}


class ParseError(Exception):
    pass


def _source_segment(source: str, node: ast.AST) -> str:
    return ast.get_source_segment(source, node) or ""


def _literal(node: ast.AST) -> Any:
    """Read literals only. Never execute the decompiler output."""
    try:
        return ast.literal_eval(node)
    except (ValueError, TypeError):
        return None


def _call_name(node: ast.Call) -> str | None:
    if isinstance(node.func, ast.Name):
        return node.func.id
    return None


def parse_file(path: str) -> Iterator[Node]:
    with open(path, "r", encoding="utf-8") as source_file:
        source = source_file.read()
    try:
        tree = ast.parse(source, filename=path)
    except SyntaxError as exc:
        raise ParseError(f"Invalid syntax in {path}:{exc.lineno}: {exc.msg}") from exc

    for statement in tree.body:
        name = None
        call = None

        # Comment(...) / Action3(...) etc.
        if isinstance(statement, ast.Expr) and isinstance(statement.value, ast.Call):
            call = statement.value
            if (
                isinstance(call.func, ast.Attribute)
                and call.func.attr == "add"
                and len(call.args) == 1
                and isinstance(call.args[0], ast.Call)
                and _call_name(call.args[0]) == "FileSprite"
            ):
                call = call.args[0]

        # ref_123_1 = Switch(...)
        elif isinstance(statement, ast.Assign) and len(statement.targets) == 1:
            target = statement.targets[0]
            if isinstance(target, ast.Name) and isinstance(statement.value, ast.Call):
                name = target.id
                call = statement.value

        if call is None:
            continue

        kind = _call_name(call)
        if kind not in SUPPORTED_KINDS:
            continue

        yield Node(
            kind=kind,
            name=name,
            call=call,
            line=statement.lineno,
            source=_source_segment(source, statement),
        )


def get_arguments(node: Node) -> dict[str, Any]:
    """Return keyword arguments as Python literals where possible.

    Non-literal expressions are retained as their source text.
    """
    result = {}
    for keyword in node.call.keywords:
        if keyword.arg is None:
            continue
        value = _literal(keyword.value)
        if value is None:
            value = ast.unparse(keyword.value)
        result[keyword.arg] = value
    return result


def get_positional(node: Node) -> list[Any]:
    result = []
    for arg in node.call.args:
        value = _literal(arg)
        if value is None:
            value = ast.unparse(arg)
        result.append(value)
    return result
