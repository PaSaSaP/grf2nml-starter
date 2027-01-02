"""Canonical AST boundary for Switch.code values.

The original source is retained for diagnostics and numeric-literal spelling;
all processing decisions and rewrites use the parsed ``ast.Module``.

The AST uses the Python-escaped spelling of NML pseudo-keywords: ``and=`` and
``or=`` are represented by keyword arguments named ``And`` and ``Or``.  This
keeps the parsed module valid Python for tooling.
"""

from __future__ import annotations

import ast
import re

from ..parser import Node, NodeArguments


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


def _normalize_nml_ternaries(text: str) -> str:
  """Convert recognized NML conditional expressions to Python IfExp syntax."""

  def conditional_separator(expression: str) -> tuple[int, int] | None:
    quote: str | None = None
    escaped = False
    depth = 0
    question = -1
    for index, char in enumerate(expression):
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
      elif char in "([{":
        depth += 1
      elif char in ")]}":
        depth -= 1
      elif char == "?" and depth == 0:
        question = index
        break
    if question < 0:
      return None

    quote = None
    escaped = False
    depth = 0
    nested = 0
    for index in range(question + 1, len(expression)):
      char = expression[index]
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
      elif char in "([{":
        depth += 1
      elif char in ")]}":
        depth -= 1
      elif depth == 0 and char == "?":
        nested += 1
      elif depth == 0 and char == ":":
        if nested == 0:
          return question, index
        nested -= 1
    return None

  def normalize(expression: str) -> str:
    separator = conditional_separator(expression)
    if separator is not None:
      question, colon = separator
      condition = normalize(expression[:question].strip())
      when_true = normalize(expression[question + 1 : colon].strip())
      when_false = normalize(expression[colon + 1 :].strip())
      if condition and when_true and when_false:
        return f"({when_true} if {condition} else {when_false})"
      return expression

    result: list[str] = []
    index = 0
    while index < len(expression):
      char = expression[index]
      if char in {"'", '"'}:
        literal, index = _read_string_literal(expression, index)
        result.append(literal)
      elif char in "([{":
        closing = { "(": ")", "[": "]", "{": "}"}[char]
        depth = 1
        end = index + 1
        quote: str | None = None
        escaped = False
        while end < len(expression) and depth:
          current = expression[end]
          if quote is not None:
            if escaped:
              escaped = False
            elif current == "\\":
              escaped = True
            elif current == quote:
              quote = None
          elif current in {"'", '"'}:
            quote = current
          elif current == char:
            depth += 1
          elif current == closing:
            depth -= 1
          end += 1
        if depth:
          result.append(expression[index:])
          break
        result.append(char + normalize(expression[index + 1 : end - 1]) + closing)
        index = end
      else:
        result.append(char)
        index += 1
    return "".join(result)

  return normalize(text)


def _prepare_parse_text(text: str, logical_not_locations: set[tuple[int, int]] | None = None) -> str:
  """Normalize NML keyword/operator spellings outside literals.

  String and comment contents are copied verbatim so the AST keeps their
  original values.  ``and=``/``or=`` become ``And=``/``Or=`` for Python
  parsing; NML unary ``!`` is marked as ``~`` then converted to ``ast.Not``;
  unsigned/signed division and shifts are normalized for parsing only.
  """

  output: list[str] = []
  index = 0
  length = len(text)
  line = 1
  column = 0

  def append(value: str) -> None:
    nonlocal line, column
    output.append(value)
    for character in value:
      if character == "\n":
        line += 1
        column = 0
      else:
        column += len(character.encode("utf-8"))

  while index < length:
    char = text[index]
    if char == "#":
      newline = text.find("\n", index)
      if newline == -1:
        append(text[index:])
        break
      append(text[index : newline + 1])
      index = newline + 1
      continue
    if char in {"'", '"'}:
      literal, index = _read_string_literal(text, index)
      append(literal)
      continue

    keyword = re.match(r"(and|or)(\s*)=", text[index:])
    if keyword is not None and _word_boundary_before(text, index):
      append(keyword.group(1).capitalize() + keyword.group(2) + "=")
      index += keyword.end()
      continue
    shift = re.match(r"[us](>>|<<)", text[index:])
    if shift is not None and _word_boundary_before(text, index):
      append(shift.group(1))
      index += shift.end()
      continue
    if text.startswith("u/", index) and _word_boundary_before(text, index):
      append("/")
      index += 2
      continue
    if char == "!" and not text.startswith("!=", index):
      if logical_not_locations is not None:
        logical_not_locations.add((line, column))
      append("~")
      index += 1
      continue

    append(char)
    index += 1
  return "".join(output)


class _NormalizeLogicalNot(ast.NodeTransformer):
  def __init__(self, locations: set[tuple[int, int]]) -> None:
    self.locations = locations

  def visit_UnaryOp(self, node: ast.UnaryOp) -> ast.AST:
    self.generic_visit(node)
    if isinstance(node.op, ast.Invert) and (node.lineno, node.col_offset) in self.locations:
      node.op = ast.Not()
    return node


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


