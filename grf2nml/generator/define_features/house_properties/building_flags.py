"""HOUSE building_flags property: formatter, adapter and registration."""

from __future__ import annotations

from ...property_specs import (
    PropertyContext,
    PropertyResult,
    PropertySpec,
    SpecialConfig,
)


def _format_house_building_flags(
    flags: object, extra_flags: object
) -> tuple[str | None, str | None]:
    if (
        flags is not None
        and (not isinstance(flags, int) or isinstance(flags, bool))
    ) or (
        extra_flags is not None
        and (not isinstance(extra_flags, int) or isinstance(extra_flags, bool))
    ):
        return None, "// TODO: Cannot decode house building flags"
    flag_value = (
        flags if isinstance(flags, int) and not isinstance(flags, bool) else 0
    )
    extra_value = (
        extra_flags
        if isinstance(extra_flags, int) and not isinstance(extra_flags, bool)
        else 0
    )
    unknown_flags = flag_value & ~0xFF
    unknown_extra = extra_value & ~0x0F
    if unknown_flags:
        return None, f"// TODO: Unknown house flags bits: 0x{unknown_flags:02X}"
    if unknown_extra:
        return None, f"// TODO: Unknown house extra_flags bits: 0x{unknown_extra:02X}"
    if extra_value & 0x01:
        return None, "// TODO: Unsupported house extra_flags bit 0x01 (generation only)"
    parts = []
    if flag_value & 0x02:
        parts.append("HOUSE_FLAG_NOT_SLOPED")
    if flag_value & 0x20:
        parts.append("HOUSE_FLAG_ANIMATE")
    if flag_value & 0x40:
        parts.append("HOUSE_FLAG_CHURCH")
    if flag_value & 0x80:
        parts.append("HOUSE_FLAG_STADIUM")
    if extra_value & 0x02:
        parts.append("HOUSE_FLAG_PROTECTED")
    if extra_value & 0x04:
        parts.append("HOUSE_FLAG_SYNC_CALLBACK")
    if extra_value & 0x08:
        parts.append("HOUSE_FLAG_RANDOM_ANIMATION")
    if not parts:
        return None, None
    return f"bitmask({', '.join(parts)})", None


def _adapt_house_flags(
    value: object, spec: PropertySpec, context: PropertyContext
) -> PropertyResult:
    extra_flags = context.values.get("extra_flags")
    building_flags, building_flags_todo = _format_house_building_flags(value, extra_flags)
    return PropertyResult(value=building_flags, todo=building_flags_todo)


BUILDING_FLAGS_SPEC = PropertySpec(
    "flags",
    "building_flags",
    "special",
    SpecialConfig(formatter=_adapt_house_flags),
)
