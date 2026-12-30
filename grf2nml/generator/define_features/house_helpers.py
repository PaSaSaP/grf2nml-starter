
from collections.abc import Callable
from ..define_features.house_registry import HOUSE_REGISTRY
from ..property_specs import PropertyContext, PropertyResult, PropertyValue


def _format_house_property(name: str, value: PropertyValue, property_context: PropertyContext) -> PropertyResult:
    spec = HOUSE_REGISTRY.get_property(name)
    from ..property_handlers import get_handler
    return get_handler(spec.handler).format(value, spec, property_context)


def get_format_property(
    property_context: PropertyContext,
) -> Callable[[str, PropertyValue], PropertyResult]:

    def formatter(name: str, value: PropertyValue) -> PropertyResult:
        return _format_house_property(name, value, property_context)

    return formatter


def _value_lines(format_property: Callable[[str, PropertyValue], PropertyResult], name: str, target: str, value: PropertyValue) -> list[str]:
    res = format_property(name, value)
    if res.value is not None:
        return [f"        {target}: {res.value};"]
    if res.todo is not None:
        return [f"        {res.todo}"]
    return []


def get_property_lines(
    format_property: Callable[[str, PropertyValue], PropertyResult],
) -> Callable[[str, str, PropertyValue], list[str]]:

    def value_lines(name: str, target: str, value: PropertyValue) -> list[str]:
        return _value_lines(format_property, name, target, value)

    return value_lines

