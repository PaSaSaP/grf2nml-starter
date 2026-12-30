"""HOUSE animation_frames property: formatter, adapter and registration."""

from __future__ import annotations

from ...property_specs import (
    PropertyContext,
    PropertyResult,
    PropertySpec,
    SpecialConfig,
)


def _format_house_animation_frames(value: object) -> tuple[str | None, str | None]:
    if not isinstance(value, int) or isinstance(value, bool):
        return None, f"// TODO: Cannot decode animation_frames: {value!r}"
    frames = (value & 0x7F) + 1
    if frames > 128:
        return None, "// TODO: animation_frames too large"
    mode = "ANIMATION_LOOPING" if value & 0x80 else "ANIMATION_NON_LOOPING"
    return f"[{mode}, {frames}]", None


def _adapt_house_animation_frames(
    value: object, spec: PropertySpec, context: PropertyContext
) -> PropertyResult:
    info, todo = _format_house_animation_frames(value)
    return PropertyResult(value=info, todo=todo)


ANIMATION_FRAMES_SPEC = PropertySpec(
    "animation_frames",
    "animation_info",
    "special",
    SpecialConfig(formatter=_adapt_house_animation_frames),
)