"""Obsługa recolour (PaletteRemap) dla ReplaceOldSprites.

Module keeps the palette decoding and the pairing with the nodes following a
ReplaceOldSprites node. The actual NML generation stays in sprite_files.py so
the existing replace/alternative_sprites machinery is reused.
"""

from __future__ import annotations

import ast
from dataclasses import dataclass

from ..parser import Node

PALETTE_REMAP_KIND = "PaletteRemap"
PALETTE_SIZE = 256
SOURCE_KINDS = {"PaletteRemap", "FileSprite"}
IGNORED_SOURCE_KINDS = {"Comment", "ImageFile"}


@dataclass(frozen=True)
class PaletteRemapData:
  palette: bytes


def _bytes_from_ast(node: ast.AST) -> bytes | None:
  """Read a bytes-like literal without executing the decompiler output."""
  if isinstance(node, ast.Constant) and isinstance(node.value, (bytes, bytearray)):
    return bytes(node.value)

  if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in {"bytes", "bytearray"}:
    if not node.args:
      return None
    if len(node.args) == 1:
      argument = node.args[0]
      if isinstance(argument, ast.Constant) and isinstance(argument.value, (bytes, bytearray)):
        return bytes(argument.value)
      if isinstance(argument, (ast.List, ast.Tuple)):
        values: list[int] = []
        for element in argument.elts:
          if (
            not isinstance(element, ast.Constant)
            or not isinstance(element.value, int)
            or isinstance(element.value, bool)
          ):
            return None
          values.append(element.value)
        try:
          return bytes(values)
        except ValueError:
          return None
      return None

    values: list[int] = []
    for element in node.args:
      if not isinstance(element, ast.Constant) or not isinstance(element.value, int) or isinstance(element.value, bool):
        return None
      values.append(element.value)
    try:
      return bytes(values)
    except ValueError:
      return None

  return None


def extract_palette_remap(node: Node) -> bytes | None:
  """Return the 256-byte palette from a PaletteRemap node, if available."""
  if node.kind != PALETTE_REMAP_KIND or not node.call.args:
    return None
  return _bytes_from_ast(node.call.args[0])


def following_source_nodes(all_nodes: list[Node], node_index: int) -> list[Node]:
  """Return sprite sources (FileSprite/PaletteRemap) after a node.

  Comment and ImageFile nodes are helper definitions and are skipped. The
  scan stops at the first unrelated node.
  """
  sources: list[Node] = []
  for offset, candidate in enumerate(all_nodes[node_index + 1 :], start=1):
    if candidate.kind in IGNORED_SOURCE_KINDS:
      continue
    if candidate.kind in SOURCE_KINDS:
      sources.append(candidate)
      continue
    break
  return sources


def following_palette_remap_indices(all_nodes: list[Node], node_index: int) -> list[int]:
  """Return 0-based indices of PaletteRemap nodes following a node.

  Sprite and helper nodes between the anchor and the palettes are skipped; the
  scan stops at the first unrelated node.
  """
  indices: list[int] = []
  for offset, candidate in enumerate(all_nodes[node_index + 1 :], start=1):
    if candidate.kind in SOURCE_KINDS or candidate.kind in IGNORED_SOURCE_KINDS:
      if candidate.kind == PALETTE_REMAP_KIND:
        indices.append(node_index + offset)
      continue
    break
  return indices


def palette_entries(palette: bytes) -> list[tuple[int, int]]:
  """Return non-identity palette entries as (index, value) pairs."""
  return [(index, value) for index, value in enumerate(palette) if value != index]


def format_recolour_sprite(palette: bytes, indent: str = "    ") -> str:
  """Format an NML recolour_sprite block from a 256-byte palette."""
  lines = [f"{indent}recolour_sprite {{"]
  for index, value in palette_entries(palette):
    lines.append(f"{indent}    0x{index:02X}: 0x{value:02X};")
  lines.append(f"{indent}}}")
  return "\n".join(lines)
