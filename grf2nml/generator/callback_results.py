"""Documented callback return-code constants.

The mappings are derived exclusively from the local documentation in
``external_doc``.  Only exact numeric return values are considered; values
with additional bits or expressions are left untouched by the generator.

Bitmask/flag/cost returns (for example ``every_32_days`` and ``refit_cost``),
plain booleans, strings, cargo IDs and palette values are intentionally not
mapped: their numeric values do not uniquely identify a named result.  The
local documentation defines ``CB_RESULT_LOCATION_ALLOW`` as 0x400, not as 12.
"""

from __future__ import annotations

import ast
import re
from collections.abc import Collection

_LOCATION_CODES = {
    0x400: "CB_RESULT_LOCATION_ALLOW",
    0x401: "CB_RESULT_LOCATION_DISALLOW",
    0x402: "CB_RESULT_LOCATION_DISALLOW_ONLY_RAINFOREST",
    0x403: "CB_RESULT_LOCATION_DISALLOW_ONLY_DESERT",
    0x404: "CB_RESULT_LOCATION_DISALLOW_ONLY_ABOVE_SNOWLINE",
    0x405: "CB_RESULT_LOCATION_DISALLOW_ONLY_BELOW_SNOWLINE",
    0x406: "CB_RESULT_LOCATION_DISALLOW_NOT_ON_OPEN_SEA",
    0x407: "CB_RESULT_LOCATION_DISALLOW_NOT_ON_CANAL",
    0x408: "CB_RESULT_LOCATION_DISALLOW_NOT_ON_RIVER",
}

_PRODUCTION_CHANGE_CODES = {
    0x00: "CB_RESULT_IND_PROD_NO_CHANGE",
    0x01: "CB_RESULT_IND_PROD_HALF",
    0x02: "CB_RESULT_IND_PROD_DOUBLE",
    0x03: "CB_RESULT_IND_PROD_CLOSE",
    0x04: "CB_RESULT_IND_PROD_RANDOM",
    0x05: "CB_RESULT_IND_PROD_DIVIDE_BY_4",
    0x06: "CB_RESULT_IND_PROD_DIVIDE_BY_8",
    0x07: "CB_RESULT_IND_PROD_DIVIDE_BY_16",
    0x08: "CB_RESULT_IND_PROD_DIVIDE_BY_32",
    0x09: "CB_RESULT_IND_PROD_MULTIPLY_BY_4",
    0x0A: "CB_RESULT_IND_PROD_MULTIPLY_BY_8",
    0x0B: "CB_RESULT_IND_PROD_MULTIPLY_BY_16",
    0x0C: "CB_RESULT_IND_PROD_MULTIPLY_BY_32",
    0x0D: "CB_RESULT_IND_PROD_DECREMENT_BY_1",
    0x0E: "CB_RESULT_IND_PROD_INCREMENT_BY_1",
    0x0F: "CB_RESULT_IND_PROD_SET_BY_0x100",
}

CALLBACK_RESULT_CODES: dict[str, dict[int, str]] = {
    "location_check": _LOCATION_CODES,
    "tile_check": _LOCATION_CODES,
    "construction_probability": {
        0x0000: "CB_RESULT_IND_NO_CONSTRUCTION",
        0x0100: "CB_RESULT_IND_PROBABILITY_FROM_PROPERTY",
    },
    "random_prod_change": _PRODUCTION_CHANGE_CODES,
    "monthly_prod_change": _PRODUCTION_CHANGE_CODES,
    "cargo_subtype_display": {
        0x400: "CB_RESULT_NO_TEXT",
        0x401: "CB_RESULT_IND_NO_TEXT_NO_AMOUNT",
    },
    "anim_control": {
        0xFD: "CB_RESULT_DO_NOTHING",
        0xFE: "CB_RESULT_START_ANIMATION",
        0xFF: "CB_RESULT_STOP_ANIMATION",
    },
    "anim_next_frame": {
        0xFE: "CB_RESULT_NEXT_FRAME",
        0xFF: "CB_RESULT_STOP_ANIMATION",
    },
    "foundations": {
        0x00: "CB_RESULT_NO_FOUNDATIONS",
        0x01: "CB_RESULT_FOUNDATIONS",
    },
    "autoslope": {
        0x00: "CB_RESULT_AUTOSLOPE",
        0x01: "CB_RESULT_NO_AUTOSLOPE",
    },
    "can_attach_wagon": {
        0x400: "CB_RESULT_ATTACH_ALLOW_IF_RAILTYPES",
        0x401: "CB_RESULT_ATTACH_ALLOW",
        0x402: "CB_RESULT_ATTACH_DISALLOW",
    },
    "articulated_part": {
        0x7FFF: "CB_RESULT_NO_MORE_ARTICULATED_PARTS",
        0x4000: "CB_RESULT_REVERSED_VEHICLE",
    },
    "sound_effect": {
        0x7EFF: "CB_RESULT_NO_SOUND",
    },
    "cargo_subtype_text": {
        0x400: "CB_RESULT_NO_TEXT",
    },
    "start_stop": {
        0x400: "CB_RESULT_NO_TEXT",
    },
    "create_effect": {
        0x2000: "CB_RESULT_CREATE_EFFECT_CENTER",
        0x4000: "CB_RESULT_CREATE_EFFECT_NO_ROTATION",
    },
}

_PLAIN_RETURN = re.compile(r"return\s+(?:0[xX][0-9A-Fa-f]+|\d+)\s*;")


def callback_return_constant(
    value: int,
    callback_names: Collection[str] | None,
) -> str | None:
    """Return the shared NML constant for *value* in every callback context.

    Returns ``None`` when the value is not mapped by every callback or when
    the callbacks disagree.  This prevents replacing a value in a switch that
    is shared by callbacks with different meanings.
    """

    if not callback_names:
        return None
    mapping_dicts = [
        mapping
        for mapping in (
            CALLBACK_RESULT_CODES.get(name) for name in callback_names
        )
        if mapping is not None
    ]
    if len(mapping_dicts) != len(set(callback_names)):
        return None
    if any(value not in mapping for mapping in mapping_dicts):
        return None
    constants = {mapping[value] for mapping in mapping_dicts}
    if len(constants) != 1:
        return None
    return constants.pop()


def apply_callback_return_codes(
    return_value: str,
    callback_names: Collection[str] | None,
) -> str:
    """Replace a plain numeric return with its named constant, if unique."""

    if not callback_names or not _PLAIN_RETURN.fullmatch(return_value):
        return return_value
    match = _PLAIN_RETURN.fullmatch(return_value)
    assert match is not None
    expression = match.group(0)[len("return ") : -1]
    try:
        value = ast.literal_eval(expression)
    except (ValueError, SyntaxError):
        return return_value
    if not isinstance(value, int) or isinstance(value, bool):
        return return_value
    constant = callback_return_constant(value, callback_names)
    if constant is None:
        return return_value
    return f"return {constant};"