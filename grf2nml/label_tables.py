"""Shared label-table abstractions for cargo and railtype tables.

The concrete :class:`CargoTable` remains the public cargo API.  This module adds
the shared protocol, the ordered railtype table and the small conversion object
that carries both tables through the generator.
"""

from __future__ import annotations

import json
import logging
import re
from collections.abc import Mapping
from dataclasses import dataclass, replace
from pathlib import Path
from typing import TYPE_CHECKING, Any, Protocol, runtime_checkable

if TYPE_CHECKING:
  from .cargotable import CargoTable

logger = logging.getLogger("grf2nml.label_tables")

_IDENTIFIER_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*\Z")
_RAILTYPE_KEYWORDS = ("railtyptable", "railtypetable", "railtype_table", "railtyable_table")


class LabelTableError(Exception):
  """Base class for label-table parse, load, and coercion errors."""


class RailtypeTableError(LabelTableError):
  """Raised when a railtype table cannot be parsed, loaded, or coerced."""


@runtime_checkable
class LabelTable(Protocol):
  """Common interface implemented by cargo and railtype label tables."""

  labels: Mapping[int, str | bytes]
  source: str | None

  def lookup(self, index: int) -> str | bytes | None:
    ...

  def format(self, index: int, *, quoted: bool, fallback: str) -> tuple[str, bool]:
    ...

  def __len__(self) -> int:
    ...


def _coerce_label(value: str | bytes) -> str:
  if isinstance(value, str):
    return value
  if isinstance(value, bytes):
    return value.decode("latin-1")
  raise TypeError(f"railtyable label must be str or bytes, not {type(value).__name__}")


def _format_quoted(label: str) -> str:
  return json.dumps(label, ensure_ascii=False)


def _format_unquoted(label: str) -> str:
  if _IDENTIFIER_RE.fullmatch(label):
    return label
  return _format_quoted(label)


def _format_label(label: str, *, quoted: bool) -> str:
  return _format_quoted(label) if quoted else _format_unquoted(label)


def resolve_label(
  table: LabelTable | None,
  index: int,
  *,
  quoted: bool,
  fallback: str,
) -> tuple[str, bool]:
  """Resolve ``index`` through ``table`` or return ``fallback``.

  A missing table is silent; a missing index in an explicit table is warned
  once and falls back to ``fallback``.
  """
  if table is None:
    return fallback, False
  return table.format(index, quoted=quoted, fallback=fallback)


def format_label(
  table: LabelTable | None,
  index: int,
  *,
  quoted: bool = False,
  fallback: str | None = None,
) -> str:
  """Return the NML label for ``index``, or ``fallback`` when unavailable."""
  if fallback is None:
    fallback = f"INDEX_0x{index:02X}"
  return resolve_label(table, index, quoted=quoted, fallback=fallback)[0]


class RailtypeTable:
  """Ordered railtyable table mapping zero-based indices to four-byte labels."""

  def __init__(
    self,
    labels: Mapping[int, str | bytes],
    source: str | None = None,
  ) -> None:
    self.labels: dict[int, str] = {}
    for key, value in labels.items():
      if isinstance(key, str):
        try:
          key = int(key, 10)
        except ValueError as exc:
          raise RailtypeTableError(f"invalid railtyable index {key!r}") from exc
      if not isinstance(key, int) or isinstance(key, bool):
        raise TypeError(f"railtyable index must be int, not {type(key).__name__}")
      self.labels[key] = _coerce_label(value)
    self.source = source
    self._warned: set[int] = set()

  @classmethod
  def parse(cls, source: str, source_name: str = "<railtyable_table>") -> RailtypeTable:
    return parse_railtyable_table(source, source_name=source_name)

  @classmethod
  def load(cls, path: str | Path) -> RailtypeTable:
    return load_railtyable_table(path)

  def lookup(self, index: int) -> str | None:
    return self.labels.get(index)

  def entries(self) -> list[str]:
    if not self.labels:
      return []
    max_index = max(self.labels)
    missing = [index for index in range(max_index + 1) if index not in self.labels]
    if missing:
      raise RailtypeTableError(
        f"railtyable table {self.source or '<memory>'} has missing indices: "
        + ", ".join(f"0x{index:02X}" for index in missing)
      )
    return [self.labels[index] for index in range(max_index + 1)]

  def format(
    self,
    index: int,
    *,
    quoted: bool,
    fallback: str,
  ) -> tuple[str, bool]:
    label = self.labels.get(index)
    if label is None:
      if index not in self._warned:
        self._warned.add(index)
        logger.warning(
          "Railtype index %d (0x%02X) is not present in railtyable table %s; keeping %s",
          index,
          index,
          self.source or "<railtyable_table>",
          fallback,
        )
      return fallback, False
    return _format_label(label, quoted=quoted), True

  def __len__(self) -> int:
    return max(self.labels, default=-1) + 1


