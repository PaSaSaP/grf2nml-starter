"""Wczytywanie zewnętrznej tabeli cargo (cargotable) używanej przez generator."""

from __future__ import annotations

import json
import logging
import re
from pathlib import Path
from typing import Mapping

logger = logging.getLogger("grf2nml.cargotable")

_IDENTIFIER_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*\Z")


class CargoTableError(Exception):
    """Błąd parsowania pliku cargotable."""


def _quote_string(value: str) -> str:
    return json.dumps(value, ensure_ascii=False)


def _is_identifier(value: str) -> bool:
    return bool(_IDENTIFIER_RE.match(value))


class CargoTable:
    """Mapa indeksów cargo na etykiety z zewnętrznego pliku cargotable."""

    def __init__(
        self,
        labels: Mapping[int, str],
        source: str | None = None,
    ) -> None:
        self.labels: dict[int, str] = {}
        for key, value in labels.items():
            if isinstance(key, str):
                try:
                    key = int(key, 10)
                except ValueError:
                    pass
            self.labels[key] = value
        self.source = source
        self._warned: set[int] = set()

    @classmethod
    def parse(cls, source: str, source_name: str = "<cargotable>") -> "CargoTable":
        return parse_cargotable(source, source_name=source_name)

    @classmethod
    def load(cls, path: str | Path) -> "CargoTable":
        return load_cargotable(path)

    def lookup(self, cargo_id: int) -> str | None:
        return self.labels.get(cargo_id)

    def format(
        self,
        cargo_id: int,
        *,
        quoted: bool,
        fallback: str,
    ) -> tuple[str, bool]:
        """Zwraca (tekst etykiety, czy podmieniono indeks).

        Gdy indeks nie istnieje, zwraca ``fallback`` i zgłasza ostrzeżenie.
        """
        label = self.labels.get(cargo_id)
        if label is None:
            if cargo_id not in self._warned:
                self._warned.add(cargo_id)
                logger.warning(
                    "Cargo index %d (%s) is not present in cargotable %s; "
                    "keeping %s",
                    cargo_id,
                    f"0x{cargo_id:02X}",
                    self.source or "<cargotable>",
                    fallback,
                )
            return fallback, False

        if quoted:
            return _quote_string(label), True
        if _is_identifier(label):
            return label, True
        # Etykiety muszą być użyte w kontekstach, które akceptują stringi.
        # Gdy nie są poprawnym identyfikatorem NML, dodaj cudzysłowy.
        return _quote_string(label), True

    def __len__(self) -> int:
        return len(self.labels)


def parse_cargotable(
    source: str,
    source_name: str = "<cargotable>",
) -> CargoTable:
    """Parsuj treść pliku cargotable.

    Format::

        cargotable {
            "0000",
            "CERE",
            "FOOD",
            "PASS"
        }

    Obsługuje białe znaki, komentarze ``//`` i ``/* ... */`, przecinki
    (także końcowy) i dowolną liczbę wpisów.
    """
    position = 0
    length = len(source)
    line = 1

    if source.startswith("\ufeff"):
        source = source[1:]
        length -= 1

    def error(message: str) -> CargoTableError:
        return CargoTableError(f"{source_name}: {message} (line {line})")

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
            raise error("expected a quoted cargo label")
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
                    if (
                        len(hexadecimal) != 4
                        or re.fullmatch(r"[0-9A-Fa-f]{4}", hexadecimal) is None
                    ):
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
    if source.startswith("cargotable", position):
        end = position + len("cargotable")
        if end < length and (
            source[end].isalnum() or source[end] == "_"
        ):
            raise error("invalid cargotable keyword")
        position = end
    else:
        raise error("expected 'cargotable'")

    skip_space()
    if position >= length or source[position] != "{":
        raise error("expected '{' after 'cargotable'")
    position += 1

    labels: dict[int, str] = {}
    index = 0
    while True:
        skip_space()
        if position >= length:
            raise error("missing closing '}' for cargotable")
        if source[position] == "}":
            position += 1
            break
        if source[position] == ",":
            raise error("unexpected ',' before first cargo label")

        label = parse_string()
        labels[index] = label
        index += 1

        skip_space()
        if position >= length:
            raise error("missing closing '}' for cargotable")
        if source[position] == ",":
            position += 1
            # Trailing comma is allowed; the loop accepts '}' next.
            continue
        if source[position] == "}":
            position += 1
            break
        raise error("expected ',' or '}' after cargo label")

    skip_space()
    if position != length:
        raise error("unexpected content after closing '}'")

    return CargoTable(labels, source_name)


def load_cargotable(path: str | Path) -> CargoTable:
    """Wczytaj i sparsuj plik cargotable."""
    try:
        source = Path(path).read_text(encoding="utf-8-sig")
    except OSError as exc:
        raise CargoTableError(f"Cannot read cargotable {path}: {exc}") from exc
    return parse_cargotable(source, source_name=str(path))


# Compatibilne nazwy helperów.
read_cargotable = load_cargotable
parse_cargotable_file = load_cargotable


def _coerce_cargo_table(
    cargo_table: CargoTable | Mapping[int, str] | None,
) -> CargoTable | None:
    if cargo_table is None:
        return None
    if isinstance(cargo_table, CargoTable):
        return cargo_table
    if isinstance(cargo_table, Mapping):
        return CargoTable(cargo_table)
    raise TypeError(
        "cargo_labels must be a CargoTable, a mapping of cargo indices to "
        "labels, or None"
    )


def resolve_cargo_label(
    cargo_table: CargoTable | Mapping[int, str] | None,
    cargo_id: int,
    *,
    quoted: bool,
    fallback: str,
) -> tuple[str, bool]:
    """Zastępuj ``cargo_id`` etykietą z tabeli, gdy jest dostępna.

    Zwraca parę (tekst, podmieniono). Gdy ``cargo_table`` jest ``None``,
    zwraca ``fallback`` bez ostrzeżeń, dzięki czemu tryb bez pliku cargotable
    zachowuje dotychczasowe wyjście.
    """
    table = _coerce_cargo_table(cargo_table)
    if table is None:
        return fallback, False
    return table.format(cargo_id, quoted=quoted, fallback=fallback)