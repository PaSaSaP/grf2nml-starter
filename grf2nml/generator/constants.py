"""Stałe mapowania i tablice danych używane przez generator NML.

Ten moduł zawiera wyłącznie dane — słowniki, krotki i zbiory — bez
logiki przetwarzania. Wszystkie funkcje ładujące dane z zewnętrznych
plików znajdują się w :mod:`grf2nml.generator.loader`.
"""

FEATURE_NAMES = {
    "TRAIN": "FEAT_TRAINS",
    "RV": "FEAT_ROADVEHS",
    "SHIP": "FEAT_SHIPS",
    "AIRCRAFT": "FEAT_AIRCRAFT",
    "STATION": "FEAT_STATIONS",
    "CANAL": "FEAT_CANALS",
    "HOUSE": "FEAT_HOUSES",
    "INDUSTRY": "FEAT_INDUSTRIES",
    "INDUSTRIES": "FEAT_INDUSTRIES",
    "INDUSTRY_TILE": "FEAT_INDUSTRYTILES",
    "CARGO": "FEAT_CARGOS",
    "AIRPORT": "FEAT_AIRPORTS",
    "OBJECT": "FEAT_OBJECTS",
    "RAILTYPE": "FEAT_RAILTYPES",
    "AIRPORT_TILE": "FEAT_AIRPORTTILES",
    "ROADTYPE": "FEAT_ROADTYPES",
    "TRAMTYPE": "FEAT_TRAMTYPES",
    "ROAD_STOP": "FEAT_ROADSTOPS",
    "BADGE": "FEAT_BADGES",
}

ACTION3_FEATURE_NAMES = {
    0x00: "FEAT_TRAINS",
    0x01: "FEAT_ROADVEHS",
    0x02: "FEAT_SHIPS",
    0x03: "FEAT_AIRCRAFT",
    0x04: "FEAT_STATIONS",
    0x05: "FEAT_CANALS",
    0x07: "FEAT_HOUSES",
    0x09: "FEAT_INDUSTRYTILES",
    0x0A: "FEAT_INDUSTRIES",
    0x0B: "FEAT_CARGOS",
    0x0D: "FEAT_AIRPORTS",
    0x0F: "FEAT_OBJECTS",
    0x10: "FEAT_RAILTYPES",
    0x11: "FEAT_AIRPORTTILES",
    0x12: "FEAT_ROADTYPES",
    0x13: "FEAT_TRAMTYPES",
    0x14: "FEAT_ROADSTOPS",
    0x15: "FEAT_BADGES",
}

ACTION2_FEATURE_PARENTS = {
    "FEAT_STATIONS": "FEAT_TOWNS",
    "FEAT_HOUSES": "FEAT_TOWNS",
    "FEAT_INDUSTRYTILES": "FEAT_INDUSTRIES",
    "FEAT_INDUSTRIES": "FEAT_TOWNS",
    "FEAT_AIRPORTS": "FEAT_TOWNS",
    "FEAT_OBJECTS": "FEAT_TOWNS",
    "FEAT_AIRPORTTILES": "FEAT_AIRPORTS",
    "FEAT_ROADSTOPS": "FEAT_TOWNS",
}

# Features whose callbacks use extra_callback_info as a cargo-ID field.
VEHICLE_FEATURE_NAMES = (
    "FEAT_TRAINS",
    "FEAT_ROADVEHS",
    "FEAT_SHIPS",
    "FEAT_AIRCRAFT",
)

# Deklaratywne mapowanie: nazwa callbacka -> (dopuszczalne feature, var, start, mask, nazwa zmiennej globalnej).
# Switch cuyo kod wycina dokładnie ten wycinek zmiennej, a zakresy są liczbowymi
# ID ładunków, jest zamieniany na etykiety cargotable gdy cargo_labels jest podane.
CARGO_ID_CALLBACK_EXTRACTIONS: dict[
    str, tuple[tuple[str, ...], int, int, int, str]
] = {
    "stop_accept_cargo": (("FEAT_INDUSTRIES",), 0x18, 0, 0xFF, "extra_callback_info2"),
    "refit": (VEHICLE_FEATURE_NAMES, 0x18, 0, 0xFF, "extra_callback_info2"),
    "refit_cost": (VEHICLE_FEATURE_NAMES, 0x10, 0, 0xFF, "extra_callback_info1"),
}

