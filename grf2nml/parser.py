import ast
import logging
from dataclasses import dataclass
from typing import Any, Iterator

from .project_logging import get_logger, Progress

logger = get_logger("parser")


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
    "ModifySprites",
    "FileSprite",
    "ImageFile",
}


class ParseError(Exception):
    pass


def _prepare_source_lines(source: str) -> list[str]:
    """Przygotuj linie źródłowe raz na plik dla szybkiego wycinania fragmentów AST.

    Zastępuje wielokrotne wywołania ``ast.get_source_segment``, które przy
    każdym wywołaniu ponownie dzielą cały tekst źródłowy na linie.
    """
    return source.splitlines(keepends=True)


def _source_segment_from_lines(lines: list[str], node: ast.AST) -> str:
    """Wytnij fragment źródła na podstawie wstępnie przygotowanych linii.

    Zachowuje dokładną semantykę ``ast.get_source_segment``, w tym obsługę
    ``lineno``, ``end_lineno``, ``col_offset``, ``end_col_offset`` oraz
    brakujących lub niepełnych lokalizacji AST.
    """
    lineno = getattr(node, "lineno", None)
    end_lineno = getattr(node, "end_lineno", None)
    col_offset = getattr(node, "col_offset", None)
    end_col_offset = getattr(node, "end_col_offset", None)

    if lineno is None:
        return ""

    if end_lineno is None:
        end_lineno = lineno

    if col_offset is None:
        col_offset = 0

    if end_col_offset is None:
        if 0 < end_lineno <= len(lines):
            end_col_offset = len(lines[end_lineno - 1])
        else:
            end_col_offset = 0

    if lineno == end_lineno:
        if 0 < lineno <= len(lines):
            return lines[lineno - 1][col_offset:end_col_offset]
        return ""

    result: list[str] = []
    if 0 < lineno <= len(lines):
        result.append(lines[lineno - 1][col_offset:])
    for line_no in range(lineno + 1, end_lineno):
        if 0 < line_no <= len(lines):
            result.append(lines[line_no - 1])
    if 0 < end_lineno <= len(lines):
        result.append(lines[end_lineno - 1][:end_col_offset])

    return "".join(result)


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
    logger.debug("Reading source file: %s", path)
    with open(path, "r", encoding="utf-8") as source_file:
        source = source_file.read()
    logger.debug("Read %d characters from %s", len(source), path)

    try:
        tree = ast.parse(source, filename=path)
    except SyntaxError as exc:
        raise ParseError(f"Invalid syntax in {path}:{exc.lineno}: {exc.msg}") from exc

    statements = list(tree.body)
    total = len(statements)
    logger.debug("Parsed AST with %d top-level statements", total)

    source_lines = _prepare_source_lines(source)

    progress = Progress(logger, "parsing", total=total)
    for index, statement in enumerate(statements, start=1):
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
            ):
                call = call.args[0]

        # ref_123_1 = Switch(...)
        elif isinstance(statement, ast.Assign) and len(statement.targets) == 1:
            target = statement.targets[0]
            if isinstance(target, ast.Name) and isinstance(statement.value, ast.Call):
                name = target.id
                call = statement.value

        if call is None:
            progress.tick(index, f"skipping statement at line {statement.lineno}")
            continue

        kind = _call_name(call)
        if kind not in SUPPORTED_KINDS:
            yield Node(
                kind=kind,
                name=name,
                call=call,
                line=statement.lineno,
                source=_source_segment_from_lines(source_lines, statement),
            )
            progress.tick(index, f"yielded unsupported {kind} (name={name})")
            continue

        yield Node(
            kind=kind,
            name=name,
            call=call,
            line=statement.lineno,
            source=_source_segment_from_lines(source_lines, statement),
        )
        progress.tick(index, f"yielded {kind} (name={name})")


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
