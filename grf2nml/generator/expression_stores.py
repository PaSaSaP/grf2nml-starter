"""Struktury danych, cache, rejestry i wyrażenia regularne dla przetwarzania wyrażeń."""

import re

from .constants import (
    CALLBACK_VARIABLE_CONSTANT_CONTEXTS,
    CONSTANT_CONTEXT_PREFIXES,
    CONSTANT_CONTEXT_PREFERENCES,
    INDUSTRY_VARIABLE_ALIASES,
    VARIABLE_CONSTANT_CONTEXTS,
)
from .loader import (
    ACTION2_VARIABLE_TABLES,
    GLOBAL_CONSTANT_NUMBERS,
    GLOBAL_CONSTANT_NUMERIC_NAMES,
    VA2_VARIABLE_TABLES,
)


_GLOBAL_CONSTANT_NAMES_BY_VALUE: dict[tuple[str | None, int], list[str]] = {}

for _context_name, _prefixes in CONSTANT_CONTEXT_PREFIXES.items():
    for _const_name in GLOBAL_CONSTANT_NUMERIC_NAMES:
        _const_value = GLOBAL_CONSTANT_NUMBERS.get(_const_name)
        if _const_value is None:
            continue
        if not _const_name.startswith(_prefixes):
            continue
        if _context_name == "sound_effect" and _const_name.startswith("SOUND_EVENT_"):
            continue
        _GLOBAL_CONSTANT_NAMES_BY_VALUE.setdefault(
            (_context_name, _const_value), []
        ).append(_const_name)


_GROUND_SPRITE_FAMILIES = {
    3924: "GROUNDSPRITE_CLEARED",
    3943: "GROUNDSPRITE_GRASS_1_3",
    3962: "GROUNDSPRITE_GRASS_2_3",
    3981: "GROUNDSPRITE_NORMAL",
    4493: "GROUNDSPRITE_SNOW_1_4",
    4512: "GROUNDSPRITE_SNOW_2_4",
    4531: "GROUNDSPRITE_SNOW_3_4",
    4550: "GROUNDSPRITE_SNOW_4_4",
}


_SLOPE_OFFSET_TO_NAME = {
    0: None,
    1: "SLOPE_W",
    2: "SLOPE_S",
    3: "SLOPE_SW",
    4: "SLOPE_E",
    5: "SLOPE_EW",
    6: "SLOPE_SE",
    7: "SLOPE_WSE",
    8: "SLOPE_N",
    9: "SLOPE_NW",
    10: "SLOPE_NS",
    11: "SLOPE_NWS",
    12: "SLOPE_NE",
    13: "SLOPE_ENW",
    14: "SLOPE_SEN",
    15: "SLOPE_STEEP_N",
    16: "SLOPE_STEEP_S",
    17: "SLOPE_STEEP_W",
    18: "SLOPE_STEEP_E",
}


_STEEP_SLOPES = {"SLOPE_STEEP_N", "SLOPE_STEEP_S", "SLOPE_STEEP_W", "SLOPE_STEEP_E"}


_FORMAT_EXPRESSION_CONSTANTS_CACHE: dict[
    tuple[str, str, frozenset[tuple[str, str]] | None, tuple[tuple[int, str], ...] | None],
    str,
] = {}


_VAR_BRACKET_INDEX_RE = re.compile(r"^(?:0[xX][0-9A-Fa-f]+|\d+)$")


_CARGO_TOKEN_RE = re.compile(r"\b(CARGO_INPUT|CARGO_OUTPUT)_(\d+)\b")


_PYTHON_KEYWORD_ARG_RE = re.compile(r"\b(and|or)(?=\s*=)")


_LOAD_ADDRESS_CALL_RE = re.compile(
    r"\bLOAD_(TEMP|PERM)\((0x[0-9A-Fa-f]+|\d+)\)"
)


_TEMP_PERM_CALL_RE = re.compile(r"\b(LOAD|STORE)_(TEMP|PERM)\(")


_NUMBER_ADDRESS_RE = re.compile(r"0[xX][0-9A-Fa-f]+|[0-9]+")


_VARIABLE_TABLE_INDEX: dict[tuple[str, int], list[tuple[str, dict[str, object]]]] = {}

for _vtable_feature, _vtable in VA2_VARIABLE_TABLES.items():
    for _vtable_name, _vtable_entry in _vtable.items():
        _vtable_var_id = _vtable_entry.get("var")
        if isinstance(_vtable_var_id, int):
            _VARIABLE_TABLE_INDEX.setdefault(
                (_vtable_feature, _vtable_var_id), []
            ).append((_vtable_name, _vtable_entry))


for _vtable_feature, _vtable in ACTION2_VARIABLE_TABLES.items():
    for _vtable_name, _vtable_entry in _vtable.items():
        _vtable_var_id = _vtable_entry.get("var")
        if isinstance(_vtable_var_id, int):
            _VARIABLE_TABLE_INDEX.setdefault(
                (_vtable_feature, _vtable_var_id), []
            ).append((_vtable_name, _vtable_entry))
