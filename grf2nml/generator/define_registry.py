"""Define registry: maps feature names to their FeatureDefinition."""

from __future__ import annotations

from .property_specs import FeatureDefinition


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

  def features(self) -> tuple[str, ...]:
    return tuple(self._definitions.keys())


# Shared registry instance for the generator.
REGISTRY: DefineRegistry = DefineRegistry()