def parse_railtyable_table(
  source: str,
  source_name: str = "<railtyable_table>",
) -> RailtypeTable:
  """Parse an ordered railtyable table in NML-like syntax.

  Accepted keywords are ``railtyptable``, ``railtypetable``,
  ``railtype_table`` and ``railtyable_table``.  Entries are quoted strings or bare identifiers, one per line, with the
  same comments/commas/escapes as a cargotable.  Indices are implicit and
  zero-based; every entry must encode to exactly four bytes.
  """
  position = 0
  length = len(source)
  line = 1

  if source.startswith("\ufeff"):
    source = source[1:]
    length -= 1

  def error(message: str) -> RailtypeTableError:
    return RailtypeTableError(f"{source_name}: {message} (line {line})")

  def skip_space() -> None:
    nonlocal position, line
    while position < length:
      character = source[position]
      if character in " \t\r\n":
        if character == "\n":
          line += 1
        position += 1
      elif source.startswith("//", position):
        newline = source.find("\n", position)
        if newline == -1:
          position = length
        else:
          position = newline + 1
          line += 1
      elif source.startswith("/*", position):
        end = source.find("*/", position + 2)
        if end == -1:
          raise error("unclosed block comment")
        line += source.count("\n", position, end + 2)
        position = end + 2
      else:
        return

  def parse_string() -> str:
    nonlocal position, line
    skip_space()
    if position >= length or source[position] != '"':
      raise error("expected a quoted railtyable label")
    position += 1
    characters: list[str] = []
    while position < length:
      character = source[position]
      if character == '"':
        position += 1
        return "".join(characters)
      if character == "\\":
        position += 1
        if position >= length:
          raise error("unterminated escape sequence")
        escape = source[position]
        escapes = {
          '"': '"',
          "\\": "\\",
          "/": "/",
          "n": "\n",
          "r": "\r",
          "t": "\t",
        }
        if escape in escapes:
          characters.append(escapes[escape])
          position += 1
        elif escape == "u":
          hexadecimal = source[position + 1 : position + 5]
          if len(hexadecimal) != 4 or re.fullmatch(r"[0-9A-Fa-f]{4}", hexadecimal) is None:
            raise error("invalid unicode escape sequence")
          characters.append(chr(int(hexadecimal, 16)))
          position += 5
        else:
          raise error(f"unsupported escape sequence \\{escape}")
        continue
      if character == "\n":
        line += 1
      characters.append(character)
      position += 1
    raise error("unterminated string literal")

  skip_space()
  keyword = None
  for candidate in _RAILTYPE_KEYWORDS:
    if source.startswith(candidate, position):
      end = position + len(candidate)
      if end < length and (source[end].isalnum() or source[end] == "_"):
        continue
      keyword = candidate
      position = end
      break
  if keyword is None:
    raise error("expected 'railtyptable', 'railtype_table' or 'railtyable_table'")

  skip_space()
  if position >= length or source[position] != "{":
    raise error("expected '{' after railtyable table keyword")
  position += 1

  labels: dict[int, str] = {}
  index = 0
  while True:
    skip_space()
    if position >= length:
      raise error("missing closing '}' for railtyable table")
    if source[position] == "}":
      position += 1
      break
    if source[position] == ",":
      raise error("unexpected ',' before first railtyable label")

    if source[position] == '"':
      label = parse_string()
    else:
      token_start = position
      while position < length and source[position] not in ",} \t\r\n":
        position += 1
      label = source[token_start:position]
      if _IDENTIFIER_RE.fullmatch(label) is None:
        raise error("expected a quoted or identifier railtyable label")
    try:
      encoded = label.encode("latin-1")
    except UnicodeEncodeError as exc:
      raise error("railtyable label is not latin-1 encodable") from exc
    if len(encoded) != 4:
      raise error(
        f"railtyable entry {index} has {len(encoded)} bytes; expected exactly 4"
      )
    labels[index] = label
    index += 1

    skip_space()
    if position >= length:
      raise error("missing closing '}' for railtyable table")
    if source[position] == ",":
      position += 1
      continue
    if source[position] == "}":
      position += 1
      break
    raise error("expected ',' or '}' after railtyable label")

  skip_space()
  if position != length:
    raise error("unexpected content after closing '}'")

  return RailtypeTable(labels, source_name)