def _split_switch_source_statements(code: str) -> list[str]:
  statements = []
  start = 0
  depth = 0
  quote = None
  triple_quote = False
  escaped = False
  index = 0

  while index < len(code):
    char = code[index]

    if quote is not None:
      if escaped:
        escaped = False
      elif char == "\\":
        escaped = True
      elif triple_quote and code.startswith(quote * 3, index):
        quote = None
        triple_quote = False
        index += 2
      elif not triple_quote and char == quote:
        quote = None
    elif char in {"'", '"'}:
      quote = char
      triple_quote = code.startswith(char * 3, index)
      if triple_quote:
        index += 2
    elif char in "([{":
      depth += 1
    elif char in ")]}":
      depth -= 1
    elif char in "\r\n" and depth == 0:
      statement = code[start:index].strip()
      if statement:
        statements.append(statement)
      if char == "\r" and index + 1 < len(code) and code[index + 1] == "\n":
        index += 1
      start = index + 1

    index += 1

  statement = code[start:].strip()
  if statement:
    statements.append(statement)
  return statements


def _find_assignment_boundary(expression: str, include_top_level: bool = False):
  best = None
  index = 0
  depth = 0
  length = len(expression)

  while index < length:
    char = expression[index]
    if char in "([":
      depth += 1
      if char == "[" and index >= 4:
        prefix = expression[index - 4 : index]
        if prefix in ("TEMP", "PERM"):
          end = index + 1
          bracket_depth = 1
          while end < length and bracket_depth > 0:
            if expression[end] == "[":
              bracket_depth += 1
            elif expression[end] == "]":
              bracket_depth -= 1
            end += 1
          if bracket_depth == 0:
            depth -= 1
            address = expression[index + 1 : end - 1]
            assignment = end
            while assignment < length and expression[assignment] in " \t":
              assignment += 1
            is_assignment = False
            if (
              assignment < length
              and expression[assignment] == "="
              and assignment + 1 < length
              and expression[assignment + 1] != "="
              and not (assignment > 0 and expression[assignment - 1] in "!<>")
            ):
              is_assignment = True
            if is_assignment and (depth > 0 or include_top_level):
              rhs_start = assignment + 1
              rhs_depth = depth
              rhs_end = rhs_start
              while rhs_end < length:
                rhs_char = expression[rhs_end]
                if rhs_char in "([":
                  rhs_depth += 1
                elif rhs_char in ")]":
                  rhs_depth -= 1
                  if rhs_depth < depth:
                    break
                if rhs_char == "," and rhs_depth == depth:
                  break
                rhs_end += 1
              candidate = (
                depth,
                index - 4,
                end,
                rhs_start,
                rhs_end,
                prefix,
                address,
              )
              if best is None or depth > best[0]:
                best = candidate
              index = assignment + 1
              continue
            index = end
            continue
    elif char in ")]":
      depth -= 1
    index += 1

  if best is None:
    return None
  return best[1:]


def _transform_temp_perm_assignments(expression: str, include_top_level: bool = False) -> tuple[str, bool]:
  transformed = False
  while True:
    result = _find_assignment_boundary(expression, include_top_level)
    if result is None:
      break
    target_start, _target_end, rhs_start, rhs_end, storage, address = result
    rhs = expression[rhs_start:rhs_end]
    function = "_assign_temp" if storage == "TEMP" else "_assign_perm"
    expression = expression[:target_start] + f"{function}({address}, {rhs})" + expression[rhs_end:]
    transformed = True
  return expression, transformed


def _normalise_assignment_statements(code: str) -> str:
  """Convert TEMP/PERM assignments to calls statement by statement.

  Splitting first is required because the existing assignment helper treats
  the rest of the input as one right-hand side when a statement spans lines.
  """

  parts: list[str] = []
  for statement in _split_switch_source_statements(code.strip()):
    parts.extend(_split_top_level_semicolons(statement))
  transformed_parts = []
  for part in parts:
    code_without_comments = _strip_comments_outside_literals(part)
    transformed, _ = _transform_temp_perm_assignments(code_without_comments, include_top_level=True)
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

  stripped = _strip_block_comments(original_code.strip())
  normalized = _normalise_assignment_statements(stripped)
  return _prepare_parse_text(_normalize_nml_ternaries(normalized))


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

  normalized = _normalise_assignment_statements(stripped)
  ternary_text = _normalize_nml_ternaries(normalized)
  logical_not_locations: set[tuple[int, int]] = set()
  parse_text = _prepare_parse_text(ternary_text, logical_not_locations)
  try:
    module = ast.parse(parse_text, mode="exec")
  except SyntaxError as exc:
    raise SwitchCodeParseError(
      f"invalid switch code syntax: {exc.msg}",
      original_code=original_code,
      switch_name=switch_name,
      line=exc.lineno or line,
    ) from exc

  if logical_not_locations:
    module = _NormalizeLogicalNot(logical_not_locations).visit(module)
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
