"""Static data and constants for HOUSE property definitions."""

old_houses: dict[int, set[int]] = {
    0: set(),  # 1x1 standalone houses
    2: {74, 76, 87},  # 2x1
    3: {7, 66, 68, 99},  # 1x2
    4: {20, 32, 40},  # 2x2
}

# Flat set of all additional-tile slave IDs (for quick membership test).
_OLD_HOUSE_ADDITIONAL_TILES: set[int] = {
    slave_id
    for master_ids in old_houses.values()
    for master_id in master_ids
    for slave_id in range(
        master_id + 1,
        master_id + (4 if old_houses[4] and master_id in old_houses[4] else 2),
    )
}

_DEFAULT_HOUSE_SIZE = "HOUSE_SIZE_1X1"

_HOUSE_SIZE_OVERRIDES: dict[str, str] = {
    "07": "HOUSE_SIZE_1X2",
    "20": "HOUSE_SIZE_2X2",
    "32": "HOUSE_SIZE_2X2",
    "40": "HOUSE_SIZE_2X2",
    "66": "HOUSE_SIZE_1X2",
    "68": "HOUSE_SIZE_1X2",
    "74": "HOUSE_SIZE_2X1",
    "76": "HOUSE_SIZE_2X1",
    "87": "HOUSE_SIZE_2X1",
    "99": "HOUSE_SIZE_1X2",
}

DEFAULT_HOUSE_SIZES: dict[str, str] = {
    f"{i:02}": _HOUSE_SIZE_OVERRIDES.get(f"{i:02}", _DEFAULT_HOUSE_SIZE)
    for i in range(100)
    if f"{i:02}" != "08"
    and f"{i:02}"
    not in {"21", "22", "23", "33", "34", "35", "41", "42", "43", "67", "69", "75", "77", "88"}
}

# Master substitute IDs for multi-tile houses, derived from old_houses.
_HOUSE_MASTER_SUBSTITUTES: set[int] = {
    master_id for master_ids in old_houses.values() for master_id in master_ids
}

_STANDARD_HOUSE_PROPERTIES: dict[str, str] = {
    "population": "population",
    "mail_mult": "mail_multiplier",
    "authority_impact": "local_authority_impact",
    "removal_cost_mult": "removal_cost_multiplier",
    "override": "override",
    "refresh_multiplier": "refresh_multiplier",
    "animation_speed": "animation_speed",
    "building_class": "building_class",
    "min_life": "minimum_lifetime",
}
