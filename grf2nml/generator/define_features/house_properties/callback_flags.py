"""HOUSE callback_flags property: formatter, adapter and registration."""

from __future__ import annotations

from ...bitmask import _format_bitmask
from ...constants import HOUSE_CALLBACK_FLAGS
from ...property_specs import (
    PropertyContext,
    PropertyResult,
    PropertySpec,
    SpecialConfig,
)


def _format_house_callback_flags(value: object) -> tuple[str | None, str | None]:
    if not isinstance(value, int) or isinstance(value, bool) or value < 0:
        return None, f"// TODO: Cannot decode house callback flags: {value!r}"
    if value == 0:
        return "0", None
    return _format_bitmask(value, HOUSE_CALLBACK_FLAGS, "callback_flags", nml_bitmask=True)


def _adapt_house_callback_flags(
    value: object, spec: PropertySpec, context: PropertyContext
) -> PropertyResult:
    cb1 = context.values.get("cb_flags1")
    cb2 = context.values.get("cb_flags2")
    callback_value: str | None = None
    callback_todo: str | None = None
    if cb1 is not None or cb2 is not None:
        if (
            (cb1 is None or (isinstance(cb1, int) and not isinstance(cb1, bool)))
            and (
                cb2 is None
                or (isinstance(cb2, int) and not isinstance(cb2, bool))
            )
        ):
            first = cb1 if isinstance(cb1, int) and not isinstance(cb1, bool) else 0
            second = (
                cb2 if isinstance(cb2, int) and not isinstance(cb2, bool) else 0
            )
            callback_value, callback_todo = _format_house_callback_flags(
                first | (second << 8)
            )
        else:
            callback_todo = "// TODO: Cannot decode house callback flags"
    return PropertyResult(value=callback_value, todo=callback_todo)


CALLBACK_FLAGS_SPEC = PropertySpec(
    "cb_flags1",
    "callback_flags",
    "special",
    SpecialConfig(formatter=_adapt_house_callback_flags),
)
