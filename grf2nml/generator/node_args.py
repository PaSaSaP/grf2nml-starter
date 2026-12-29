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
