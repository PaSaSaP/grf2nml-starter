"""Typed property specifications and feature definitions for Define handling."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Union, TYPE_CHECKING
from collections.abc import Callable

if TYPE_CHECKING:
  from ..label_tables import ConversionTables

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
class PropertyResult:
  value: str | None = None
  todo: str | None = None
  lines: tuple[str, ...] = ()
  handled: bool = True

  def render_lines(
    self,
    target_name: str,
    source_name: str | None = None,
    original_value: object = None,
  ) -> list[str]:
    if self.lines:
      return list(self.lines)
    if self.value is not None:
      return [f"        {target_name}: {self.value};"]
    if self.todo is not None:
      return [f"        {self.todo}"]
    if source_name is not None:
      return [f"        // TODO: Cannot decode {source_name}: {original_value!r}"]
    return []


from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
  from ..cargotable import CargoTable


@dataclass(frozen=True)
class PropertyContext:
  values: dict[str, PropertyValue] = field(default_factory=dict)
  cargo_table: CargoTable | None = None
  conversion_tables: ConversionTables | None = None
  missing: list[int] = field(default_factory=list)
  value: str | None = None
  todo: str | None = None
  lines: tuple[str, ...] = ()
  handled: bool = True

  @property
  def railtyable_table(self):
    if self.conversion_tables is not None:
      return self.conversion_tables.effective_railtyable_table
    return None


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
  formatter: Callable[[PropertyValue, PropertySpec, PropertyContext], PropertyResult]


HandlerConfig = DirectConfig | BitmaskConfig | MultiFieldBitmaskConfig | EnumConfig | NumericConfig | SpecialConfig


@dataclass(frozen=True)
class PropertySpec:
  grf_name: str
  nml_name: str
  handler: str
  config: HandlerConfig = field(default_factory=DirectConfig)


@dataclass(frozen=True)
class FeatureDefinition:
  feat_feature: str
  properties: dict[str, PropertySpec] = field(default_factory=dict)

  def get_property(self, property_name: str) -> PropertySpec:
    try:
      return self.properties[property_name]
    except KeyError:
      raise KeyError(f"Unknown property: {property_name}") from None


class DefineRegistry:
  def __init__(self) -> None:
    self._definitions: dict[str, FeatureDefinition] = {}

  def register(self, feat_feature: str, definition: FeatureDefinition) -> None:
    self._definitions[feat_feature] = definition

  def get(self, feat_feature: str) -> FeatureDefinition:
    try:
      return self._definitions[feat_feature]
    except KeyError:
      raise KeyError(f"Unknown feature: {feat_feature}") from None

  def has(self, feat_feature: str) -> bool:
    return feat_feature in self._definitions
