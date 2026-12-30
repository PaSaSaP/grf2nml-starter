"""Adapters bridging existing HOUSE formatters to PropertyResult."""

from __future__ import annotations

from ..property_specs import PropertyContext, PropertyResult, PropertySpec

from .house_properties.availability_mask import _adapt_house_availability_mask
from .house_properties.animation_frames import _adapt_house_animation_frames
from .house_properties.probability import _adapt_house_probability
from .house_properties.random_colours import _adapt_house_random_colours
from .house_properties.text_id import _adapt_house_text_id
from .house_properties.watched_cargo_types import _adapt_house_watched_cargo_types
from .house_properties.callback_flags import _adapt_house_callback_flags
from .house_properties.building_flags import _adapt_house_flags
from .house_properties.years import _adapt_house_years_available
from .house_properties.accepted_cargos import _adapt_house_accepted_cargos


def _emit_extra_flags(lines: list[str], value: object) -> None:
    if isinstance(value, int) and not isinstance(value, bool):
        if value & 0x01:
            lines.append(
                "        // TODO: extra_flags bit 0 (generation only) "
                "has no NML equivalent"
            )
        unmapped = value & ~0x0F
        if unmapped:
            lines.append(
                f"        // TODO: Unmapped extra_flags bits: 0x{unmapped:X}"
            )
    else:
        lines.append(f"        // TODO: Cannot decode extra_flags: {value!r}")


def _adapt_house_extra_flags(
    value: object, spec: PropertySpec, context: PropertyContext
) -> PropertyResult:
    _lines: list[str] = []
    _emit_extra_flags(_lines, value)
    return PropertyResult(lines=tuple(_lines))


def _adapt_house_accepted_cargos(
    value: object, spec: PropertySpec, context: PropertyContext
) -> PropertyResult:
    from ..house_define import _format_house_accepted_cargo_lines

    lines = _format_house_accepted_cargo_lines(
        context.values.get("accepted_cargo"),
        context.values.get("tile_acceptance"),
        context.values.get("passengers_acceptance"),
        context.values.get("mail_acceptance"),
        context.values.get("goods_acceptance"),
        context.cargo_table,
    )
    return PropertyResult(lines=tuple(lines))
