"""define_utils — shared formatting utilities for Define generators.

Small, focused formatting helpers used across multiple feature-specific
modules (house_define, industry_define, cargo_define, etc.).  Kept in one
place to avoid duplication of trivial text/NML formatting logic.
"""

from typing import Any


def format_text_id_placeholder(prefix: str, value: Any) -> str | None:
  """Formats a text ID placeholder like ``string(STR_PREFIX_0042)``.

  Returns None when the value is not a valid int in range [0, 0xFFFE].
  """
  if not isinstance(value, int) or isinstance(value, bool):
    return None
  if not 0 <= value <= 0xFFFF or value == 0xFFFF:
    return None
  return f"string(STR_{prefix}_{value:04X})"


def format_factor_256(value: int) -> str:
  """Formats a 256-scaled factor as an integer or decimal string.

  Multiples of 256 are rendered as integers; others as decimals with
  trailing zeros stripped.
  """
  if value % 256 == 0:
    return str(value // 256)
  return f"{value / 256:.4f}".rstrip("0").rstrip(".")


def format_nml_text(text: str | bytes) -> str:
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


def is_ascii_identifier(value: bytes | str) -> bool:
  """Returns True when value is a pure-ASCII printable NML identifier.

  Non-ASCII bytes are never treated as identifiers, so they are formatted
  with hex escapes by ``format_entry_string`` instead.
  """
  if isinstance(value, str):
    try:
      data = value.encode("latin-1")
    except UnicodeEncodeError:
      return False
  else:
    data = value
  if not data:
    return False
  first = data[0]
  if not (0x41 <= first <= 0x5A or 0x61 <= first <= 0x7A or first == 0x5F):
    return False
  return all(0x41 <= byte <= 0x5A or 0x61 <= byte <= 0x7A or 0x30 <= byte <= 0x39 or byte == 0x5F for byte in data[1:])


def format_grfid_content(data: bytes) -> str:
  """Escape GRFID bytes for embedding in an NML string literal.

  Printable ASCII except the NML delimiter characters is kept as-is; every
  other byte is written as a two-digit uppercase hex escape (``\\XX``).
  """
  parts: list[str] = []
  for byte in data:
    if 0x20 <= byte <= 0x7E:
      if byte == 0x22:
        parts.append('\\"')
      elif byte == 0x5C:
        parts.append("\\\\")
      else:
        parts.append(chr(byte))
    else:
      parts.append(f"\\{byte:02X}")
  return "".join(parts)


def format_entry_string(value: bytes | str) -> str:
  """Format a table entry as an NML string with per-byte ASCII/hex escapes.

  Printable ASCII bytes (0x20-0x7E) are written directly, except the NML
  string delimiter characters quote and backslash, which are escaped.
  Every other byte is written as a two-digit uppercase hex escape (``\\XX``),
  so only the non-printable bytes are escaped and the original order and
  byte values are preserved.
  """
  if isinstance(value, str):
    try:
      data = value.encode("latin-1")
    except UnicodeEncodeError:
      return format_nml_text(value)
  else:
    data = value
  return '"' + format_grfid_content(data) + '"'
