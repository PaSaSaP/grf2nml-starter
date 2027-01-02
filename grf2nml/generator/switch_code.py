"""Canonical AST boundary for Switch.code values.

The generator currently formats switch code from its original text.  This
module adds a standard ``ast.Module`` representation alongside that text so
later stages can reason about statements, stores and expressions without
textual heuristics.  The original text remains available for formatting and
diagnostics.

The AST uses the Python-escaped spelling of NML pseudo-keywords: ``and=`` and
``or=`` are represented by keyword arguments named ``And`` and ``Or``.  This
matches the existing ``escape_python_keywords`` helper and keeps the parsed
module valid Python for tooling.
"""

from __future__ import annotations

import ast
import re

from ..parser import Node, NodeArguments
from .expression_format import (
  split_switch_statements,
  transform_assignments_to_calls,
)


class SwitchCodeParseError(ValueError):
  """Raised when Switch.code cannot be represented by the AST boundary."""

  def __init__(
    self,
    reason: str,
    *,
    original_code: str = "",
    switch_name: str | None = None,
    line: int | None = None,
  ) -> None:
    self.reason = reason
    self.original_code = original_code
    self.switch_name = switch_name
    self.line = line
    details = [reason]
    if switch_name is not None:
      details.append(f"switch={switch_name!r}")
    if line is not None:
      details.append(f"line={line}")
    if original_code:
      details.append(f"original_code={original_code!r}")
    super().__init__("; ".join(details))


def _read_string_literal(text: str, start: int) -> tuple[str, int]:
  quote = text[start]
  if text.startswith(quote * 3, start):
    end = text.find(quote * 3, start + 3)
    if end == -1:
      return text[start:], len(text)
    return text[start : end + 3], end + 3

  index = start + 1
  while index < len(text):
    if text[index] == "\\":
      index += 2
      continue
    if text[index] == quote:
      return text[start : index + 1], index + 1
    index += 1
  return text[start:], len(text)


def _word_boundary_before(text: str, index: int) -> bool:
  return index == 0 or not (text[index - 1].isalnum() or text[index - 1] == "_")


def _strip_comments_outside_literals(text: str) -> str:
  """Remove line comments while preserving string literals."""

  output: list[str] = []
  index = 0
  length = len(text)
  while index < length:
    char = text[index]
    if char == "#":
      newline = text.find("\n", index)
      if newline == -1:
        break
      output.append("\n")
      index = newline + 1
      continue
    if char in {"'", '"'}:
      literal, index = _read_string_literal(text, index)
      output.append(literal)
      continue
    output.append(char)
    index += 1
  return "".join(output)


def _strip_block_comments(text: str) -> str:
  """Remove NML ``/* ... */`` comments while preserving line structure."""

  output: list[str] = []
  index = 0
  length = len(text)
  quote: str | None = None
  while index < length:
    char = text[index]
    if quote is not None:
      output.append(char)
      if char == "\\" and index + 1 < length:
        output.append(text[index + 1])
        index += 2
        continue
      if char == quote:
        quote = None
      index += 1
      continue
    if char in {"'", '"'}:
      quote = char
      output.append(char)
      index += 1
      continue
    if text.startswith("/*", index):
      end = text.find("*/", index + 2)
      if end == -1:
        output.append(" " * (length - index))
        break
      comment = text[index : end + 2]
      output.append("".join("\n" if ch == "\n" else " " for ch in comment))
      index = end + 2
      continue
    output.append(char)
    index += 1
  return "".join(output)