# Kompatybilność wsteczna: zbiór nazw callbacków z cargo ID extraction.
INDUSTRY_CARGO_ID_CALLBACK_NAMES = frozenset(
    CARGO_ID_CALLBACK_EXTRACTIONS.keys()
)

FEATURE_ABBREVIATIONS: dict[str, str] = {
    "FEAT_INDUSTRYTILES": "it",
    "FEAT_INDUSTRIES": "ind",
    "FEAT_TRAINS": "veh",
    "FEAT_ROADVEHS": "veh",
    "FEAT_SHIPS": "veh",
    "FEAT_AIRCRAFT": "veh",
    "FEAT_STATIONS": "sta",
    "FEAT_HOUSES": "obj",
    "FEAT_OBJECTS": "obj",
}

GLOBAL_SPRITE_NAMES = {
    1011: "GROUNDSPRITE_RAIL_Y",
    1012: "GROUNDSPRITE_RAIL_X",
    1332: "GROUNDSPRITE_ROAD_Y",
    1333: "GROUNDSPRITE_ROAD_X",
    1420: "GROUNDSPRITE_CONCRETE",
    3924: "GROUNDSPRITE_CLEARED",
    3943: "GROUNDSPRITE_GRASS_1_3",
    3962: "GROUNDSPRITE_GRASS_2_3",
    3981: "GROUNDSPRITE_NORMAL",
    4061: "GROUNDSPRITE_WATER",
    4493: "GROUNDSPRITE_SNOW_1_4",
    4512: "GROUNDSPRITE_SNOW_2_4",
    4531: "GROUNDSPRITE_SNOW_3_4",
    4550: "GROUNDSPRITE_SNOW_4_4",
}

SPRITE_PALETTE_NAMES = {
    0: "PALETTE_USE_DEFAULT",
    771: "PALETTE_TILE_RED_PULSATING",
    772: "PALETTE_SEL_TILE_RED",
    773: "PALETTE_SEL_TILE_BLUE",
    775: "PALETTE_CC_DARK_BLUE",
    776: "PALETTE_CC_PALE_GREEN",
    777: "PALETTE_CC_PINK",
    778: "PALETTE_CC_YELLOW",
    779: "PALETTE_CC_RED",
    780: "PALETTE_CC_LIGHT_BLUE",
    781: "PALETTE_CC_GREEN",
    782: "PALETTE_CC_DARK_GREEN",
    783: "PALETTE_CC_BLUE",
    784: "PALETTE_CC_CREAM",
    785: "PALETTE_CC_MAUVE",
    786: "PALETTE_CC_PURPLE",
    787: "PALETTE_CC_ORANGE",
    788: "PALETTE_CC_BROWN",
    789: "PALETTE_CC_GREY",
    790: "PALETTE_CC_WHITE",
    791: "PALETTE_BARE_LAND",
    795: "PALETTE_STRUCT_BLUE",
    796: "PALETTE_STRUCT_BROWN",
    797: "PALETTE_STRUCT_WHITE",
    798: "PALETTE_STRUCT_RED",
    799: "PALETTE_STRUCT_GREEN",
    800: "PALETTE_STRUCT_CONCRETE",
    801: "PALETTE_STRUCT_YELLOW",
    802: "PALETTE_TRANSPARENT",
    803: "PALETTE_STRUCT_GREY",
    804: "PALETTE_CRASH",
    1438: "PALETTE_CHURCH_RED",
    1439: "PALETTE_CHURCH_CREAM",
}

# Direct one-to-one mappings only. Anything ambiguous is deliberately TODO.
DEFINE_PROPERTY_MAP = {
    "substitute_type": "substitute",
    "land_shape_flags": "land_shape_flags",
    "anim_speed": "animation_speed",
    "cb25_triggers": "animation_triggers",
    "flags": "special_flags",
}

STUB_KINDS = {
    "Action1",
    "Action3",
    "Switch",
    "IndustryProductionCallback",
}

