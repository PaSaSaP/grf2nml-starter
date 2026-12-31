"""Independent helper utilities extracted from expression_format."""

import re

from ..cargotable import resolve_cargo_label


def format_store_value(value: int) -> str:
  if -0xFFF <= value <= 0xFFF:
    formatted = str(value)
    if abs(value) > 9:
      formatted += f" /* 0x{value & 0xFFFFFFFF:X} */"
  else:
    formatted = f"0x{value & 0xFFFFFFFF:X}"
  return formatted


def map_cargo_token(
  token: str,
  acceptance_cargo_ids: list[int] | None,
  production_cargo_ids: list[int] | None,
  cargo_labels,
) -> str:
  match = re.fullmatch(r"CARGO_(INPUT|OUTPUT)_(\d+)", token)
  if match is None:
    return token
  kind, index = match.group(1), int(match.group(2))
  cargo_ids = acceptance_cargo_ids if kind == "INPUT" else production_cargo_ids
  if not cargo_ids or index - 1 >= len(cargo_ids):
    return token
  cargo_id = cargo_ids[index - 1]
  if not isinstance(cargo_id, int) or isinstance(cargo_id, bool):
    return token
  text, replaced = resolve_cargo_label(cargo_labels, cargo_id, quoted=True, fallback="")
  if not replaced:
    return token
  return text


def map_cargo_tokens_in_expr(
  expression: str,
  acceptance_cargo_ids: list[int] | None,
  production_cargo_ids: list[int] | None,
  cargo_labels,
) -> str:
  if acceptance_cargo_ids is None and production_cargo_ids is None:
    return expression
  from .expression_stores import _CARGO_TOKEN_RE

  return _CARGO_TOKEN_RE.sub(
    lambda match: map_cargo_token(
      match.group(0),
      acceptance_cargo_ids,
      production_cargo_ids,
      cargo_labels,
    ),
    expression,
  )


def top_level_comma(text: str) -> int:
  depth = 0
  quote = None
  last_comma = -1
  for i, ch in enumerate(text):
    if quote is not None:
      if ch == quote:
        quote = None
      continue
    if ch in {"'", '"'}:
      quote = ch
    elif ch == "(":
      depth += 1
    elif ch == ")":
      depth -= 1
    elif ch == "," and depth == 0:
      last_comma = i
  return last_comma