def _prepare_parse_text(text: str) -> str:
  """Escape NML pseudo-keywords and unsigned division outside literals.

  String and comment contents are copied verbatim so the AST keeps their
  original values.  ``and=``/``or=`` become ``And=``/``Or=`` for Python
  parsing; ``u/`` becomes ``/`` for parsing only.
  """

  output: list[str] = []
  index = 0
  length = len(text)
  while index < length:
    char = text[index]
    if char == "#":
      newline = text.find("\n", index)
      if newline == -1:
        output.append(text[index:])
        break
      output.append(text[index : newline + 1])
      index = newline + 1
      continue
    if char in {"'", '"'}:
      literal, index = _read_string_literal(text, index)
      output.append(literal)
      continue

    keyword = re.match(r"(and|or)(\s*)=", text[index:])
    if keyword is not None and _word_boundary_before(text, index):
      output.append(keyword.group(1).capitalize() + keyword.group(2) + "=")
      index += keyword.end()
      continue
    if text.startswith("u/", index) and _word_boundary_before(text, index):
      output.append("/")
      index += 2
      continue

    output.append(char)
    index += 1
  return "".join(output)


def _split_top_level_semicolons(statement: str) -> list[str]:
  parts: list[str] = []
  start = 0
  depth = 0
  quote: str | None = None
  triple = False
  escaped = False
  index = 0
  length = len(statement)
  while index < length:
    char = statement[index]
    if quote is not None:
      if escaped:
        escaped = False
      elif char == "\\":
        escaped = True
      elif triple and statement.startswith(quote * 3, index):
        quote = None
        triple = False
        index += 2
      elif not triple and char == quote:
        quote = None
    else:
      if char in {"'", '"'}:
        quote = char
        triple = statement.startswith(char * 3, index)
        if triple:
          index += 2
      elif char == "#":
        newline = statement.find("\n", index)
        if newline == -1:
          index = length
          break
        index = newline
        continue
      elif char in "([{":
        depth += 1
      elif char in ")]}":
        depth -= 1
      elif char == ";" and depth == 0:
        parts.append(statement[start:index].strip())
        start = index + 1
    index += 1
  parts.append(statement[start:].strip())
  return [part for part in parts if part]


def _normalise_assignment_statements(code: str) -> str:
  """Convert TEMP/PERM assignments to calls statement by statement.

  Splitting first is required because the existing assignment helper treats
  the rest of the input as one right-hand side when a statement spans lines.
  """

  parts: list[str] = []
  for statement in split_switch_statements(code.strip()):
    parts.extend(_split_top_level_semicolons(statement))
  transformed_parts = []
  for part in parts:
    code_without_comments = _strip_comments_outside_literals(part)
    transformed, _ = transform_assignments_to_calls(code_without_comments, include_top_level=True)
    transformed_parts.append(transformed)
  return "\n".join(transformed_parts)


def _contains_temp_named_expr(node: ast.AST) -> bool:
  if isinstance(node, ast.NamedExpr):
    target = node.target
    if isinstance(target, ast.Subscript) and isinstance(target.value, ast.Name) and target.value.id in {"TEMP", "PERM"}:
      return True
  return any(_contains_temp_named_expr(child) for child in ast.iter_child_nodes(node))


def _validate_module(
  module: ast.Module,
  *,
  original_code: str,
  switch_name: str | None,
  line: int | None,
) -> None:
  for statement in module.body:
    if isinstance(statement, ast.Expr):
      if _contains_temp_named_expr(statement.value):
        raise SwitchCodeParseError(
          "TEMP/PERM assignment expressions are not supported",
          original_code=original_code,
          switch_name=switch_name,
          line=line,
        )
      continue
    if isinstance(statement, ast.Assign):
      raise SwitchCodeParseError(
        "unsupported non-TEMP/PERM assignment",
        original_code=original_code,
        switch_name=switch_name,
        line=line,
      )
    raise SwitchCodeParseError(
      f"unsupported statement {type(statement).__name__}",
      original_code=original_code,
      switch_name=switch_name,
      line=line,
    )


def prepare_switch_code_for_parse(original_code: str) -> str:
  """Return the text used for AST parsing, including assignment normalization."""

  stripped = original_code.strip()
  normalized = _normalise_assignment_statements(stripped)
  return _prepare_parse_text(normalized)