LAND_SHAPE_FLAGS = (
    (0x01, "LSF_CANNOT_LOWER_NW_EDGE"),
    (0x02, "LSF_CANNOT_LOWER_NE_EDGE"),
    (0x04, "LSF_CANNOT_LOWER_SW_EDGE"),
    (0x08, "LSF_CANNOT_LOWER_SE_EDGE"),
    (0x10, "LSF_ONLY_ON_FLAT_LAND"),
    (0x20, "LSF_ALLOW_ON_WATER"),
)

INDUSTRY_TILE_SPECIAL_FLAGS = (
    (0x01, "INDTILE_FLAG_RANDOM_ANIMATION"),
    (0x02, "INDTILE_FLAG_ACCEPT_ALL"),
)

INDUSTRY_PROPERTY_MAP = {
    "substitute_type": "substitute",
    "override_type": "override",
    "production_flags": "life_type",
    "fund_cost": "fund_cost_multiplier",
    "minimal_distributed": "min_cargo_distr",
    "mapgen_probability": "prob_map_gen",
    "ingame_probability": "prob_in_game",
    "map_colour": "map_colour",
}

INDUSTRY_TEXT_PROPERTIES = {
    "closure_message": "closure_msg",
    "production_increase_message": "prod_increase_msg",
    "production_decrease_message": "prod_decrease_msg",
    "text_id": "new_ind_msg",
    "name": "name",
    "station_text": "nearby_station_name",
}

INDUSTRY_CARGO_PROPERTIES = {
    "production_cargo": ("production_cargo", 2, 2),
    "acceptance_cargo": ("acceptance_cargo", 4, 3),
}

INDUSTRY_SPECIAL_FLAGS = (
    (0x00001, "IND_FLAG_PLANT_FIELDS_PERIODICALLY"),
    (0x00002, "IND_FLAG_CUT_TREES"),
    (0x00004, "IND_FLAG_BUILT_ON_WATER"),
    (0x00008, "IND_FLAG_ONLY_IN_LARGE_TOWNS"),
    (0x00010, "IND_FLAG_ONLY_IN_TOWNS"),
    (0x00020, "IND_FLAG_BUILT_NEAR_TOWN"),
    (0x00040, "IND_FLAG_PLANT_FIELDS_WHEN_BUILT"),
    (0x00080, "IND_FLAG_NO_PRODUCTION_INCREASE"),
    (0x00100, "IND_FLAG_BUILT_ONLY_BEFORE_1950"),
    (0x00200, "IND_FLAG_BUILT_ONLY_AFTER_1960"),
    (0x00400, "IND_FLAG_AI_CREATES_AIR_AND_SHIP_ROUTES"),
    (0x00800, "IND_FLAG_MILITARY_AIRPLANE_CAN_EXPLODE"),
    (0x01000, "IND_FLAG_MILITARY_HELICOPTER_CAN_EXPLODE"),
    (0x02000, "IND_FLAG_CAN_CAUSE_SUBSIDENCE"),
    (0x04000, "IND_FLAG_AUTOMATIC_PRODUCTION_MULTIPLIER"),
    (0x08000, "IND_FLAG_RANDOM_BITS_IN_PRODUCTION_CALLBACK"),
    (0x10000, "IND_FLAG_DO_NOT_FORCE_INSTANCE_AT_MAP_GENERATION"),
    (0x20000, "IND_FLAG_ALLOW_CLOSING_LAST_INSTANCE"),
    (0x40000, "IND_FLAG_LONG_CARGO_TYPE_LISTS"),
    (0x80000, "IND_FLAG_DO_NOT_CLAMP_PASSENGER_PRODUCTION"),
)

INDUSTRY_CALLBACK_FLAGS = (
    (0x01, "IND_CBF_AVAILABILITY"),
    (0x02, "IND_CBF_PROD_CB_CARGO_ARRIVE"),
    (0x04, "IND_CBF_PROD_CB_256_TICKS"),
    (0x08, "IND_CBF_LOCATION_CHECK"),
    (0x10, "IND_CBF_RANDOM_PROD_CHANGE"),
    (0x20, "IND_CBF_MONTHLY_PROD_CHANGE"),
    (0x40, "IND_CBF_CARGO_SUBTYPE_DISPLAY"),
    (0x80, "IND_CBF_EXTRA_TEXT_FUND"),
)

