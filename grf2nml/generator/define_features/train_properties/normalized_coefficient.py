"""Shared GRF byte -> normalized NML float formatter (0..255 -> 0..1)."""

from __future__ import annotations


def format_normalized_byte(
  value: object, property_name: str
) -> tuple[str | None, str | None]:
  """Format a GRF unsigned byte property as a normalized 0..1 NML float."""
  if isinstance(value, bool) or not isinstance(value, int):
    return None, f"// TODO: Cannot decode {property_name}: {value!r}"
  if not 0 <= value <= 0xFF:
    return None, f"// TODO: {property_name} out of range: {value!r}"
  coeff = value / 255
  return f"{coeff:.4f}".rstrip("0").rstrip("."), None