def parse_switch_code(
  original_code: str,
  *,
  switch_name: str | None = None,
  line: int | None = None,
) -> ast.Module:
  """Parse and normalize Switch.code into an ``ast.Module``.

  TEMP/PERM assignments become ``_assign_temp``/``_assign_perm`` calls,
  including top-level and nested assignments.  The original text is kept by
  the caller; this function returns only the canonical AST.
  """

  if not isinstance(original_code, str):
    raise SwitchCodeParseError(
      "switch code must be a string",
      original_code="" if original_code is None else str(original_code),
      switch_name=switch_name,
      line=line,
    )
  stripped = _strip_block_comments(original_code.strip())
  if not stripped:
    raise SwitchCodeParseError(
      "switch code is empty",
      original_code=original_code,
      switch_name=switch_name,
      line=line,
    )

  parse_text = prepare_switch_code_for_parse(stripped)
  try:
    module = ast.parse(parse_text, mode="exec")
  except SyntaxError as exc:
    raise SwitchCodeParseError(
      f"invalid switch code syntax: {exc.msg}",
      original_code=original_code,
      switch_name=switch_name,
      line=exc.lineno or line,
    ) from exc

  ast.fix_missing_locations(module)
  _validate_module(
    module,
    original_code=original_code,
    switch_name=switch_name,
    line=line,
  )
  return module


def switch_code_parts(node: Node) -> tuple[ast.Module | None, str, str | None]:
  """Return ``(ast.Module, original text, error)`` for a Switch node.

  The result is cached on the node and invalidated when its call changes.
  """

  call = node.call
  cached = node._switch_code_cache
  if cached is not None and cached[0] is call:
    return cached[1], cached[2], cached[3]

  raw_code = NodeArguments(node).raw.get("code")
  if isinstance(raw_code, ast.Constant):
    raw_value = raw_code.value
  else:
    raw_value = raw_code
  if not isinstance(raw_value, str):
    text = "" if raw_value is None else str(raw_value)
    entry: tuple[ast.Call, ast.Module | None, str, str | None] = (
      call,
      None,
      text,
      f"switch code must be a string, got {type(raw_value).__name__}",
    )
    node._switch_code_cache = entry
    return entry[1], entry[2], entry[3]
  text = raw_value

  try:
    module = parse_switch_code(text, switch_name=node.name, line=node.line)
  except SwitchCodeParseError as exc:
    entry: tuple[ast.Call, ast.Module | None, str, str | None] = (call, None, text, str(exc))
  else:
    entry = (call, module, text, None)
  node._switch_code_cache = entry
  return entry[1], entry[2], entry[3]


def switch_code_expression_ast(node: Node) -> ast.AST | None:
  """Return the effective Switch.code expression AST for a node."""
  module, _text, _error = switch_code_parts(node)
  if module is None:
    return None
  if module.body and isinstance(module.body[-1], ast.Expr):
    return module.body[-1].value
  return module


def switch_code_has_store_ast(module: ast.Module | None) -> bool:
  """Return whether a Switch AST contains TEMP/PERM assignments or stores."""
  if module is None:
    return False
  store_names = {"_assign_temp", "_assign_perm", "STORE_TEMP", "STORE_PERM"}
  return any(
    isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in store_names
    for node in ast.walk(module)
  )


def get_switch_code(node: Node) -> tuple[ast.Module, str]:
  """Return the canonical AST and original text, raising on invalid code."""

  module, text, error = switch_code_parts(node)
  if module is None:
    raise SwitchCodeParseError(
      error or "unable to parse switch code",
      original_code=text,
      switch_name=node.name,
      line=node.line,
    )
  return module, text


def switch_code_text(node: Node) -> str:
  """Return the original Switch.code text without parsing it."""
  _, text, _ = switch_code_parts(node)
  return text
