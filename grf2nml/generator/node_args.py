"""TypedDict definitions for Node.args dictionaries."""

from __future__ import annotations

from typing import TypedDict


class BaseArgs(TypedDict, total=False):
    """Wspólne pola dla wszystkich słowników argumentów węzłów."""

    feature: str


class DefineArgs(BaseArgs, total=False):
    """Argumenty węzła `Define` odczytywane przez `get_arguments()`."""

    id: object
    props: dict[str, object]


class DefineMultipleArgs(BaseArgs, total=False):
    """Argumenty węzła `DefineMultiple` odczytywane przez `get_arguments()`."""

    first_id: int
    count: int
    props: dict[str, list[object]]


class Action3Args(BaseArgs, total=False):
    """Argumenty węzła `Action3` odczytywane przez `get_arguments()`."""

    ids: list[object]
    wagon_override: bool
    maps: dict[object, object]


class SwitchArgs(BaseArgs, total=False):
    """Argumenty węzła `Switch` odczytywane przez `get_arguments()`."""

    related_scope: bool
    code: str