INDUSTRY_EXTRA_CALLBACK_FLAGS = (
    (0x01, "IND_CBF_EXTRA_TEXT_INDUSTRY"),
    (0x02, "IND_CBF_CONTROL_SPECIAL"),
    (0x04, "IND_CBF_STOP_ACCEPT_CARGO"),
    (0x08, "IND_CBF_COLOUR"),
    (0x10, "IND_CBF_CARGO_INPUT"),
    (0x20, "IND_CBF_CARGO_OUTPUT"),
    (0x40, "IND_CBF_INITIAL_PRODUCTION_LEVEL"),
)

INDUSTRY_TILE_CALLBACK_FLAGS = (
    (0x01, "INDTILE_CBF_ANIM_NEXT_FRAME"),
    (0x02, "INDTILE_CBF_ANIM_SPEED"),
    (0x04, "INDTILE_CBF_CARGO_AMOUNT_ACCEPT"),
    (0x08, "INDTILE_CBF_CARGO_TYPE_ACCEPT"),
    (0x10, "INDTILE_CBF_SLOPE_IS_SUITABLE"),
    (0x20, "INDTILE_CBF_FOUNDATIONS"),
    (0x40, "INDTILE_CBF_AUTOSLOPE"),
)

HOUSE_CALLBACK_FLAGS = (
    (0x01, "HOUSE_CBF_BUILD"),
    (0x02, "HOUSE_CBF_ANIM_NEXT_FRAME"),
    (0x04, "HOUSE_CBF_ANIM_STARTSTOP"),
    (0x08, "HOUSE_CBF_CONSTRUCTION_ANIM"),
    (0x10, "HOUSE_CBF_COLOUR"),
    (0x20, "HOUSE_CBF_CARGO_AMOUNT_ACCEPT"),
    (0x40, "HOUSE_CBF_ANIM_FRAME_LENGTH"),
    (0x80, "HOUSE_CBF_DESTRUCTION"),
    (0x100, "HOUSE_CBF_CARGO_TYPE_ACCEPT"),
    (0x200, "HOUSE_CBF_CARGO_PRODUCTION"),
    (0x400, "HOUSE_CBF_PROTECTION"),
    (0x800, "HOUSE_CBF_FOUNDATION"),
    (0x1000, "HOUSE_CBF_AUTOSLOPE"),
)

INDUSTRY_TILE_ANIMATION_TRIGGERS = (
    (0x01, "ANIM_TRIGGER_INDTILE_CONSTRUCTION_STATE"),
    (0x02, "ANIM_TRIGGER_INDTILE_TILE_LOOP"),
    (0x04, "ANIM_TRIGGER_INDTILE_INDUSTRY_LOOP"),
    (0x08, "ANIM_TRIGGER_INDTILE_RECEIVED_CARGO"),
    (0x10, "ANIM_TRIGGER_INDTILE_DISTRIBUTES_CARGO"),
)

CARGO_ACCEPTANCE_PROPERTIES = {
    "tile_acceptance_1",
    "tile_acceptance_2",
    "tile_acceptance_3",
}

BITMASK_PROPERTIES = {
    "land_shape_flags",
    "cb25_triggers",
    "flags",
    "cargo_classes",
}

INDUSTRY_VARIABLE_ALIASES = {
    "waiting_cargo_1": "incoming_cargo_waiting(CARGO_INPUT_1)",
    "waiting_cargo_2": "incoming_cargo_waiting(CARGO_INPUT_2)",
    "waiting_cargo_3": "incoming_cargo_waiting(CARGO_INPUT_3)",
    "produced_cargo_waiting_1": "produced_cargo_waiting(CARGO_OUTPUT_1)",
    "produced_cargo_waiting_2": "produced_cargo_waiting(CARGO_OUTPUT_2)",
    "produced_this_month_1": "this_month_production(CARGO_OUTPUT_1)",
    "produced_this_month_2": "this_month_production(CARGO_OUTPUT_2)",
    "produced_last_month_1": "last_month_production(CARGO_OUTPUT_1)",
    "produced_last_month_2": "last_month_production(CARGO_OUTPUT_2)",
    "transported_this_month_1": "this_month_transported(CARGO_OUTPUT_1)",
    "transported_this_month_2": "this_month_transported(CARGO_OUTPUT_2)",
    "transported_last_month_1": "last_month_transported(CARGO_OUTPUT_1)",
    "transported_last_month_2": "last_month_transported(CARGO_OUTPUT_2)",
    "transported_last_month_pct_1": "transported_last_month_pct(CARGO_OUTPUT_1)",
    "transported_last_month_pct_2": "transported_last_month_pct(CARGO_OUTPUT_2)",
    "production_rate_1": "production_rate(CARGO_OUTPUT_1)",
    "production_rate_2": "production_rate(CARGO_OUTPUT_2)",
}

