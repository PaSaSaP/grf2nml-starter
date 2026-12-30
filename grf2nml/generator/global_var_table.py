"""Shared GLOBAL_VAR table handling and ModifySprites byte-range mapping.

``basecost`` stores one byte per entry while ``railtype_table`` stores four
bytes per entry.  Both are consecutive fixed-size elements in the GRF
parameter, so the same byte-range logic applies to them.

The NML representation differs: basecost entries accept NML expressions such
as ``param[...]`` while the ``railtypetable`` block only accepts static
identifiers or strings.  This module therefore maps the ranges and exposes
per-entry modifications; the property-specific formatter decides how to render
them.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from .define_utils import _format_nml_text

# GRF global settings property 0x12 is the railtype translation table; its
# entries are DWords.  The existing basecode mechanism uses the property
# number as the base byte offset (0x08 for basecost).
RAILTYPE_TABLE_BASE_OFFSET = 0x12
RAILTYPE_TABLE_ENTRY_SIZE = 4

TableValue = int | str | bytes


@dataclass(frozen=True)
class ModifySprite:
  """One ModifySprites entry: parameter number, byte offset and length."""

  num: int
  offset: int
  size: int


@dataclass(frozen=True)
class EntryModification:
  """A ModifySprites range overlapping one table entry."""

  param: str
  num: int
  start: int
  size: int


@dataclass(frozen=True)
class TableEntry:
  """One table element and its modifications in source order."""

  index: int
  value: TableValue
  modifications: tuple[EntryModification, ...] = ()


@dataclass(frozen=True)
class TableModificationResult:
  """Per-entry modifications plus ranges that do not overlap the table."""

  entries: tuple[TableEntry, ...]
  unmatched_offsets: tuple[int, ...] = ()


def parse_modify_sprites(modify_sprites: Sequence[dict] | None) -> tuple[ModifySprite, ...]:
  """Extracts valid ModifySprites entries while preserving their order."""
  if not modify_sprites:
    return ()
  result: list[ModifySprite] = []
  for mod in modify_sprites:
    if not isinstance(mod, dict):
      continue
    num = mod.get("num")
    offset = mod.get("offset")
    size = mod.get("size", 1)
    if not isinstance(num, int) or isinstance(num, bool):
      continue
    if not isinstance(offset, int) or isinstance(offset, bool):
      continue
    if not isinstance(size, int) or isinstance(size, bool) or size < 1:
      continue
    result.append(ModifySprite(num=num, offset=offset, size=size))
  return tuple(result)


def apply_modify_sprites(
  modify_sprites: Sequence[dict] | None,
  base_offset: int,
  entry_size: int,
  values: Sequence[TableValue],
) -> TableModificationResult:
  """Maps ModifySprites ranges onto fixed-size table entries.

  Entry ``i`` covers ``[base_offset + i * entry_size, ... + entry_size)``.
  A range may cover whole entries, part of one entry, or a boundary between
  entries; every overlapped entry receives an :class:`EntryModification` for
  its overlapping part.  Ranges outside the table are reported in
  ``unmatched_offsets`` and do not modify any entry.
  """
  if entry_size < 1:
    return TableModificationResult(entries=(), unmatched_offsets=())

  mods = parse_modify_sprites(modify_sprites)
  table_start = base_offset
  table_end = base_offset + entry_size * len(values)
  entries: list[TableEntry] = []

  for index, value in enumerate(values):
    entry_start = base_offset + index * entry_size
    entry_end = entry_start + entry_size
    modifications: list[EntryModification] = []
    for mod in mods:
      overlap_start = max(mod.offset, entry_start)
      overlap_end = min(mod.offset + mod.size, entry_end)
      if overlap_start < overlap_end:
        modifications.append(
          EntryModification(
            param=f"param[0x{mod.num - 1:02X}]",
            num=mod.num,
            start=overlap_start - entry_start,
            size=overlap_end - overlap_start,
          )
        )
    entries.append(TableEntry(index=index, value=value, modifications=tuple(modifications)))

  unmatched = [mod.offset for mod in mods if mod.offset + mod.size <= table_start or mod.offset >= table_end]
  return TableModificationResult(entries=tuple(entries), unmatched_offsets=tuple(unmatched))


def _is_identifier(text: str) -> bool:
  """Returns True when text is a valid NML identifier."""
  if not text:
    return False
  if not (text[0].isalpha() or text[0] == "_"):
    return False
  return all(character.isalnum() or character == "_" for character in text[1:])


def format_railtype_entry(value: bytes | str) -> str:
  """Formats a railtype label as an NML identifier or quoted string."""
  text = value.decode("latin-1") if isinstance(value, bytes) else value
  if _is_identifier(text):
    return text
  return _format_nml_text(text)


def _describe_entry_modifications(
  modifications: Sequence[EntryModification],
  entry_size: int,
) -> str:
  """Describes per-entry modifications with their kind and entry-relative range."""
  parts: list[str] = []
  for mod in modifications:
    kind = "whole" if mod.start == 0 and mod.size == entry_size else "partial"
    parts.append(
      f"{kind} entry bytes {mod.start}..{mod.start + mod.size - 1} (parameter {mod.num}, NML index 0x{mod.num - 1:02X})"
    )
  return ", ".join(parts)


def build_railtype_table_block(
  entries: Sequence[bytes | str],
  modify_sprites: Sequence[dict] | None = None,
) -> str:
  """Builds a NML ``railtypetable { ... }`` block from labels.

  A static block is always emitted for the labels.  When ModifySprites
  modifies any byte of a label, the NML block cannot express a dynamic 4-byte
  identifier, so an explicit TODO comment documents the limitation instead of
  generating invalid NML.
  """
  values: list[TableValue] = list(entries)
  if any(not isinstance(value, (bytes, str)) for value in values):
    return "// TODO: railtype_table contains an unsupported entry type"

  result = apply_modify_sprites(
    modify_sprites,
    RAILTYPE_TABLE_BASE_OFFSET,
    RAILTYPE_TABLE_ENTRY_SIZE,
    values,
  )

  lines = ["railtypetable {"]
  for value in entries:
    lines.append(f"    {format_railtype_entry(value)},")
  lines[-1] = lines[-1].removesuffix(",")
  lines.append("}")
  block = "\n".join(lines)

  modified = [entry for entry in result.entries if entry.modifications]
  if not modified:
    return block

  details = "; ".join(
    f"entry {entry.index}: {_describe_entry_modifications(entry.modifications, RAILTYPE_TABLE_ENTRY_SIZE)}"
    for entry in modified
  )
  return (
    block
    + "\n// TODO: ModifySprites modifies railtype_table entries: "
    + details
    + "; ranges may cover whole entries, parts of entries or boundaries between "
    + "entries, but NML railtypetable entries are static and cannot express "
    + "dynamic labels.\n"
  )
