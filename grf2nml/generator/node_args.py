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


class RandomSwitchArgs(BaseArgs, total=False):
    """Argumenty węzła `RandomSwitch` odczytywane przez `get_arguments()`."""

    scope: str
    triggers: int
    cmp_all: bool


class IfArgs(BaseArgs, total=False):
    """Argumenty węzła `If` / Action 7/9 odczytywane przez `get_arguments()`."""

    variable: int
    varsize: int
    condition: int
    value: int
    skip: int
    is_static: bool | None


class IndustryProductionCallbackArgs(BaseArgs, total=False):
    """Argumenty węzła `IndustryProductionCallback` odczytywane przez `get_arguments()`."""

    version: int
    inputs: list[object]
    outputs: list[object]
    do_again: int


class LabelArgs(BaseArgs, total=False):
    """Argumenty węzła `Label` odczytywane przez `get_arguments()`."""

    label: int
    comment: str | bytes
    text: str | bytes
    label_text: str | bytes


class ErrorMessageArgs(BaseArgs, total=False):
    """Argumenty węzła `ErrorMessage` odczytywane przez `get_arguments()`."""

    severity: int
    lang: int
    message: int | bytes
    text_param: object
    params: list


class Action1Args(BaseArgs, total=False):
    """Argumenty węzła `Action1` odczytywane przez `get_arguments()`."""

    set_count: int
    sprite_count: int


class ReplaceOldSpritesArgs(BaseArgs, total=False):
    """Argumenty węzła `ReplaceOldSprites` odczytywane przez `get_arguments()`."""

    sets: list


class SpriteSetArgs(BaseArgs, total=False):
    """Argumenty węzła `SpriteSet` odczytywane przez `get_arguments()`."""

    count: int


class SpriteLayoutArgs(BaseArgs, total=False):
    """Argumenty węzła `BasicSpriteLayout`/`ExtendedSpriteLayout`/`SpriteLayout` odczytywane przez `get_arguments()`."""

    ref_id: int

