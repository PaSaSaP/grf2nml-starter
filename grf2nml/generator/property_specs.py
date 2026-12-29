"""Typed property specifications and feature definitions for Define handling."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable, Union

PropertyValue = (
    None
    | bool
    | int
    | float
    | complex
    | str
    | bytes
    | Ellipsis
    | list["PropertyValue"]
    | tuple["PropertyValue", ...]
    | set["PropertyValue"]
    | frozenset["PropertyValue"]
    | dict["PropertyValue", "PropertyValue"]
)


@dataclass(frozen=True)
class BitFieldSpec:
    name: str
    mask: int
    shift: int = 0


@dataclass(frozen=True)
class DirectConfig:
    pass


@dataclass(frozen=True)
class BitmaskConfig:
    flags: tuple[tuple[int, str], ...]


@dataclass(frozen=True)
class MultiFieldBitmaskConfig:
    fields: tuple[BitFieldSpec, ...]


@dataclass(frozen=True)
class EnumConfig:
    mapping: dict[int, str]


@dataclass(frozen=True)
class NumericConfig:
    suffix: str = ""


@dataclass(frozen=True)
class SpecialConfig:
    formatter: Callable[[PropertyValue, "PropertySpec"], str]


HandlerConfig = (
    DirectConfig
    | BitmaskConfig
    | MultiFieldBitmaskConfig
    | EnumConfig
    | NumericConfig
    | SpecialConfig
)


@dataclass(frozen=True)
class PropertySpec:
    grf_name: str
    nml_name: str
    handler: str
    config: HandlerConfig = field(default_factory=DirectConfig)


@dataclass(frozen=True)
class FeatureDefinition:
    feature: str
    properties: tuple[PropertySpec, ...] = ()


class DefineRegistry:
    def __init__(self) -> None:
        self._definitions: dict[str, FeatureDefinition] = {}

    def register(self, feature: str, definition: FeatureDefinition) -> None:
        self._definitions[feature] = definition

    def get(self, feature: str) -> FeatureDefinition | None:
        return self._definitions.get(feature)

    def has(self, feature: str) -> bool:
        return feature in self._definitions