CONSTANT_CONTEXT_PREFIXES = {
    "airport_type": ("AIRPORTTYPE_",),
    "build_type": ("BUILDTYPE_",),
    "climate": ("CLIMATE_",),
    "colour": ("COLOUR_",),
    "difficulty": ("DIFFICULTY_",),
    "direction": ("DIRECTION_",),
    "engine_type": ("ENGINE_CLASS_",),
    "founder": ("FOUNDER_",),
    "game_mode": ("GAMEMODE_",),
    "ground_sprite": ("GROUNDSPRITE_",),
    "ind_creation": ("IND_CREATION_",),
    "industry_type": ("INDUSTRYTYPE_",),
    "level_crossing_status": ("LEVEL_CROSSING_",),
    "map_type": ("MAP_TYPE_",),
    "palette": ("PALETTE_",),
    "player_type": ("PLAYERTYPE_",),
    "slope": ("SLOPE_",),
    "sound_effect": ("SOUND_",),
    "sound_event": ("SOUND_EVENT_",),
    "stop_type": ("RST_TYPE_",),
    "terrain_type": ("TILETYPE_",),
    "text_string": ("TTD_STR_",),
    "tile_class": ("TILE_CLASS_",),
    "tile_type": ("TILETYPE_",),
    "town_growth": ("TOWNGROWTH_",),
    "town_zone": ("TOWNZONE_",),
    "traffic_side": ("TRAFFIC_",),
    "water_class": ("WATER_CLASS_",),
}

# Canonical mapping of climate bit values (0-3) to NML constant names.
# Used by TRAIN climates_available and HOUSE availability_mask.
CLIMATE_VALUE_TO_NML: tuple[str, ...] = (
    "CLIMATE_TEMPERATE",
    "CLIMATE_ARCTIC",
    "CLIMATE_TROPIC",
    "CLIMATE_TOYLAND",
)
CONSTANT_CONTEXT_PREFERENCES = {
    ("climate", 2): "CLIMATE_TROPIC",
    ("ground_sprite", 3981): "GROUNDSPRITE_NORMAL",
    ("level_crossing_status", 0): "LEVEL_CROSSING_OPEN",
}

VARIABLE_CONSTANT_CONTEXTS = {
    "airport_type": "airport_type",
    "build_type": "build_type",
    "climate": "climate",
    "colour": "colour",
    "company_colour1": "colour",
    "company_colour2": "colour",
    "company_type": "player_type",
    "current_climate": "climate",
    "difficulty": "difficulty",
    "difficulty_level": "difficulty",
    "direction": "direction",
    "engine_type": "engine_type",
    "founder": "founder",
    "founder_colour1": "colour",
    "founder_colour2": "colour",
    "founder_type": "player_type",
    "game_mode": "game_mode",
    "ground_sprite": "ground_sprite",
    "industry_type": "industry_type",
    "level_crossing_status": "level_crossing_status",
    "map_type": "map_type",
    "nearby_tile_class": "tile_class",
    "nearby_tile_slope": "slope",
    "nearby_tile_stop_type": "stop_type",
    "nearby_tile_terrain_type": "terrain_type",
    "nearby_tile_water_class": "water_class",
    "player_type": "player_type",
    "sound_effect": "sound_effect",
    "stop_type": "stop_type",
    "terrain_type": "terrain_type",
    "tile_slope": "slope",
    "town_growth": "town_growth",
    "town_radius_group": "town_zone",
    "town_zone": "town_zone",
    "traffic_side": "traffic_side",
}

