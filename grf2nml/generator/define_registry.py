"""Define registry: maps feature names to their FeatureDefinition."""

from __future__ import annotations

from .property_specs import FeatureDefinition


class DefineRegistry:
    def __init__(self) -> None:
        self._definitions: dict[str, FeatureDefinition] = {}

    def register(self, feature: str, definition: FeatureDefinition) -> None:
        self._definitions[feature] = definition

    def get(self, feature: str) -> FeatureDefinition:
        try:
            return self._definitions[feature]
        except KeyError:
            raise KeyError(f"Unknown feature: {feature}") from None


    def has(self, feature: str) -> bool:
        return feature in self._definitions

    def features(self) -> tuple[str, ...]:
        return tuple(self._definitions.keys())


# Shared registry instance for the generator.
REGISTRY: DefineRegistry = DefineRegistry()
