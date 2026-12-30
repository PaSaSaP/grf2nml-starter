"""define_utils — shared formatting utilities for Define generators.

Small, focused formatting helpers used across multiple feature-specific
modules (house_define, industry_define, cargo_define, etc.).  Kept in one
place to avoid duplication of trivial text/NML formatting logic.
"""

from typing import Any


def _format_text_id_placeholder(prefix: str, value: Any) -> str | None:
  """Formats a text ID placeholder like ``string(STR_PREFIX_0042)``.

  Returns None when the value is not a valid int in range [0, 0xFFFE].
  """
  if not isinstance(value, int) or isinstance(value, bool):
    return None
  if not 0 <= value <= 0xFFFF or value == 0xFFFF:
    return None
  return f"string(STR_{prefix}_{value:04X})"


def _format_factor_256(value: int) -> str:
  """Formats a 256-scaled factor as an integer or decimal string.

  Multiples of 256 are rendered as integers; others as decimals with
  trailing zeros stripped.
  """
  if value % 256 == 0:
    return str(value // 256)
  return f"{value / 256:.4f}".rstrip("0").rstrip(".")


def _format_nml_text(text: str | bytes) -> str:
  """Format text as an NML string literal.

  Backslashes and double quotes are escaped; carriage returns are
  converted to newlines; non-ASCII characters are kept as-is.
  """
  if isinstance(text, bytes):
    text = text.decode("latin-1")
  text = text.replace("\\", "\\\\")
  text = text.replace('"', '\\"')
  text = text.replace("\r", "\\n")
  text = text.replace("\n", "\\n")
  return '"' + text + '"'
