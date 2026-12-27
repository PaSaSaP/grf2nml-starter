"""Central mapping of Action2/VA2 global variables to NML names."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class _GlobalVariable:
    var: int
    start: int
    size: int
    name: str
    full_dword: bool = False
    logical_mask: int | None = None


_GLOBAL_VARIABLES: tuple[_GlobalVariable, ...] = (
    _GlobalVariable(0x02, 0, 8, "current_month"),
    _GlobalVariable(0x02, 8, 5, "current_day_of_month"),
    _GlobalVariable(0x02, 15, 1, "is_leapyear"),
    _GlobalVariable(0x02, 16, 9, "current_day_of_year"),
    _GlobalVariable(0x82, 0, 8, "current_month"),
    _GlobalVariable(0x82, 8, 5, "current_day_of_month"),
    _GlobalVariable(0x82, 15, 1, "is_leapyear"),
    _GlobalVariable(0x82, 16, 9, "current_day_of_year"),
    # Climate is documented as values 0-3; the low nibble is the canonical
    # logical mask.  Full byte/dword forms remain accepted as before.
    _GlobalVariable(0x03, 0, 8, "climate", full_dword=True, logical_mask=0xF),
    _GlobalVariable(0x83, 0, 8, "climate", full_dword=True, logical_mask=0xF),
    _GlobalVariable(0x06, 4, 1, "traffic_side"),
    _GlobalVariable(0x86, 4, 1, "traffic_side"),
    _GlobalVariable(0x0A, 0, 16, "animation_counter"),
    _GlobalVariable(0x8A, 0, 16, "animation_counter"),
    _GlobalVariable(0x0B, 0, 32, "ttdpatch_version"),
    _GlobalVariable(0x8B, 0, 32, "ttdpatch_version"),
    _GlobalVariable(0x0C, 0, 16, "current_callback"),
    _GlobalVariable(0x0D, 0, 8, "current_palette"),
    _GlobalVariable(0x8D, 0, 8, "current_palette"),
    _GlobalVariable(0x0E, 0, 8, "traininfo_y_offset"),
    _GlobalVariable(0x8E, 0, 8, "traininfo_y_offset"),
    _GlobalVariable(0x10, 0, 32, "extra_callback_info1"),
    _GlobalVariable(0x12, 0, 8, "game_mode"),
    _GlobalVariable(0x92, 0, 8, "game_mode"),
    _GlobalVariable(0x18, 0, 32, "extra_callback_info2"),
    _GlobalVariable(0x1B, 0, 6, "display_options"),
    _GlobalVariable(0x1C, 0, 32, "last_computed_result"),
    _GlobalVariable(0x1D, 0, 32, "ttd_platform"),
    _GlobalVariable(0x9D, 0, 32, "ttd_platform"),
    _GlobalVariable(0x20, 0, 8, "snowline_height"),
    _GlobalVariable(0x21, 0, 32, "openttd_version"),
    _GlobalVariable(0xA1, 0, 32, "openttd_version"),
    _GlobalVariable(0x22, 0, 8, "difficulty_level"),
    _GlobalVariable(0xA2, 0, 8, "difficulty_level"),
    _GlobalVariable(0x23, 0, 32, "current_date"),
    _GlobalVariable(0xA3, 0, 32, "current_date"),
    _GlobalVariable(0x24, 0, 32, "current_year"),
    _GlobalVariable(0xA4, 0, 32, "current_year"),
    _GlobalVariable(0x84, 0, 32, "loading_stage"),
    _GlobalVariable(0x85, 0, 8, "ttdpatch_flags"),
)

_VA2_GLOBALS: tuple[_GlobalVariable, ...] = tuple(
    entry for entry in _GLOBAL_VARIABLES if entry.var < 0x80
)
_ACTION79_GLOBALS: tuple[_GlobalVariable, ...] = tuple(
    entry for entry in _GLOBAL_VARIABLES if entry.var >= 0x80
)


def _matches(
    entry: _GlobalVariable,
    variable_id: int,
    start: int,
    mask: int,
    mask_explicit: bool,
    allow_logical_mask: bool = True,
) -> bool:
    if entry.var != variable_id:
        return False
    if not mask_explicit:
        return entry.start == 0
    if entry.start != start:
        return False
    if mask == 0xFFFFFFFF and entry.size == 32:
        return True
    if entry.full_dword and start == 0 and mask == 0xFFFFFFFF:
        return True
    if (
        allow_logical_mask
        and entry.logical_mask is not None
        and mask == entry.logical_mask
    ):
        return True
    return mask == (1 << entry.size) - 1 and entry.size == mask.bit_length()


def resolve_global_var(
    variable_id: int,
    start: int,
    mask: int,
    mask_explicit: bool,
    param: object,
    *,
    action79: bool | None = None,
    allow_logical_mask: bool = True,
) -> str | None:
    """Return the NML name for an exact global variable slice, or None.

    ``action79`` selects the global-variable numbering space:
    - ``None``: search both VarAction2 and Action 7/9/D entries (the
      historical default; used by Action 7/9/D condition formatting and the
      generic ``FEAT_GLOBALVARS`` feature).
    - ``False``: search only VarAction2-numbered entries (``var < 0x80``).
      An Action 7/9/D number (``0x80 + param``) is never matched here, so a
      VarAction2 variable such as ``0x92`` is not confused with
      ``game_mode``.
    - ``True``: search only Action 7/9/D-numbered entries (``var >= 0x80``).
    ``allow_logical_mask`` enables a variable's canonical logical mask in
    addition to its full storage mask (e.g. the low nibble of climate).
    """

    if param is not None:
        return None

    if action79 is None:
        entries = _GLOBAL_VARIABLES
    elif action79:
        entries = _ACTION79_GLOBALS
    else:
        entries = _VA2_GLOBALS
    for entry in entries:
        if _matches(
            entry,
            variable_id,
            start,
            mask,
            mask_explicit,
            allow_logical_mask=allow_logical_mask,
        ):
            return entry.name
    return None


def resolve_global_var_expression(
    variable_id: int,
    start: int,
    mask: int,
    mask_explicit: bool,
    param: object,
    *,
    action79: bool | None = None,
) -> str | None:
    """Return an NML expression for global variables whose NML form is
    not a simple name, or None.

    ``0x01`` / ``0x81`` hold the current year counted from 1920, while
    NML's ``current_year`` is the calendar year, so the value is
    ``current_year - 1920`` (with the requested shift and mask applied).
    """
    if param is not None:
        return None
    if action79 is None:
        allowed = {0x01, 0x81}
    elif action79:
        allowed = {0x81}
    else:
        allowed = {0x01}
    if variable_id not in allowed:
        return None
    base = "(current_year - 1920)"
    if not mask_explicit:
        if start == 0:
            return base
        return f"({base} >> {start})"
    if mask == 0xFFFFFFFF:
        if start == 0:
            return base
        return f"({base} >> {start})"
    if start == 0:
        return f"({base} & 0x{mask:X})"
    return f"(({base} >> {start}) & 0x{mask:X})"

    if action79 is None:
        entries = _GLOBAL_VARIABLES
    elif action79:
        entries = _ACTION79_GLOBALS
    else:
        entries = _VA2_GLOBALS
    for entry in entries:
        if _matches(
            entry,
            variable_id,
            start,
            mask,
            mask_explicit,
            allow_logical_mask=allow_logical_mask,
        ):
            return entry.name
    return None