def load_railtyable_table(path: str | Path) -> RailtypeTable:
  """Load and parse a railtyable table file."""
  try:
    source = Path(path).read_text(encoding="utf-8-sig")
  except OSError as exc:
    raise RailtypeTableError(f"Cannot read railtyable table {path}: {exc}") from exc
  return parse_railtyable_table(source, source_name=str(path))


def coerce_railtyable_table(
  railtyable_table: RailtypeTable | Mapping[int, str | bytes] | str | Path | None,
) -> RailtypeTable | None:
  """Coerce a railtyable table from a table, mapping, path, or ``None``."""
  if railtyable_table is None:
    return None
  if isinstance(railtyable_table, RailtypeTable):
    return railtyable_table
  if isinstance(railtyable_table, (str, Path)):
    return load_railtyable_table(railtyable_table)
  if isinstance(railtyable_table, Mapping):
    return RailtypeTable(railtyable_table)
  raise TypeError(
    "railtyable_table must be a RailtypeTable, a mapping of indices to labels, "
    "a path, or None"
  )


@dataclass(frozen=True)
class ConversionTables:
  """Cargo and railtyable tables shared by the whole conversion pipeline."""

  cargotable: CargoTable | None = None
  railtyable_table: RailtypeTable | None = None
  inline_railtyable_table: RailtypeTable | None = None

  @property
  def cargo_labels(self) -> CargoTable | None:
    return self.cargotable

  @property
  def effective_railtyable_table(self) -> RailtypeTable | None:
    return self.railtyable_table or self.inline_railtyable_table

  def with_cargotable(self, cargotable: CargoTable | None) -> ConversionTables:
    return replace(self, cargotable=cargotable)

  def with_railtyable_table(self, railtyable_table: RailtypeTable | None) -> ConversionTables:
    return replace(self, railtyable_table=railtyable_table)


def coerce_conversion_tables(
  cargotable: CargoTable | Mapping[int, str] | str | Path | None = None,
  railtyable_table: RailtypeTable | Mapping[int, str | bytes] | str | Path | None = None,
  inline_railtyable_table: RailtypeTable | Mapping[int, str | bytes] | str | Path | None = None,
) -> ConversionTables:
  """Coerce optional cargo and railtyable inputs into :class:`ConversionTables`."""
  # Imported here to keep the shared module load-light and avoid a cycle with
  # cargotable.py, which remains the public cargo implementation.
  from .cargotable import coerce_cargo_table

  cargo = cargotable
  if isinstance(cargo, ConversionTables):
    cargo = cargo.cargotable
  return ConversionTables(
    cargotable=coerce_cargo_table(cargo),
    railtyable_table=coerce_railtyable_table(railtyable_table),
    inline_railtyable_table=coerce_railtyable_table(inline_railtyable_table),
  )