CALLBACK_VARIABLE_CONSTANT_CONTEXTS: dict[tuple[str, int], dict[str, str]] = {
    ("FEAT_INDUSTRIES", 0x22): {
        "extra_callback_info2": "ind_creation",
    },
    ("FEAT_INDUSTRIES", 0x28): {
        "extra_callback_info2": "ind_creation",
    },
    **{
        (vehicle_feature, 0x33): {
            "extra_callback_info1": "sound_event",
            "extra_callback_info1_byte": "sound_event",
        }
        for vehicle_feature in (
            "FEAT_TRAINS",
            "FEAT_ROADVEHS",
            "FEAT_SHIPS",
            "FEAT_AIRCRAFT",
        )
    },
}

SOURCE_ZOOM_LEVELS = {
    "ZOOM_NORMAL": None,
    "ZOOM_LEVEL_NORMAL": None,
    "ZOOM_OUT_8X": "ZOOM_LEVEL_OUT_8X",
    "ZOOM_LEVEL_OUT_8X": "ZOOM_LEVEL_OUT_8X",
    "ZOOM_OUT_4X": "ZOOM_LEVEL_OUT_4X",
    "ZOOM_LEVEL_OUT_4X": "ZOOM_LEVEL_OUT_4X",
    "ZOOM_OUT_2X": "ZOOM_LEVEL_OUT_2X",
    "ZOOM_LEVEL_OUT_2X": "ZOOM_LEVEL_OUT_2X",
    "ZOOM_IN_2X": "ZOOM_LEVEL_IN_2X",
    "ZOOM_LEVEL_IN_2X": "ZOOM_LEVEL_IN_2X",
    "ZOOM_IN_4X": "ZOOM_LEVEL_IN_4X",
    "ZOOM_LEVEL_IN_4X": "ZOOM_LEVEL_IN_4X",
}

CARGO_CLASS_FLAGS = (
    (0x0001, "CC_PASSENGERS"),
    (0x0002, "CC_MAIL"),
    (0x0004, "CC_EXPRESS"),
    (0x0008, "CC_ARMOURED"),
    (0x0010, "CC_BULK"),
    (0x0020, "CC_PIECE_GOODS"),
    (0x0040, "CC_LIQUID"),
    (0x0080, "CC_REFRIGERATED"),
    (0x0100, "CC_HAZARDOUS"),
    (0x0200, "CC_COVERED"),
    (0x0400, "CC_OVERSIZED"),
    (0x0800, "CC_POWDERIZED"),
    (0x1000, "CC_NON_POURABLE"),
    (0x2000, "CC_POTABLE"),
    (0x4000, "CC_NON_POTABLE"),
    (0x8000, "CC_SPECIAL"),
)

CARGO_TOWN_GROWTH_EFFECTS = {
    0x00: "TOWNGROWTH_PASSENGERS",
    0x02: "TOWNGROWTH_MAIL",
    0x05: "TOWNGROWTH_GOODS",
    0x09: "TOWNGROWTH_WATER",
    0x0B: "TOWNGROWTH_FOOD",
    0xFF: "TOWNGROWTH_NONE",
}

CARGO_TOWN_PRODUCTION_EFFECTS = {
    0x00: "TOWNPRODUCTION_PASSENGERS",
    0x02: "TOWNPRODUCTION_MAIL",
    0xFF: "TOWNPRODUCTION_NONE",
}

CARGO_PROPERTY_MAP = {
    "bit_number": "number",
    "label": "cargo_label",
    "number": "number",
    "one_text": "units_of_cargo",
    "many_text": "items_of_cargo",
    "type_name": "type_name",
    "unit_name": "unit_name",
    "units_of_cargo": "units_of_cargo",
    "items_of_cargo": "items_of_cargo",
    "type_abbreviation": "type_abbreviation",
    "sprite": "sprite",
    "icon_sprite": "sprite",
    "weight": "weight",
    "penalty_lowerbound": "penalty_lowerbound",
    "single_penalty_length": "single_penalty_length",
    "base_price": "price_factor",
    "station_list_colour": "station_list_colour",
    "cargo_payment_list_colour": "cargo_payment_list_colour",
    "is_freight": "is_freight",
    "cargo_classes": "cargo_classes",
    "cargo_label": "cargo_label",
    "town_growth_effect": "town_growth_effect",
    "town_growth_multiplier": "town_growth_multiplier",
    "callback_flags": "callback_flags",
    "capacity_multiplier": "capacity_multiplier",
    "town_production_effect": "town_production_effect",
    "town_production_multiplier": "town_production_multiplier",
}
