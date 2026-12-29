"""Common property handlers for Define generation."""

from __future__ import annotations

from .bitmask import _format_bitmask
from .property_specs import (
    BitmaskConfig,
    DirectConfig,
    EnumConfig,
    MultiFieldBitmaskConfig,
    NumericConfig,
    PropertySpec,
    PropertyValue,
    SpecialConfig,
)


class DirectHandler:
    def format(self, value: PropertyValue, spec: PropertySpec) -> str:
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError(f"Cannot decode {spec.grf_name}: {value!r}")
        return str(value)


class BitmaskHandler:
    def format(self, value: PropertyValue, spec: PropertySpec) -> str:
        cfg = spec.config
        if not isinstance(cfg, BitmaskConfig):
            raise ValueError(f"Invalid config for {spec.grf_name}")
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            raise ValueError(f"Cannot decode {spec.grf_name}: {value!r}")
        result, todo = _format_bitmask(value, cfg.flags, spec.nml_name, nml_bitmask=True)
        if todo is not None:
            raise ValueError(todo)
        return result if result is not None else "0"


class EnumHandler:
    def format(self, value: PropertyValue, spec: PropertySpec) -> str:
        cfg = spec.config
        if not isinstance(cfg, EnumConfig):
            raise ValueError(f"Invalid config for {spec.grf_name}")
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError(f"Cannot decode {spec.grf_name}: {value!r}")
        if value not in cfg.mapping:
            raise ValueError(f"Unknown {spec.grf_name} value: {value!r}")
        return cfg.mapping[value]


class NumericHandler:
    def format(self, value: PropertyValue, spec: PropertySpec) -> str:
        cfg = spec.config
        if not isinstance(cfg, NumericConfig):
            raise ValueError(f"Invalid config for {spec.grf_name}")
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError(f"Cannot decode {spec.grf_name}: {value!r}")
        return f"{value}{cfg.suffix}"


class MultiFieldBitmaskHandler:
    def format(self, value: PropertyValue, spec: PropertySpec) -> str:
        cfg = spec.config
        if not isinstance(cfg, MultiFieldBitmaskConfig):
            raise ValueError(f"Invalid config for {spec.grf_name}")
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            raise ValueError(f"Cannot decode {spec.grf_name}: {value!r}")
        parts: list[str] = []
        for field in cfg.fields:
            field_value = (value >> field.shift) & field.mask
            parts.append(f"{field.name}: {field_value}")
        return ", ".join(parts)


class SpecialHandler:
    def format(self, value: PropertyValue, spec: PropertySpec) -> str:
        cfg = spec.config
        if not isinstance(cfg, SpecialConfig):
            raise ValueError(f"Invalid config for {spec.grf_name}")
        return cfg.formatter(value, spec)


HANDLERS: dict[str, object] = {
    "direct": DirectHandler(),
    "bitmask": BitmaskHandler(),
    "enum": EnumHandler(),
    "numeric": NumericHandler(),
    "multifield_bitmask": MultiFieldBitmaskHandler(),
    "special": SpecialHandler(),
}


def get_handler(name: str):
    if name not in HANDLERS:
        raise KeyError(f"Unknown handler: {name}")
    return HANDLERS[name]
