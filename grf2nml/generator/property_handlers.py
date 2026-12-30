"""Common property handlers for Define generation."""

from __future__ import annotations

from .bitmask import _format_bitmask
from .property_specs import (
    PropertyContext,
    BitmaskConfig,
    DirectConfig,
    EnumConfig,
    MultiFieldBitmaskConfig,
    NumericConfig,
    PropertyResult,
    PropertySpec,
    PropertyValue,
    SpecialConfig,
)


class BaseHandler:
    pass


class DirectHandler(BaseHandler):
    def format(self, value: PropertyValue, spec: PropertySpec, context: PropertyContext) -> PropertyResult:
        if isinstance(value, bool) or not isinstance(value, int):
            return PropertyResult(todo=f"// TODO: Cannot decode {spec.grf_name}: {value!r}")
        return PropertyResult(value=str(value))


class BitmaskHandler(BaseHandler):
    def format(self, value: PropertyValue, spec: PropertySpec, context: PropertyContext) -> PropertyResult:
        cfg = spec.config
        if not isinstance(cfg, BitmaskConfig):
            return PropertyResult(todo=f"// TODO: Invalid config for {spec.grf_name}")
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            return PropertyResult(todo=f"// TODO: Cannot decode {spec.grf_name}: {value!r}")
        result, todo = _format_bitmask(value, cfg.flags, spec.nml_name, nml_bitmask=True)
        if todo is not None:
            return PropertyResult(todo=todo)
        return PropertyResult(value=result if result is not None else "0")


class EnumHandler(BaseHandler):
    def format(self, value: PropertyValue, spec: PropertySpec, context: PropertyContext) -> PropertyResult:
        cfg = spec.config
        if not isinstance(cfg, EnumConfig):
            return PropertyResult(todo=f"// TODO: Invalid config for {spec.grf_name}")
        if isinstance(value, bool) or not isinstance(value, int):
            return PropertyResult(todo=f"// TODO: Cannot decode {spec.grf_name}: {value!r}")
        if value not in cfg.mapping:
            return PropertyResult(todo=f"// TODO: Unknown {spec.grf_name} value: {value!r}")
        return PropertyResult(value=cfg.mapping[value])


class NumericHandler(BaseHandler):
    def format(self, value: PropertyValue, spec: PropertySpec, context: PropertyContext) -> PropertyResult:
        cfg = spec.config
        if not isinstance(cfg, NumericConfig):
            return PropertyResult(todo=f"// TODO: Invalid config for {spec.grf_name}")
        if isinstance(value, bool) or not isinstance(value, int):
            return PropertyResult(todo=f"// TODO: Cannot decode {spec.grf_name}: {value!r}")
        return PropertyResult(value=f"{value}{cfg.suffix}")


class MultiFieldBitmaskHandler(BaseHandler):
    def format(self, value: PropertyValue, spec: PropertySpec, context: PropertyContext) -> PropertyResult:
        cfg = spec.config
        if not isinstance(cfg, MultiFieldBitmaskConfig):
            return PropertyResult(todo=f"// TODO: Invalid config for {spec.grf_name}")
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            return PropertyResult(todo=f"// TODO: Cannot decode {spec.grf_name}: {value!r}")
        parts: list[str] = []
        for field in cfg.fields:
            field_value = (value >> field.shift) & field.mask
            parts.append(f"{field.name}: {field_value}")
        return PropertyResult(value=", ".join(parts))


class SpecialHandler(BaseHandler):
    def format(self, value: PropertyValue, spec: PropertySpec, context: PropertyContext) -> PropertyResult:
        cfg = spec.config
        if not isinstance(cfg, SpecialConfig):
            return PropertyResult(todo=f"// TODO: Invalid config for {spec.grf_name}")
        return cfg.formatter(value, spec, context)


HANDLERS: dict[str, BaseHandler] = {
    "direct": DirectHandler(),
    "bitmask": BitmaskHandler(),
    "enum": EnumHandler(),
    "numeric": NumericHandler(),
    "multifield_bitmask": MultiFieldBitmaskHandler(),
    "special": SpecialHandler(),
}


def get_handler(name: str) -> BaseHandler:
    if name not in HANDLERS:
        raise KeyError(f"Unknown handler: {name}")
    return HANDLERS[name]
