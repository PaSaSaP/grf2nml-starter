"""TRAIN callback_flags property: formatter, adapter and registration.

Merges property 0x1E (low byte) and 0x31 (high byte) into a single
VEH_CBF bitmask. Bits: CB10=0, CB11=1, CB12=2, CB15=3, CB16=4, CB19=5,
CB2D=6, CB33=7, CB161=8, CB163=9.
"""

from __future__ import annotations

from ...property_specs import (
    PropertyContext,
    PropertyResult,
    PropertySpec,
    SpecialConfig,
)

_CALLBACK_FLAG_MAP = {
    0x0001: "CB10",
    0x0002: "CB11",
    0x0004: "CB12",
    0x0008: "CB15",
    0x0010: "CB16",
    0x0020: "CB19",
    0x0040: "CB2D",
    0x0080: "CB33",
    0x0100: "CB161",
    0x0200: "CB163",
}


def _format_train_callback_flags(
    flags_low: object, flags_high: object
) -> tuple[str | None, str | None]:
    if (
        flags_low is not None
        and (not isinstance(flags_low, int) or isinstance(flags_low, bool))
    ) or (
        flags_high is not None
        and (not isinstance(flags_high, int) or isinstance(flags_high, bool))
    ):
        return None, "// TODO: Cannot decode callback_flags"
    low = flags_low if isinstance(flags_low, int) and not isinstance(flags_low, bool) else 0
    high = (
        flags_high
        if isinstance(flags_high, int) and not isinstance(flags_high, bool)
        else 0
    )
    combined = low | (high << 8)
    parts = [name for mask, name in _CALLBACK_FLAG_MAP.items() if combined & mask]
    unknown = combined & ~sum(_CALLBACK_FLAG_MAP.keys())
    if unknown:
        return None, f"// TODO: Unknown callback_flags bits: 0x{unknown:X}"
    if not parts:
        return None, None
    return f"bitmask({', '.join(parts)})", None


def _adapt_train_callback_flags(
    value: object, spec: PropertySpec, context: PropertyContext
) -> PropertyResult:
    flags_low = context.values.get("callback_flags")
    flags_high = context.values.get("callback_flags_high")
    formatted, todo = _format_train_callback_flags(flags_low, flags_high)
    return PropertyResult(value=formatted, todo=todo)


CALLBACK_FLAGS_SPEC = PropertySpec(
    "callback_flags",
    "callback_flags",
    "special",
    SpecialConfig(formatter=_adapt_train_callback_flags),
)
