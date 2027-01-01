import ast
import logging
import re
from dataclasses import dataclass, field
from typing import Any
from collections.abc import Iterator

from .project_logging import get_logger, Progress

logger = get_logger("parser")

# Matches GRF decompiler sprite-number comments like "# 1362: Sprite(...)".
_SPRITE_COMMENT_RE = re.compile(r"^\s*#\s*(\d+)\s*:")


@dataclass
class Node:
  kind: str
  name: str | None
  call: ast.Call
  line: int
  source: str
  sprite_number: int | None = None
  _raw_args: tuple[ast.Call, dict[str, ast.AST]] | None = field(default=None, compare=False, repr=False)
  _normalized_args: tuple[ast.Call, dict[str, Any]] | None = field(default=None, compare=False, repr=False)
  _switch_code_cache: tuple[ast.Call, ast.Module | None, str, str | None] | None = field(
    default=None, compare=False, repr=False
  )


class NodeArguments:
  """Lazy, cached access to a Node's call arguments.

  Provides two views:
  - ``raw``: original AST nodes from ``node.call.keywords``
  - ``normalized``: processed values (literals or ``ast.unparse`` text)

  Results are cached on the Node so repeated accesses through new
  NodeArguments instances (common during generation) do not re-parse the
  call arguments.
  """

  def __init__(self, node: Node) -> None:
    self._node = node

  @property
  def raw(self) -> dict[str, ast.AST]:
    call = self._node.call
    cached = self._node._raw_args
    if cached is None or cached[0] is not call:
      raw = {keyword.arg: keyword.value for keyword in call.keywords if keyword.arg is not None}
      cached = (call, raw)
      self._node._raw_args = cached
    return cached[1]

  @property
  def normalized(self) -> dict[str, Any]:
    call = self._node.call
    cached = self._node._normalized_args
    if cached is not None and cached[0] is call:
      return cached[1]
    raw = self.raw
    result: dict[str, Any] = {}
    for key, value in raw.items():
      literal_value = literal(value)
      if literal_value is None:
        literal_value = ast.unparse(value)
      result[key] = literal_value
    self._node._normalized_args = (call, result)
    return result


SUPPORTED_KINDS = {
  "Comment",
  "ComputeParameters",
  "Define",
  "DefineMultiple",
  "SetDescription",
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
  result.extend(lines[line_no - 1] for line_no in range(lineno + 1, end_lineno) if 0 < line_no <= len(lines))
  if 0 < end_lineno <= len(lines):
    result.append(lines[end_lineno - 1][:end_col_offset])

  return "".join(result)


def literal(node: ast.AST) -> Any:
  """Read literals only. Never execute the decompiler output."""
  try:
    return ast.literal_eval(node)
  except (ValueError, TypeError):
    return None


def _call_name(node: ast.Call) -> str | None:
  if isinstance(node.func, ast.Name):
    return node.func.id
  if (
    isinstance(node.func, ast.Attribute)
    and isinstance(node.func.value, ast.Name)
    and node.func.value.id == "PaletteRemap"
    and node.func.attr == "from_buffer"
  ):
    return "PaletteRemap"
  return None


def _extract_sprite_number_from_comments(source_lines: list[str], start_line_1: int, end_line_1: int) -> int | None:
  """Look for a sprite-number comment in 1-based lines [start_line_1, end_line_1).

  GRF decompiler output places comments like ``# 1362: Sprite(...)`` before
  the statement that produces the sprite. Returns the sprite number or None.
  """
  for i in range(start_line_1, end_line_1):
    if 0 <= i < len(source_lines):
      match = _SPRITE_COMMENT_RE.match(source_lines[i])
      if match:
        return int(match.group(1))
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

  # Sprite number tracking: explicit numbers from comments take precedence;
  # nodes without a preceding comment get an auto-incremented fallback that
  # continues from the last explicitly seen sprite number.
  pending_sprite: int | None = None
  last_sprite_number = 0
  prev_end_line_1 = 0  # 1-based line after the previous statement

  progress = Progress(logger, "parsing", total=total)
  for index, statement in enumerate(statements, start=1):
    stmt_line = statement.lineno

    # Scan comment lines between the previous statement and this one.
    sprite_from_comment = _extract_sprite_number_from_comments(source_lines, prev_end_line_1, stmt_line - 1)
    if sprite_from_comment is not None:
      pending_sprite = sprite_from_comment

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
      prev_end_line_1 = getattr(statement, "end_lineno", stmt_line)
      progress.tick(index, f"skipping statement at line {statement.lineno}")
      continue

    kind = _call_name(call)

    # Determine sprite number: ImageFile does not consume a number;
    # the pending number carries over to the next sprite-producing node.
    sprite_number: int | None = None
    if kind != "ImageFile":
      if pending_sprite is not None:
        sprite_number = pending_sprite
        pending_sprite = None
        last_sprite_number = sprite_number
      else:
        last_sprite_number += 1
        sprite_number = last_sprite_number

    source_segment = _source_segment_from_lines(source_lines, statement)

    if kind not in SUPPORTED_KINDS:
      yield Node(
        kind=kind,
        name=name,
        call=call,
        line=statement.lineno,
        source=source_segment,
        sprite_number=sprite_number,
      )
      progress.tick(index, f"yielded unsupported {kind} (name={name})")
    else:
      yield Node(
        kind=kind,
        name=name,
        call=call,
        line=statement.lineno,
        source=source_segment,
        sprite_number=sprite_number,
      )
      progress.tick(index, f"yielded {kind} (name={name})")

    prev_end_line_1 = getattr(statement, "end_lineno", stmt_line)


def get_positional(node: Node) -> list[Any]:
  result = []
  for arg in node.call.args:
    value = literal(arg)
    if value is None:
      value = ast.unparse(arg)
    result.append(value)
  return result
