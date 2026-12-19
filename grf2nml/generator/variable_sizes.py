"""Optional per-variable size overrides for generated NML.

The generator normally reads variable definitions from the local documentation
tables.  This module adds an optional overlay so a single bit width can be
corrected without editing those tables.  Overrides are applied by copying the
affected entries into a separate table; the loaded originals are never
mutated.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Mapping

from .loader import ACTION2_VARIABLE_TABLES, VA2_VARIABLE_TABLES

_POSITIVE_INTEGER = re.compile(r"^\+?\d+$")


class SizeOverrideError(ValueError):
    """Raised when a variable-size override configuration is invalid."""


def known_variable_names() -> set[str]:
    names: set[str] = set()
    for table in ACTION2_VARIABLE_TABLES.values():
        names.update(table)
    return names


def parse_size_overrides(
    text: str,
    known_names: set[str] | None = None,
) -> dict[str, int]:
    """Parse ``name = size`` lines into an override mapping.

    Blank lines and ``#`` comments are ignored.  Names and values may be
    surrounded by whitespace.  Every invalid entry reports its line number.
    """

    overrides: dict[str, int] = {}
    if known_names is None:
        known_names = known_variable_names()
    for line_number, raw_line in enumerate(text.splitlines(), start=1):
        line = raw_line.split("#", 1)[0].strip()
        if not line:
            continue
        if "=" not in line:
            raise SizeOverrideError(
                f"Line {line_number}: expected 'name = size', "
                f"got {raw_line.strip()!r}"
            )
        name, value = line.split("=", 1)
        name = name.strip()
        value = value.strip()
        if not name:
            raise SizeOverrideError(
                f"Line {line_number}: variable name is empty"
            )
        if not _POSITIVE_INTEGER.fullmatch(value):
            raise SizeOverrideError(
                f"Line {line_number}: size for {name!r} must be a "
                f"positive integer, got {value!r}"
            )
        size = int(value, 10)
        if size <= 0:
            raise SizeOverrideError(
                f"Line {line_number}: size for {name!r} must be a "
                f"positive integer, got {value!r}"
            )
        if known_names is not None and name not in known_names:
            raise SizeOverrideError(
                f"Line {line_number}: unknown NML variable {name!r}"
            )
        overrides[name] = size
    return overrides


def load_size_overrides(
    path: str | Path,
    known_names: set[str] | None = None,
) -> dict[str, int]:
    """Read and validate a size override config file."""

    config_path = Path(path)
    try:
        text = config_path.read_text(encoding="utf-8-sig")
    except OSError as exc:
        raise SizeOverrideError(
            f"Cannot read size override config {config_path}: {exc}"
        ) from exc
    if known_names is None:
        known_names = known_variable_names()
    return parse_size_overrides(text, known_names)


def build_action2_tables(
    overrides: Mapping[str, int],
) -> dict[str, dict[str, dict[str, object]]]:
    """Return Action2 variable tables with overridden sizes.

    Entries that are not overridden keep their original identity, so callers
    that compare tables or entries can still detect the overlay.  Only
    overridden entries are shallow-copied before their ``size`` changes.
    """

    if not overrides:
        return ACTION2_VARIABLE_TABLES

    merged: dict[str, dict[str, dict[str, object]]] = {}
    for feature, table in ACTION2_VARIABLE_TABLES.items():
        if not any(name in overrides for name in table):
            merged[feature] = table
            continue
        new_table: dict[str, dict[str, object]] = {}
        for name, entry in table.items():
            if name in overrides:
                updated = dict(entry)
                updated["size"] = overrides[name]
                new_table[name] = updated
            else:
                new_table[name] = entry
        merged[feature] = new_table
    return merged


def build_variable_index(
    action2_tables: Mapping[str, Mapping[str, Mapping[str, object]]],
    va2_tables: Mapping[str, Mapping[str, Mapping[str, object]]] | None = None,
) -> dict[tuple[str, int], list[tuple[str, dict[str, object]]]]:
    """Build the (feature, variable id) -> entries index used for contexts."""

    if va2_tables is None:
        va2_tables = VA2_VARIABLE_TABLES
    index: dict[
        tuple[str, int], list[tuple[str, dict[str, object]]]
    ] = {}
    for source in (va2_tables, action2_tables):
        for feature, table in source.items():
            for name, entry in table.items():
                variable_id = entry.get("var")
                if isinstance(variable_id, int):
                    index.setdefault((feature, variable_id), []).append(
                        (name, entry)
                    )
    return index


class SizeOverrideSet:
    """Validated overrides plus their prebuilt tables and lookup index."""

    def __init__(self, overrides: Mapping[str, int]) -> None:
        self.overrides = dict(overrides)
        self._action2_tables: (
            dict[str, dict[str, dict[str, object]]] | None
        ) = None
        self._variable_index: (
            dict[tuple[str, int], list[tuple[str, dict[str, object]]]]
            | None
        ) = None

    @classmethod
    def from_path(cls, path: str | Path) -> "SizeOverrideSet":
        return cls(load_size_overrides(path))

    @classmethod
    def from_mapping(cls, mapping: Mapping[str, int]) -> "SizeOverrideSet":
        overrides: dict[str, int] = {}
        known_names = known_variable_names()
        for name, size in mapping.items():
            if not isinstance(name, str):
                raise SizeOverrideError(
                    f"Variable name must be a string, got {name!r}"
                )
            if (
                not isinstance(size, int)
                or isinstance(size, bool)
                or size <= 0
            ):
                raise SizeOverrideError(
                    f"Size for {name!r} must be a positive integer, "
                    f"got {size!r}"
                )
            if name not in known_names:
                raise SizeOverrideError(
                    f"unknown NML variable {name!r}"
                )
            overrides[name] = size
        return cls(overrides)

    @property
    def action2_tables(
        self,
    ) -> dict[str, dict[str, dict[str, object]]]:
        if self._action2_tables is None:
            self._action2_tables = build_action2_tables(self.overrides)
        return self._action2_tables

    @property
    def variable_index(
        self,
    ) -> dict[tuple[str, int], list[tuple[str, dict[str, object]]]]:
        if self._variable_index is None:
            self._variable_index = build_variable_index(self.action2_tables)
        return self._variable_index


def resolve_size_override_set(
    size_config: (
        str
        | Path
        | Mapping[str, int]
        | SizeOverrideSet
        | None
    ),
) -> SizeOverrideSet | None:
    """Convert a config value into a :class:`SizeOverrideSet`."""

    if size_config is None:
        return None
    if isinstance(size_config, SizeOverrideSet):
        return size_config
    if isinstance(size_config, str) and size_config == "":
        return SizeOverrideSet.from_mapping({})
    if isinstance(size_config, Mapping):
        return SizeOverrideSet.from_mapping(size_config)
    if isinstance(size_config, (str, Path)):
        return SizeOverrideSet.from_path(size_config)
    raise TypeError(
        "size_config must be a path, a mapping of variable names to "
        f"positive sizes, a SizeOverrideSet, or None, got "
        f"{type(size_config).__name__}"
    )