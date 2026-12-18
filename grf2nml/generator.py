import ast
import json
import re
from dataclasses import dataclass
from pathlib import Path

from .parser import Node, get_arguments, get_positional


FEATURE_NAMES = {
    "TRAIN": "FEAT_TRAINS",
    "RV": "FEAT_ROADVEHS",
    "SHIP": "FEAT_SHIPS",
    "AIRCRAFT": "FEAT_AIRCRAFT",
    "STATION": "FEAT_STATIONS",
    "CANAL": "FEAT_CANALS",
    "HOUSE": "FEAT_HOUSES",
    "INDUSTRY": "FEAT_INDUSTRIES",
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

GLOBAL_SPRITE_NAMES = {
    4061: "GROUNDSPRITE_WATER",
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

ACTION2_VARIABLE_TABLES: dict[str, dict[str, dict[str, object]]] = {}


def _ast_integer(value: ast.AST) -> int | None:
    if isinstance(value, ast.Constant) and isinstance(value.value, int):
        return value.value
    if isinstance(value, ast.UnaryOp) and isinstance(value.op, ast.USub):
        operand = _ast_integer(value.operand)
        return -operand if operand is not None else None
    if isinstance(value, ast.BinOp):
        left = _ast_integer(value.left)
        right = _ast_integer(value.right)
        if left is not None and right is not None:
            if isinstance(value.op, ast.BitOr):
                return left | right
            if isinstance(value.op, ast.BitAnd):
                return left & right
            if isinstance(value.op, ast.BitXor):
                return left ^ right
    return None


def _load_global_constants() -> tuple[dict[str, int], set[str]]:
    constants_file = Path(__file__).resolve().parent.parent / "external_doc" / "global_constants.py"
    if not constants_file.is_file():
        return {}, set()

    try:
        tree = ast.parse(
            constants_file.read_text(encoding="utf-8"),
            filename=str(constants_file),
        )
    except (OSError, SyntaxError):
        return {}, set()

    constants_node = next(
        (
            statement.value
            for statement in tree.body
            if isinstance(statement, ast.Assign)
            and any(
                isinstance(target, ast.Name)
                and target.id == "constant_numbers"
                for target in statement.targets
            )
            and isinstance(statement.value, ast.Dict)
        ),
        None,
    )
    if constants_node is None:
        return {}, set()

    raw_constants: dict[str, int | str] = {}
    numeric_names: set[str] = set()
    for key_node, value_node in zip(
        constants_node.keys, constants_node.values
    ):
        if not isinstance(key_node, ast.Constant) or not isinstance(
            key_node.value, str
        ):
            continue
        integer = _ast_integer(value_node)
        if integer is not None:
            raw_constants[key_node.value] = integer
            numeric_names.add(key_node.value)
        elif isinstance(value_node, ast.Constant) and isinstance(
            value_node.value, str
        ):
            raw_constants[key_node.value] = value_node.value

    resolved: dict[str, int] = {}

    def resolve(name: str, seen: set[str]) -> int | None:
        if name in seen:
            return None
        value = raw_constants.get(name)
        if isinstance(value, int):
            return value
        if isinstance(value, str):
            return resolve(value, seen | {name})
        return None

    for name in raw_constants:
        value = resolve(name, set())
        if value is not None:
            resolved[name] = value
    return resolved, numeric_names


GLOBAL_CONSTANT_NUMBERS, GLOBAL_CONSTANT_NUMERIC_NAMES = _load_global_constants()


CONSTANT_CONTEXT_PREFIXES = {
    "airport_type": ("AIRPORTTYPE_",),
    "build_type": ("BUILDTYPE_",),
    "climate": ("CLIMATE_",),
    "colour": ("COLOUR_",),
    "difficulty": ("DIFFICULTY_",),
    "direction": ("DIRECTION_",),
    "engine_type": ("ENGINE_CLASS_",),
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


def _variable_constant_context(
    name: str,
    callback_variable_contexts: dict[str, str] | None = None,
) -> str | None:
    if callback_variable_contexts and name in callback_variable_contexts:
        return callback_variable_contexts[name]
    return VARIABLE_CONSTANT_CONTEXTS.get(name)


def _global_constant_name(value: int, context: str | None) -> str | None:
    prefixes = CONSTANT_CONTEXT_PREFIXES.get(context or "")
    if not prefixes:
        return None

    candidates = [
        name
        for name in GLOBAL_CONSTANT_NUMERIC_NAMES
        if name.startswith(prefixes)
        and GLOBAL_CONSTANT_NUMBERS.get(name) == value
        and not (
            context == "sound_effect" and name.startswith("SOUND_EVENT_")
        )
    ]
    preferred = CONSTANT_CONTEXT_PREFERENCES.get((context, value))
    if preferred in candidates:
        return preferred
    if len(candidates) == 1:
        return candidates[0]
    return None


def _format_contextual_constant(
    value: int,
    context: str | None,
    fallback: str | None = None,
) -> str:
    name = _global_constant_name(value, context)
    if name is not None:
        return name
    return fallback if fallback is not None else str(value)


def _constant_context_for_expression(
    code: object,
    feature: str = "",
    value_ranges: list[tuple[int, int]] | None = None,
    callback_variable_contexts: dict[str, str] | None = None,
) -> str | None:
    if not isinstance(code, str):
        return None
    try:
        parseable_code = re.sub(r"\band(?=\s*=)", "msk", code.strip())
        expression = ast.parse(parseable_code, mode="eval").body
    except SyntaxError:
        return None

    def context_from_var_spec(
        variable_id: int,
        start: int,
        mask: int,
    ) -> str | None:
        if mask <= 0 or mask & (mask + 1):
            return None
        end = start + mask.bit_length() - 1
        for table in (
            VA2_VARIABLE_TABLES.get(feature, {}),
            ACTION2_VARIABLE_TABLES.get(feature, {}),
        ):
            for name, entry in table.items():
                if entry.get("var") != variable_id:
                    continue
                entry_start = entry.get("start", 0)
                entry_size = entry.get("size", 8)
                if (
                    isinstance(entry_start, int)
                    and isinstance(entry_size, int)
                    and entry_start == start
                    and entry_start + entry_size - 1 == end
                ):
                    return _variable_constant_context(
                        name, callback_variable_contexts
                    )

        if value_ranges:
            candidates = []
            for table in (
                VA2_VARIABLE_TABLES.get(feature, {}),
                ACTION2_VARIABLE_TABLES.get(feature, {}),
            ):
                for name, entry in table.items():
                    context = _variable_constant_context(
                        name, callback_variable_contexts
                    )
                    entry_start = entry.get("start", 0)
                    entry_size = entry.get("size", 8)
                    if (
                        context is None
                        or entry.get("var") != variable_id
                        or entry_start != start
                        or not isinstance(entry_size, int)
                        or any(
                            lower < 0 or upper >= 1 << entry_size
                            for lower, upper in value_ranges
                        )
                    ):
                        continue
                    candidates.append((entry_size, context))
            if candidates:
                narrowest_size = min(size for size, _ in candidates)
                contexts = {
                    context
                    for size, context in candidates
                    if size == narrowest_size
                }
                if len(contexts) == 1:
                    return next(iter(contexts))
        return None

    def context_from_target(target: ast.AST) -> str | None:
        if isinstance(target, ast.Name):
            return _variable_constant_context(
                target.id, callback_variable_contexts
            )
        if (
            isinstance(target, ast.Call)
            and isinstance(target.func, ast.Name)
            and target.func.id not in {"var", "getbits"}
        ):
            return _variable_constant_context(
                target.func.id, callback_variable_contexts
            )
        return None

    direct_context = context_from_target(expression)
    if direct_context is not None:
        return direct_context

    if (
        isinstance(expression, ast.Call)
        and isinstance(expression.func, ast.Name)
        and expression.func.id == "getbits"
        and len(expression.args) == 3
    ):
        start = _ast_integer(expression.args[1])
        size = _ast_integer(expression.args[2])
        if start != 0 or size is None or size <= 0:
            return None
        context = context_from_target(expression.args[0])
        prefixes = CONSTANT_CONTEXT_PREFIXES.get(context or "")
        values = [
            GLOBAL_CONSTANT_NUMBERS[name]
            for name in GLOBAL_CONSTANT_NUMERIC_NAMES
            if prefixes and name.startswith(prefixes)
        ]
        if values and max(values) < 1 << size:
            return context
        return None

    if (
        isinstance(expression, ast.Subscript)
        and isinstance(expression.value, ast.Name)
        and expression.value.id == "var"
    ):
        elts = (
            expression.slice.elts
            if isinstance(expression.slice, ast.Tuple)
            else [expression.slice]
        )
        if not elts:
            return None
        variable_id = _ast_integer(elts[0])
        if variable_id is None:
            return None
        start = _ast_integer(elts[1]) if len(elts) >= 2 else 0
        mask = _ast_integer(elts[2]) if len(elts) >= 3 else 0xFFFFFFFF
        if start is None or mask is None:
            return None
        return context_from_var_spec(variable_id, start, mask)

    if not (
        isinstance(expression, ast.Call)
        and isinstance(expression.func, ast.Name)
        and expression.func.id == "var"
        and expression.args
    ):
        return None

    variable_id = _ast_integer(expression.args[0])
    if variable_id is None:
        return None
    keywords = {
        keyword.arg: _ast_integer(keyword.value)
        for keyword in expression.keywords
        if keyword.arg in {"shift", "and", "msk"}
    }
    start = keywords.get("shift", 0)
    mask = keywords.get("and", keywords.get("msk", 0xFF))
    if start is None or mask is None:
        return None
    return context_from_var_spec(variable_id, start, mask)


def _format_expression_constants(
    code: str,
    feature: str,
    callback_variable_contexts: dict[str, str] | None = None,
) -> str:
    try:
        parseable_code = re.sub(r"\band(?=\s*=)", "msk", code)
        tree = ast.parse(parseable_code, mode="eval")
    except SyntaxError:
        return code

    replacements = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Compare) or len(node.ops) != 1:
            continue
        left, right = node.left, node.comparators[0]
        left_integer = _ast_integer(left)
        right_integer = _ast_integer(right)
        if right_integer is not None:
            context = _constant_context_for_expression(
                ast.unparse(left),
                feature,
                [(right_integer, right_integer)],
                callback_variable_contexts,
            )
            integer = right_integer
            candidate = right
        else:
            context = _constant_context_for_expression(
                ast.unparse(right),
                feature,
                [(left_integer, left_integer)]
                if left_integer is not None
                else None,
                callback_variable_contexts,
            )
            integer = left_integer
            candidate = left
        if context is None or integer is None:
            continue
        constant_name = _global_constant_name(integer, context)
        if constant_name is not None:
            replacements.append((candidate, constant_name))

    for node, replacement in sorted(
        replacements,
        key=lambda item: item[0].col_offset,
        reverse=True,
    ):
        start = node.col_offset
        end = node.end_col_offset
        code = code[:start] + replacement + code[end:]
    return code


def _load_action2_variable_tables() -> dict[str, dict[str, dict[str, object]]]:
    variable_file = Path(__file__).resolve().parent.parent / "external_doc" / "action2var_variables.py"
    if not variable_file.is_file():
        return {}

    try:
        tree = ast.parse(variable_file.read_text(encoding="utf-8"), filename=str(variable_file))
    except (OSError, SyntaxError):
        return {}

    assignments: dict[str, ast.Dict] = {}
    for statement in tree.body:
        if isinstance(statement, ast.Assign) and len(statement.targets) == 1:
            target = statement.targets[0]
            if isinstance(target, ast.Name) and isinstance(statement.value, ast.Dict):
                assignments[target.id] = statement.value

    def parse_table(table_name: str, seen: set[str] | None = None) -> dict[str, dict[str, object]]:
        if seen is None:
            seen = set()
        if table_name in seen:
            return {}
        seen = seen | {table_name}
        table_node = assignments.get(table_name)
        if table_node is None:
            return {}

        table: dict[str, dict[str, object]] = {}
        for key_node, value_node in zip(table_node.keys, table_node.values):
            if key_node is None and isinstance(value_node, ast.Name):
                table.update(parse_table(value_node.id, seen))
                continue
            if not isinstance(key_node, ast.Constant) or not isinstance(key_node.value, str):
                continue
            if not isinstance(value_node, ast.Dict):
                continue

            entry: dict[str, object] = {}
            for entry_key_node, entry_value_node in zip(
                value_node.keys, value_node.values
            ):
                if not isinstance(entry_key_node, ast.Constant):
                    continue
                entry_key = entry_key_node.value
                if not isinstance(entry_key, str):
                    continue
                if entry_key in {"var", "start", "size"}:
                    integer = _ast_integer(entry_value_node)
                    if integer is not None:
                        entry[entry_key] = integer
                elif entry_key == "replaced_by":
                    if isinstance(entry_value_node, ast.Constant):
                        entry[entry_key] = entry_value_node.value
                elif entry_key in {"param_function", "value_function"}:
                    if isinstance(entry_value_node, ast.Name):
                        entry[entry_key] = entry_value_node.id
                    elif isinstance(entry_value_node, ast.Call):
                        if isinstance(entry_value_node.func, ast.Name):
                            entry[entry_key] = entry_value_node.func.id
                            entry[f"{entry_key}_args"] = tuple(
                                ast.unparse(argument)
                                for argument in entry_value_node.args
                            )
                    elif isinstance(entry_value_node, ast.Lambda):
                        entry[entry_key] = "lambda"
                        entry[f"{entry_key}_args"] = (
                            ast.unparse(entry_value_node),
                        )

            if "var" in entry:
                table[key_node.value] = entry
        return table

    global_table = parse_table("varact2_globalvars")
    feature_tables: dict[str, dict[str, dict[str, object]]] = {
        "FEAT_GLOBALVARS": global_table,
    }

    table_by_feature = {
        "FEAT_TRAINS": "varact2vars_trains",
        "FEAT_ROADVEHS": "varact2vars_roadvehs",
        "FEAT_SHIPS": "varact2vars_ships",
        "FEAT_AIRCRAFT": "varact2vars_aircraft",
        "FEAT_STATIONS": "varact2vars_stations",
        "FEAT_CANALS": "varact2vars_canals",
        "FEAT_HOUSES": "varact2vars_houses",
        "FEAT_INDUSTRYTILES": "varact2vars_industrytiles",
        "FEAT_INDUSTRIES": "varact2vars_industries",
        "FEAT_AIRPORTS": "varact2vars_airports",
        "FEAT_OBJECTS": "varact2vars_objects",
        "FEAT_RAILTYPES": "varact2vars_railtype",
        "FEAT_AIRPORTTILES": "varact2vars_airporttiles",
        "FEAT_ROADTYPES": "varact2vars_roadtype",
        "FEAT_TRAMTYPES": "varact2vars_tramtype",
        "FEAT_ROADSTOPS": "varact2vars_roadstop",
        "FEAT_BADGES": "varact2vars_badges",
    }
    sixty_table_by_feature = {
        "FEAT_TRAINS": "varact2vars60x_trains",
        "FEAT_ROADVEHS": "varact2vars60x_roadvehs",
        "FEAT_SHIPS": "varact2vars60x_vehicles",
        "FEAT_AIRCRAFT": "varact2vars60x_vehicles",
        "FEAT_STATIONS": "varact2vars60x_stations",
        "FEAT_HOUSE": "varact2vars60x_houses",
        "FEAT_HOUSES": "varact2vars60x_houses",
        "FEAT_INDUSTRYTILES": "varact2vars60x_industrytiles",
        "FEAT_INDUSTRIES": "varact2vars60x_industries",
        "FEAT_AIRPORTS": "varact2vars60x_airports",
        "FEAT_OBJECTS": "varact2vars60x_objects",
        "FEAT_RAILTYPES": "varact2vars60x_railtype",
        "FEAT_AIRPORTTILES": "varact2vars60x_airporttiles",
        "FEAT_ROADSTOPS": "varact2vars60x_roadstop",
    }

    for feature, table_name in table_by_feature.items():
        feature_table = dict(global_table)
        feature_table.update(parse_table(table_name))
        sixty_table_name = sixty_table_by_feature.get(feature)
        if sixty_table_name:
            feature_table.update(parse_table(sixty_table_name))
        feature_tables[feature] = feature_table

    return feature_tables


ACTION2_VARIABLE_TABLES = _load_action2_variable_tables()


def _load_va2_variable_tables() -> dict[str, dict[str, dict[str, object]]]:
    variable_file = Path(__file__).resolve().parent.parent / "external_doc" / "va2vars.py"
    if not variable_file.is_file():
        return {}

    try:
        tree = ast.parse(
            variable_file.read_text(encoding="utf-8"),
            filename=str(variable_file),
        )
    except (OSError, SyntaxError):
        return {}

    assignments: dict[str, ast.Dict] = {}
    for statement in tree.body:
        if not isinstance(statement, ast.Assign) or not isinstance(
            statement.value, ast.Dict
        ):
            continue
        for target in statement.targets:
            if isinstance(target, ast.Name):
                assignments[target.id] = statement.value

    def parse_table(
        table_name: str, seen: set[str] | None = None
    ) -> dict[str, dict[str, object]]:
        if seen is None:
            seen = set()
        if table_name in seen:
            return {}
        table_node = assignments.get(table_name)
        if table_node is None:
            return {}

        seen = seen | {table_name}
        table: dict[str, dict[str, object]] = {}
        for key_node, value_node in zip(table_node.keys, table_node.values):
            if key_node is None and isinstance(value_node, ast.Name):
                table.update(parse_table(value_node.id, seen))
                continue
            if (
                not isinstance(key_node, ast.Constant)
                or not isinstance(key_node.value, str)
                or not isinstance(value_node, ast.Dict)
            ):
                continue

            entry: dict[str, object] = {}
            for entry_key_node, entry_value_node in zip(
                value_node.keys, value_node.values
            ):
                if not isinstance(entry_key_node, ast.Constant):
                    continue
                entry_key = entry_key_node.value
                if entry_key in {"var", "start", "size"}:
                    integer = _ast_integer(entry_value_node)
                    if integer is not None:
                        entry[entry_key] = integer
                elif entry_key == "replaced_by":
                    if isinstance(entry_value_node, ast.Constant):
                        entry[entry_key] = entry_value_node.value
                elif entry_key in {"param_function", "value_function"}:
                    if isinstance(entry_value_node, ast.Name):
                        entry[entry_key] = entry_value_node.id
                    elif isinstance(entry_value_node, ast.Call) and isinstance(
                        entry_value_node.func, ast.Name
                    ):
                        entry[entry_key] = entry_value_node.func.id
                        entry[f"{entry_key}_args"] = tuple(
                            ast.unparse(argument)
                            for argument in entry_value_node.args
                        )
                    elif isinstance(entry_value_node, ast.Lambda):
                        entry[entry_key] = "lambda"
                        entry[f"{entry_key}_args"] = (
                            ast.unparse(entry_value_node),
                        )
            if "var" in entry:
                table[key_node.value] = entry
        return table

    table_by_feature = {
        "FEAT_GLOBALVARS": None,
        "FEAT_TRAINS": "NML_VA2_TRAIN",
        "FEAT_ROADVEHS": "NML_VA2_RV",
        "FEAT_SHIPS": "NML_VA2_SHIP",
        "FEAT_AIRCRAFT": "NML_VA2_AIRCRAFT",
        "FEAT_STATIONS": "NML_VA2_STATIONS",
        "FEAT_HOUSES": "NML_VA2_HOUSES",
        "FEAT_INDUSTRYTILES": "NML_VA2_INDUSTRY_TILES",
        "FEAT_INDUSTRIES": "NML_VA2_INDUSTRIES",
        "FEAT_OBJECTS": "NML_VA2_OBJECTS",
        "FEAT_RAILTYPES": "NML_VA2_RAILTYPES",
        "FEAT_ROADSTOPS": "NML_VA2_ROAD_STOPS",
    }
    common_variables = parse_table("NML_VA2_GLOBALVARS")
    return {
        feature: {
            **common_variables,
            **(
                parse_table(table_name)
                if table_name is not None
                else {}
            ),
        }
        for feature, table_name in table_by_feature.items()
    }


VA2_VARIABLE_TABLES = _load_va2_variable_tables()


def _load_action3_callback_names() -> dict[str, dict[int, str | None]]:
    callback_file = Path(__file__).resolve().parent.parent / "external_doc" / "action3_callbacks.py"
    if not callback_file.is_file():
        return {}

    try:
        tree = ast.parse(
            callback_file.read_text(encoding="utf-8"),
            filename=str(callback_file),
        )
    except (OSError, SyntaxError):
        return {}

    named_tables: dict[str, ast.Dict] = {}
    callback_tables: dict[int, dict[str, ast.AST]] = {}

    def feature_id(node: ast.AST) -> int | None:
        if (
            isinstance(node, ast.Subscript)
            and isinstance(node.value, ast.Name)
            and node.value.id == "callbacks"
        ):
            return _ast_integer(node.slice)
        return None

    def add_table_entries(target: dict[str, ast.AST], table: ast.AST) -> None:
        if not isinstance(table, ast.Dict):
            return
        for key_node, value_node in zip(table.keys, table.values):
            if isinstance(key_node, ast.Constant) and isinstance(key_node.value, str):
                target[key_node.value] = value_node

    for statement in tree.body:
        if isinstance(statement, ast.Assign):
            for target_node in statement.targets:
                if isinstance(target_node, ast.Name) and isinstance(
                    statement.value, ast.Dict
                ):
                    named_tables[target_node.id] = statement.value
                current_feature_id = feature_id(target_node)
                if (
                    current_feature_id is not None
                    and isinstance(statement.value, ast.Dict)
                ):
                    callback_tables[current_feature_id] = {}
                    add_table_entries(
                        callback_tables[current_feature_id],
                        statement.value,
                    )
        elif isinstance(statement, ast.Expr) and isinstance(
            statement.value, ast.Call
        ):
            call = statement.value
            if (
                isinstance(call.func, ast.Attribute)
                and call.func.attr == "update"
                and call.args
            ):
                current_feature_id = feature_id(call.func.value)
                source_table = call.args[0]
                if (
                    current_feature_id is not None
                    and isinstance(source_table, ast.Name)
                    and source_table.id in named_tables
                ):
                    add_table_entries(
                        callback_tables.setdefault(current_feature_id, {}),
                        named_tables[source_table.id],
                    )

    callback_names_by_feature: dict[str, dict[int, str | None]] = {}
    for callback_feature_id, entries in callback_tables.items():
        feature_name = ACTION3_FEATURE_NAMES.get(callback_feature_id)
        if feature_name is None:
            continue

        callback_names: dict[int, str | None] = {}
        for callback_name, callback_value in entries.items():
            definitions = (
                callback_value.elts
                if isinstance(callback_value, ast.List)
                else [callback_value]
            )
            for definition in definitions:
                if not isinstance(definition, ast.Dict):
                    continue
                properties: dict[str, object] = {}
                for key_node, value_node in zip(
                    definition.keys,
                    definition.values,
                ):
                    if not isinstance(key_node, ast.Constant) or not isinstance(
                        key_node.value, str
                    ):
                        continue
                    if key_node.value == "type" and isinstance(
                        value_node, ast.Constant
                    ):
                        properties[key_node.value] = value_node.value
                    elif key_node.value == "num":
                        properties[key_node.value] = _ast_integer(value_node)

                callback_id = properties.get("num")
                if (
                    properties.get("type") != "cb"
                    or not isinstance(callback_id, int)
                    or callback_id == 0
                ):
                    continue
                if callback_id in callback_names:
                    callback_names[callback_id] = None
                else:
                    callback_names[callback_id] = callback_name
        callback_names_by_feature[feature_name] = callback_names

    return callback_names_by_feature


ACTION3_CALLBACK_NAMES = _load_action3_callback_names()
INDUSTRY_CALLBACK_NAMES = ACTION3_CALLBACK_NAMES.get("FEAT_INDUSTRIES", {})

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


@dataclass(frozen=True)
class FileSpriteInfo:
    zoom: str | None
    bit_depth: str
    filename: str
    coordinates: tuple[str, str, str, str]
    xofs: str
    yofs: str
    flags: str | None
    mask: str | None


def _comment_text(value) -> str:
    if isinstance(value, bytes):
        # GRF comments commonly contain a leading control byte before the text.
        text = value.decode("latin-1")
    else:
        text = str(value)

    # Keep readable text; remove control characters used as formatting markers.
    text = "".join(" " if ord(ch) < 32 else ch for ch in text)
    return " ".join(text.split()).strip()


def _mark_generator_comments(output: str) -> str:
    return re.sub(r"(?m)^([ \t]*)//(?!/)", r"\1///", output)


def _feature(value) -> str:
    if isinstance(value, str):
        return FEATURE_NAMES.get(value, value)
    return str(value)


def generate_comment(node: Node) -> str:
    args = get_positional(node)
    if not args:
        return "/// TODO: Comment has no text"
    return "// " + _comment_text(args[0])


def _define_properties(node: Node, fallback) -> list[tuple[str, object]] | None:
    props_node = next(
        (keyword.value for keyword in node.call.keywords if keyword.arg == "props"),
        None,
    )
    if isinstance(props_node, ast.Dict):
        properties = []
        for key_node, value_node in zip(props_node.keys, props_node.values):
            if key_node is None:
                properties.append(("**" + ast.unparse(value_node), None))
                continue
            try:
                key = ast.literal_eval(key_node)
            except (ValueError, TypeError):
                key = ast.unparse(key_node)
            try:
                value = ast.literal_eval(value_node)
            except (ValueError, TypeError):
                value = (
                    _integer_expression(value_node)
                    if key in BITMASK_PROPERTIES
                    else None
                )
                if value is None:
                    if key == "layouts":
                        layouts = _parse_layouts(value_node)
                        value = layouts if layouts is not None else ast.unparse(value_node)
                    elif key in CARGO_ACCEPTANCE_PROPERTIES and isinstance(
                        value_node, (ast.List, ast.Tuple)
                    ):
                        value = tuple(
                            _expression_value(element)
                            for element in value_node.elts
                        )
                    else:
                        value = ast.unparse(value_node)
            properties.append((str(key), value))
        return properties
    if isinstance(fallback, dict):
        return list(fallback.items())
    return None


def _expression_value(node: ast.AST) -> object:
    try:
        return ast.literal_eval(node)
    except (ValueError, TypeError):
        return ast.unparse(node)


def _integer_expression(node: ast.AST) -> int | None:
    if isinstance(node, ast.Constant) and type(node.value) is int:
        return node.value
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
        operand = _integer_expression(node.operand)
        if operand is not None:
            return operand if isinstance(node.op, ast.UAdd) else -operand
    if isinstance(node, ast.BinOp) and isinstance(
        node.op, (ast.BitOr, ast.BitAnd, ast.BitXor)
    ):
        left = _integer_expression(node.left)
        right = _integer_expression(node.right)
        if left is not None and right is not None:
            if isinstance(node.op, ast.BitOr):
                return left | right
            if isinstance(node.op, ast.BitAnd):
                return left & right
            return left ^ right
    return None


def _signed_byte(value: int) -> int:
    if 0x80 <= value <= 0xFF:
        return value - 0x100
    return value


def _format_bitmask(
    value: object,
    named_flags: tuple[tuple[int, str], ...] = (),
    field_name: str = "flags",
    nml_bitmask: bool = False,
) -> tuple[str, str | None]:
    if nml_bitmask and isinstance(value, str):
        try:
            expression = ast.parse(value, mode="eval").body
        except SyntaxError:
            return value, None

        known_names = {name for _, name in named_flags}
        named_parts = []
        other_parts = []

        def collect_parts(node: ast.AST) -> None:
            if isinstance(node, ast.BinOp) and isinstance(node.op, ast.BitOr):
                collect_parts(node.left)
                collect_parts(node.right)
            elif isinstance(node, ast.Name) and node.id in known_names:
                named_parts.append(node.id)
            else:
                other_parts.append(ast.unparse(node))

        collect_parts(expression)
        if not named_parts:
            return value, None

        formatted = f"bitmask({', '.join(named_parts)})"
        if other_parts:
            formatted += " | " + " | ".join(other_parts)
        return formatted, None

    if not isinstance(value, int) or isinstance(value, bool) or value < 0:
        return str(value), None

    parts = []
    remaining = value
    for mask, name in named_flags:
        if value & mask:
            parts.append(name)
            remaining &= ~mask
    if not parts and not remaining:
        return "0x0", None

    todo = (
        f"// TODO: Unmapped {field_name} bits: 0x{remaining:X}"
        if remaining
        else None
    )
    if nml_bitmask and parts:
        formatted = f"bitmask({', '.join(parts)})"
    else:
        formatted = " | ".join(parts)
    if remaining:
        remaining_value = f"0x{remaining:X}"
        formatted = (
            f"{formatted} | {remaining_value}"
            if formatted
            else remaining_value
        )
    return formatted, todo


def _decode_tile_acceptance(value: object) -> list[tuple[object, int]] | None:
    if isinstance(value, int) and not isinstance(value, bool):
        if not 0 <= value <= 0xFFFF:
            return None
        cargo_id = value & 0xFF
        amount = (value >> 8) & 0xFF
    elif isinstance(value, (tuple, list)) and len(value) == 2:
        cargo_id, amount = value
        if not isinstance(amount, int) or isinstance(amount, bool):
            return None
        if isinstance(cargo_id, bool) or not isinstance(cargo_id, (int, str)):
            return None
        if isinstance(cargo_id, int) and not 0 <= cargo_id <= 0xFF:
            return None
        if isinstance(cargo_id, str) and not cargo_id.strip():
            return None
    else:
        return None

    if amount == 0:
        return []
    if not 0 < amount <= 0xFF:
        return None
    return [(cargo_id, amount)]


def _format_animation_info(value: object) -> tuple[str | None, str | None]:
    if not isinstance(value, int) or isinstance(value, bool):
        return None, "// TODO: Cannot decode anim_info into animation_info"
    if value == 0xFFFF:
        return None, None
    if not 0 <= value <= 0xFFFF:
        return None, "// TODO: anim_info must be a 16-bit value"

    mode, frames_minus_one = value >> 8, value & 0xFF
    if mode not in (0, 1):
        return None, f"// TODO: Reserved anim_info mode 0x{mode:02X}"
    source_frames = frames_minus_one + 1
    frames = min(source_frames, 253)

    animation_mode = (
        "ANIMATION_LOOPING" if mode == 1 else "ANIMATION_NON_LOOPING"
    )
    warning = (
        f"// WARNING: animation_info frame count clamped from "
        f"{source_frames} to 253; counts above 253 may cause problems"
        if source_frames > 253
        else None
    )
    return f"[{animation_mode}, {frames}]", warning


def _decode_industry_cargos(
    value: object, byte_count: int, cargo_count: int
) -> list[int] | None:
    if isinstance(value, int) and not isinstance(value, bool):
        if not 0 <= value < 1 << (byte_count * 8):
            return None
        cargos = [
            (value >> (8 * byte_index)) & 0xFF
            for byte_index in range(byte_count)
        ]
    elif isinstance(value, (tuple, list)):
        cargos = list(value)
        if len(cargos) != byte_count or any(
            not isinstance(cargo, int)
            or isinstance(cargo, bool)
            or not 0 <= cargo <= 0xFF
            for cargo in cargos
        ):
            return None
    else:
        return None

    return [cargo for cargo in cargos[:cargo_count] if cargo != 0xFF]


def _format_industry_text_id(value: object, industry_id: object) -> str | None:
    if not isinstance(value, int) or isinstance(value, bool):
        return None
    if not 0 <= value <= 0xFFFF or value == 0xFFFF:
        return None
    text_constant = _global_constant_name(value, "text_string")
    if text_constant is not None:
        return text_constant
    return f"string(STR_INDUSTRY_{industry_id}_0x{value:04X})"


def _decode_random_sounds(value: object) -> list[int] | None:
    if isinstance(value, bytes):
        return list(value)
    if isinstance(value, (tuple, list)):
        if not value:
            return []
        if not all(
            isinstance(sound, int)
            and not isinstance(sound, bool)
            and 0 <= sound <= 0xFF
            for sound in value
        ):
            return None
        return list(value)
    if isinstance(value, (tuple, list)) and all(
        isinstance(sound, int)
        and not isinstance(sound, bool)
        and 0 <= sound <= 0xFF
        for sound in value
    ):
        return list(value)
    return None


def _parse_layout_tile(value_node: ast.AST) -> tuple[str, int, int, object] | None:
    if not isinstance(value_node, ast.Call):
        return None
    if not isinstance(value_node.func, ast.Attribute):
        return None
    kind = value_node.func.attr
    keyword_values = {
        keyword.arg: _expression_value(keyword.value)
        for keyword in value_node.keywords
        if keyword.arg is not None
    }
    xofs = keyword_values.get("xofs")
    yofs = keyword_values.get("yofs")
    if not isinstance(xofs, int) or not isinstance(yofs, int):
        return None
    xofs = _signed_byte(xofs)
    yofs = _signed_byte(yofs)
    if kind == "OldTile":
        tile_id = keyword_values.get("id")
        if not isinstance(tile_id, int):
            return None
        return ("old", xofs, yofs, tile_id)
    if kind == "NewTile":
        tile_id = keyword_values.get("id")
        if not isinstance(tile_id, int):
            return None
        return ("new", xofs, yofs, tile_id)
    if kind == "Clear":
        return ("clear", xofs, yofs, None)
    return None


def _parse_layouts(value: ast.AST) -> list[list[tuple[str, int, int, object]]] | None:
    if not isinstance(value, ast.List):
        return None
    layouts = []
    for layout_node in value.elts:
        if not isinstance(layout_node, ast.List):
            return None
        layout = []
        for tile_node in layout_node.elts:
            parsed = _parse_layout_tile(tile_node)
            if parsed is None:
                return None
            layout.append(parsed)
        layouts.append(layout)
    return layouts


def _format_industry_layouts(
    industry_id: object,
    layouts: object,
) -> tuple[str | None, str | None]:
    if not isinstance(layouts, list):
        return None, "// TODO: Cannot decode industry layouts"

    blocks = []
    layout_names = []
    for layout_index, layout in enumerate(layouts):
        layout_name = f"industry_layout_{industry_id}_{layout_index}"
        layout_names.append(layout_name)
        block = [f"tilelayout {layout_name} {{"]
        for tile_kind, xofs, yofs, tile_id in layout:
            if tile_kind == "old":
                tile = str(tile_id)
            elif tile_kind == "new":
                tile = f"industry_tile_{tile_id}"
            else:
                tile = "clear"
            block.append(f"    {xofs}, {yofs}: {tile};")
        block.append("}")
        blocks.append("\n".join(block))

    layouts_property = f"layouts: [{', '.join(layout_names)}];"
    return layouts_property, "\n".join(blocks)


def _cargo_nml_label(cargo_id: int) -> str:
    return f"CARGO_0x{cargo_id:02X}"


def _format_factor_256(value: int) -> str:
    if value % 256 == 0:
        return str(value // 256)
    return f"{value / 256:.4f}".rstrip("0").rstrip(".")


def _industry_cargo_types(
    produced_cargos: list[int],
    accepted_cargos: list[int],
    production_multipliers: object,
    input_multipliers: object,
) -> tuple[list[str], str | None]:
    entries: list[str] = []
    for cargo_id in produced_cargos:
        rate = 0
        if isinstance(production_multipliers, (tuple, list)):
            index = produced_cargos.index(cargo_id)
            if index < len(production_multipliers):
                candidate = production_multipliers[index]
                if isinstance(candidate, int) and not isinstance(candidate, bool):
                    rate = candidate & 0xFF
        elif isinstance(production_multipliers, int) and not isinstance(
            production_multipliers, bool
        ):
            index = produced_cargos.index(cargo_id)
            rate = (production_multipliers >> (8 * index)) & 0xFF
        entries.append(
            f"produce_cargo({_cargo_nml_label(cargo_id)}, {rate})"
        )

    for input_index, cargo_id in enumerate(accepted_cargos[:3]):
        matrix_entry = None
        if isinstance(input_multipliers, (tuple, list)):
            if input_index < len(input_multipliers):
                matrix_entry = input_multipliers[input_index]
        elif isinstance(input_multipliers, dict):
            matrix_entry = input_multipliers.get(f"input_mult{input_index + 1}")

        if isinstance(matrix_entry, int) and not isinstance(matrix_entry, bool):
            low = matrix_entry & 0xFFFF
            high = (matrix_entry >> 16) & 0xFFFF
            outputs = []
            for output_index, output_cargo_id in enumerate(produced_cargos[:2]):
                factor = low if output_index == 0 else high
                if factor:
                    outputs.append(
                        f"produce_cargo({_cargo_nml_label(output_cargo_id)}, "
                        f"{_format_factor_256(factor)})"
                    )
            if outputs:
                entries.append(
                    f"accept_cargo({_cargo_nml_label(cargo_id)}, "
                    f"{', '.join(outputs)})"
                )
            else:
                entries.append(
                    f"accept_cargo({_cargo_nml_label(cargo_id)})"
                )
        else:
            entries.append(
                f"accept_cargo({_cargo_nml_label(cargo_id)})"
            )

    warning = (
        "// TODO: Cargo labels CARGO_0xXX are placeholders; replace them "
        "with cargo labels from the cargo translation table."
        if produced_cargos or accepted_cargos
        else None
    )
    return entries, warning


def _format_item_header(
    feature: str,
    item_name: str,
    item_id: object,
    declared_items: set[tuple[str, str]] | None = None,
) -> str:
    item_key = (feature, str(item_id))
    if declared_items is not None:
        if item_key in declared_items:
            return f"item({feature}, {item_name}) {{"
        declared_items.add(item_key)
    return f"item({feature}, {item_name}, {item_id}) {{"


def _prior_declared_items(
    node: Node,
    all_nodes: list[Node],
) -> set[tuple[str, str]]:
    declared: set[tuple[str, str]] = set()
    for candidate in all_nodes:
        if candidate is node:
            break
        if candidate.kind == "Define":
            args = get_arguments(candidate)
            feature = _feature(args.get("feature", "UNKNOWN"))
            item_id = args.get("id")
            if item_id is not None:
                declared.add((feature, str(item_id)))
        elif candidate.kind == "Action3":
            args = get_arguments(candidate)
            feature = _feature(args.get("feature", "UNKNOWN"))
            ids = args.get("ids", [])
            if isinstance(ids, (list, tuple)):
                for item_id in ids:
                    if isinstance(item_id, int) and not isinstance(item_id, bool):
                        declared.add((feature, str(item_id)))
    return declared


def _generate_industry_define(
    industry_id: object,
    props: list[tuple[str, object]],
    declared_items: set[tuple[str, str]] | None = None,
) -> str:
    props = sorted(props, key=lambda prop: prop[0] != "substitute_type")
    prop_values = dict(props)

    prefix = ""
    layouts_property = None
    if "layouts" in prop_values:
        layouts_property, layout_blocks = _format_industry_layouts(
            industry_id, prop_values["layouts"]
        )
        if layout_blocks:
            prefix = layout_blocks + "\n\n"

    lines = [
        _format_item_header(
            "FEAT_INDUSTRIES",
            f"industry_{industry_id}",
            industry_id,
            declared_items,
        ),
        "    property {",
    ]

    production_value = prop_values.get("production_cargo")
    acceptance_value = prop_values.get("acceptance_cargo")
    produced_cargos = (
        _decode_industry_cargos(production_value, 2, 2)
        if production_value is not None
        else []
    ) or []
    accepted_cargos = (
        _decode_industry_cargos(acceptance_value, 4, 3)
        if acceptance_value is not None
        else []
    ) or []
    production_multipliers = prop_values.get("production_multipliers")
    if production_multipliers is None:
        production_multipliers = prop_values.get("produciton_multipliers")
    input_multipliers = {
        source_name: prop_values[source_name]
        for source_name in ("input_mult1", "input_mult2", "input_mult3")
        if source_name in prop_values
    }
    cargo_types, cargo_warning = _industry_cargo_types(
        produced_cargos,
        accepted_cargos,
        production_multipliers,
        input_multipliers,
    )
    cargo_types_emitted = not cargo_types

    for source_name, value in props:
        if source_name == "layouts":
            if layouts_property is not None:
                lines.append(f"        {layouts_property}")
            else:
                lines.append(
                    f"        // TODO: Cannot decode industry layouts: {value!r}"
                )
            continue

        if source_name in {
            "production_cargo",
            "acceptance_cargo",
            "production_multipliers",
            "produciton_multipliers",
            "acceptance_multipliers",
            "input_mult1",
            "input_mult2",
            "input_mult3",
        }:
            if not cargo_types_emitted:
                if cargo_warning:
                    lines.append(f"        {cargo_warning}")
                lines.append("        cargo_types: [")
                for entry in cargo_types:
                    lines.append(f"            {entry},")
                lines.append("        ];")
                cargo_types_emitted = True
            continue

        cargo_property = INDUSTRY_CARGO_PROPERTIES.get(source_name)
        if cargo_property is not None:
            target_name, byte_count, cargo_count = cargo_property
            cargos = _decode_industry_cargos(value, byte_count, cargo_count)
            if cargos is None:
                lines.append(
                    f"        // TODO: Cannot decode {source_name} cargo list: "
                    f"{value!r}"
                )
            else:
                if cargos:
                    lines.append(
                        "        // TODO: Verify numeric cargo IDs against the "
                        "GRF version and cargo translation table."
                    )
                lines.append(
                    f"        {target_name}: "
                    f"[{', '.join(str(cargo) for cargo in cargos)}];"
                )
            continue

        target_name = INDUSTRY_TEXT_PROPERTIES.get(source_name)
        if target_name is not None:
            string_value = _format_industry_text_id(value, industry_id)
            if string_value is None:
                lines.append(
                    f"        // TODO: Cannot create string stub for "
                    f"{source_name}: {value!r}"
                )
            else:
                lines.append(f"        {target_name}: {string_value};")
            continue

        if source_name == "special_flags":
            formatted_value, todo = _format_bitmask(
                value,
                INDUSTRY_SPECIAL_FLAGS,
                source_name,
                nml_bitmask=True,
            )
            if todo is not None:
                lines.append(f"        {todo}")
            lines.append(f"        spec_flags: {formatted_value};")
            continue

        if source_name == "random_sound":
            sounds = _decode_random_sounds(value)
            if sounds is None:
                lines.append(
                    f"        // TODO: Cannot decode random_sound: {value!r}"
                )
            else:
                formatted_sounds = ", ".join(
                    _format_contextual_constant(
                        sound, "sound_effect", f"0x{sound:02X}"
                    )
                    for sound in sounds
                )
                lines.append(f"        random_sound_effects: [{formatted_sounds}];")
            continue

        if source_name == "conflicting_indtypes":
            if isinstance(value, (tuple, list)) and all(
                isinstance(industry, int)
                and not isinstance(industry, bool)
                and 0 <= industry <= 0xFF
                for industry in value
            ):
                conflicts = [industry for industry in value if industry != 0xFF]
                formatted_conflicts = ", ".join(
                    _format_contextual_constant(
                        industry, "industry_type", f"0x{industry:02X}"
                    )
                    for industry in conflicts
                )
                lines.append(
                    f"        conflicting_ind_types: [{formatted_conflicts}];"
                )
            else:
                lines.append(
                    f"        // TODO: Cannot decode conflicting_indtypes: "
                    f"{value!r}"
                )
            continue

        if source_name == "prospecting_chance":
            if (
                isinstance(value, int)
                and not isinstance(value, bool)
                and 0 <= value <= 0xFFFFFFFF
            ):
                percentage = (value * 100 + 0x7FFFFFFF) // 0xFFFFFFFF
                lines.append(
                    f"        // Converted from 32-bit NFO chance "
                    f"0x{value:08X} to {percentage}%"
                )
                lines.append(f"        prospect_chance: {percentage / 100};")
            else:
                lines.append(
                    f"        // TODO: Cannot decode prospecting_chance: "
                    f"{value!r}"
                )
            continue

        if source_name == "cb_flags":
            formatted_value, todo = _format_bitmask(
                value, INDUSTRY_CALLBACK_FLAGS, source_name
            )
            if todo is not None:
                lines.append(f"        {todo}")
            lines.append(
                f"        // Legacy callback flags: {formatted_value}"
            )
            if isinstance(value, int) and value & 0x06:
                lines.append(
                    "        // Cargo arrival/256-tick callbacks require "
                    "produce blocks in graphics {}."
                )
            continue

        if source_name == "extra_cb_flags":
            formatted_value, todo = _format_bitmask(
                value, INDUSTRY_EXTRA_CALLBACK_FLAGS, source_name
            )
            if todo is not None:
                lines.append(f"        {todo}")
            lines.append(
                f"        // Legacy extra callback flags: {formatted_value}"
            )
            continue

        if source_name in {
            "production_multipliers",
            "produciton_multipliers",
        }:
            if value == 0:
                lines.append(
                    "        // Legacy production multipliers are zero; "
                    "there is no periodic cargo production."
                )
            else:
                lines.append(
                    f"        // TODO: Convert legacy production_multipliers="
                    f"{value!r} to cargo_types produce_cargo(..., rate)"
                )
            continue

        if source_name == "acceptance_multipliers":
            lines.append(
                f"        // This is not an NFO industry property: "
                f"acceptance_multipliers={value!r}"
            )
            continue

        if source_name in {"input_mult1", "input_mult2", "input_mult3"}:
            input_index = int(source_name[-1])
            low = (
                value & 0xFFFF
                if isinstance(value, int) and not isinstance(value, bool)
                else None
            )
            high = (
                (value >> 16) & 0xFFFF
                if isinstance(value, int) and not isinstance(value, bool)
                else None
            )
            if low == 0 and high == 0:
                lines.append(
                    f"        // input_mult{input_index} is zero; "
                    "the input produces no cargo."
                )
            elif low is not None and high is not None:
                low_factor = low / 256
                high_factor = high / 256
                lines.append(
                    f"        // TODO: Convert input_mult{input_index} "
                    f"0x{value:08X} to accept_cargo input-to-output "
                    f"factors {low_factor:g}/256 and {high_factor:g}/256"
                )
            else:
                lines.append(
                    f"        // TODO: Convert legacy input_mult{input_index}: "
                    f"{value!r}"
                )
            continue

        target_name = INDUSTRY_PROPERTY_MAP.get(source_name)
        if target_name is None:
            lines.append(
                f"        // TODO: Unsupported industry property "
                f"{source_name!r}: {value!r}"
            )
            continue

        if source_name == "production_flags":
            if value not in (0, 1, 2, 4):
                lines.append(
                    f"        // TODO: Reserved production_flags value: {value!r}"
                )
                continue
            life_types = {
                0: "IND_LIFE_TYPE_BLACK_HOLE",
                1: "IND_LIFE_TYPE_EXTRACTIVE",
                2: "IND_LIFE_TYPE_ORGANIC",
                4: "IND_LIFE_TYPE_PROCESSING",
            }
            lines.append(f"        life_type: {life_types[value]};")
            continue
        if source_name == "fund_cost" and (
            not isinstance(value, int)
            or isinstance(value, bool)
            or not 0 <= value <= 0xFF
        ):
            lines.append(f"        // TODO: Invalid fund_cost multiplier: {value!r}")
            continue

        lines.append(f"        {target_name}: {value};")

    lines.extend(["    }", "}"])
    item = "\n".join(lines)
    return prefix + item if prefix else item


def generate_define(
    node: Node,
    declared_items: set[tuple[str, str]] | None = None,
) -> str:
    args = get_arguments(node)
    feature = _feature(args.get("feature", "UNKNOWN"))
    item_id = args.get("id", "UNKNOWN")
    props = _define_properties(node, args.get("props", {}))

    if props is None:
        return _mark_generator_comments(
            f"// TODO: Cannot parse Define properties (line {node.line})\n"
            f"// {node.source.replace(chr(10), chr(10) + '// ')}"
        )

    if feature == "FEAT_INDUSTRIES":
        return _mark_generator_comments(
            _generate_industry_define(item_id, props, declared_items)
        )

    # The source name is not an NML identifier. Generate a predictable one.
    if feature == "FEAT_INDUSTRYTILES":
        item_name = f"industry_tile_{item_id}"
    else:
        item_name = f"item_{str(item_id).replace('-', '_')}"

    lines = [
        _format_item_header(feature, item_name, item_id, declared_items),
        "    property {",
    ]

    if feature == "FEAT_INDUSTRYTILES":
        props = sorted(props, key=lambda prop: prop[0] != "substitute_type")

    cargo_acceptance: list[tuple[object, int]] = []
    cargo_errors: dict[int, str] = {}
    cargo_property_indices = [
        index
        for index, (source_name, _) in enumerate(props)
        if source_name in CARGO_ACCEPTANCE_PROPERTIES
    ]
    for index in cargo_property_indices:
        source_name, value = props[index]
        decoded = _decode_tile_acceptance(value)
        if decoded is None:
            cargo_errors[index] = (
                f"// TODO: Cannot decode {source_name} as cargo acceptance"
            )
        else:
            cargo_acceptance.extend(decoded)

    first_cargo_property = (
        cargo_property_indices[0] if cargo_property_indices else None
    )

    for index, (source_name, value) in enumerate(props):
        if feature == "FEAT_INDUSTRYTILES":
            if source_name == "override_type":
                lines.append(f"        override: {value};")
                continue
            if source_name in {
                "tile_acceptance_list",
                "accepted_cargos",
            }:
                entries = []
                if isinstance(value, (tuple, list)):
                    if source_name == "tile_acceptance_list":
                        for pair_index in range(0, len(value) - 1, 2):
                            cargo_id = value[pair_index]
                            amount = value[pair_index + 1]
                            if (
                                isinstance(cargo_id, int)
                                and not isinstance(cargo_id, bool)
                                and isinstance(amount, int)
                                and not isinstance(amount, bool)
                            ):
                                entries.append(
                                    f"[CARGO_0x{cargo_id:02X}, {amount}]"
                                )
                    else:
                        for pair in value:
                            if isinstance(pair, (tuple, list)) and len(pair) == 2:
                                cargo_id, amount = pair
                                if isinstance(cargo_id, (int, str)) and isinstance(
                                    amount, int
                                ):
                                    cargo_label = (
                                        f"CARGO_0x{cargo_id:02X}"
                                        if isinstance(cargo_id, int)
                                        else cargo_id
                                    )
                                    entries.append(f"[{cargo_label}, {amount}]")
                if entries:
                    lines.append(
                        "        // TODO: Replace CARGO_0xXX placeholders "
                        "with cargo labels from the cargo translation table."
                    )
                    lines.append(
                        f"        accepted_cargos: [{', '.join(entries)}];"
                    )
                else:
                    lines.append(
                        f"        // TODO: Cannot decode {source_name}: {value!r}"
                    )
                continue
            if source_name == "badges":
                if isinstance(value, (tuple, list)):
                    formatted_badges = ", ".join(
                        repr(badge) if isinstance(badge, str) else str(badge)
                        for badge in value
                    )
                    lines.append(
                            f"        badges: [{formatted_badges}];"
                    )
                else:
                    lines.append(f"        // TODO: Cannot decode badges: {value!r}")
                continue
            if source_name in CARGO_ACCEPTANCE_PROPERTIES:
                if index in cargo_errors:
                    lines.append(f"        {cargo_errors[index]}")
                if index == first_cargo_property and cargo_acceptance:
                    cargo_pairs = ", ".join(
                        f"[{cargo_id}, {amount}]"
                        for cargo_id, amount in cargo_acceptance
                    )
                    lines.append(f"        accepted_cargos: [{cargo_pairs}];")
                continue
            if source_name == "cb_flags":
                formatted_value, todo = _format_bitmask(
                    value,
                    INDUSTRY_TILE_CALLBACK_FLAGS,
                    source_name,
                )
                if todo is not None:
                    lines.append(f"        {todo}")
                lines.append(
                    "        // Legacy callback flags are handled through "
                    "the modern callbacks block: "
                    f"{formatted_value}"
                )
                continue
            if source_name == "anim_info":
                animation_info, todo = _format_animation_info(value)
                if todo is not None:
                    lines.append(f"        {todo}")
                if animation_info is not None:
                    lines.append(f"        animation_info: {animation_info};")
                continue

        target_name = DEFINE_PROPERTY_MAP.get(source_name)
        if target_name is None:
            lines.append(
                f"        // TODO: Unsupported property {source_name!r}: {value!r}"
            )
            continue
        if feature == "FEAT_INDUSTRYTILES" and source_name in BITMASK_PROPERTIES:
            named_flags = ()
            if source_name == "land_shape_flags":
                named_flags = LAND_SHAPE_FLAGS
            elif source_name == "flags":
                named_flags = INDUSTRY_TILE_SPECIAL_FLAGS
            elif source_name == "cb25_triggers":
                named_flags = INDUSTRY_TILE_ANIMATION_TRIGGERS
            formatted_value, todo = _format_bitmask(
                value,
                named_flags,
                source_name,
                nml_bitmask=True,
            )
            if todo is not None:
                lines.append(f"        {todo}")
            value = formatted_value
        lines.append(f"        {target_name}: {value};")

    lines.extend(["    }", "}"])

    return _mark_generator_comments("\n".join(lines))


def _format_register_address(address: str) -> str:
    address = address.strip()
    if address.lower().startswith("0x"):
        number = int(address, 16)
        return f"0x{number:02X}" if number < 0x10 else f"0x{number:X}"
    elif address.isdigit():
        number = int(address, 10)
        return f"0x{number:X}"
    return address


def _parse_integer_literal(value: str) -> int | None:
    value = value.strip()
    sign = 1
    if value.startswith(("-", "+")):
        if value[0] == "-":
            sign = -1
        value = value[1:].strip()
    try:
        return sign * int(value, 16 if value.lower().startswith("0x") else 10)
    except ValueError:
        return None


def _parse_packed_tile_offset(
    value: int, signed: bool = True
) -> tuple[int, int]:
    x = value & 0xF
    y = (value >> 4) & 0xF
    if signed:
        x = x - 16 if x >= 8 else x
        y = y - 16 if y >= 8 else y
    return x, y


def _decode_action2_parameter(
    param_function: str, value: int
) -> list[str] | None:
    if param_function in {"signed_tile_offset", "unsigned_tile_offset"}:
        signed = param_function == "signed_tile_offset"
        x, y = _parse_packed_tile_offset(value & 0xFF, signed)
        return [str(x), str(y)]
    if param_function == "signed_byte_parameter":
        value &= 0xFF
        return [str(value - 0x100 if value >= 0x80 else value)]
    if param_function in {"industry_cargotype", "cargo_accepted_nearby"}:
        return [f"CARGO_0x{value & 0xFF:02X}"]
    if param_function == "nearest_house_matching_criterion":
        value &= 0xFF
        criterion = {
            0: "SEARCH_HOUSE_BY_TYPE",
            1: "SEARCH_HOUSE_BY_CLASS",
            2: "SEARCH_HOUSE_BY_GRFID",
        }.get((value >> 6) & 0x03)
        if criterion is None:
            return None
        radius = value & 0x3F
        if radius == 0:
            return None
        return [str(radius), criterion]
    if param_function == "platform_info_param":
        platform = {
            0x40: "PLATFORM_SAME_STATION",
            0x41: "PLATFORM_SAME_SECTION",
            0x46: "PLATFORM_SAME_STATION",
            0x47: "PLATFORM_SAME_SECTION",
            0x49: "PLATFORM_SAME_DIRECTION",
        }.get(value & 0xFF)
        return [platform] if platform is not None else None
    if param_function in {
        "badge_parameter",
        "vehicle_railtype",
        "vehicle_roadtype",
        "vehicle_tramtype",
    }:
        label = (value & 0xFFFFFFFF).to_bytes(4, "little")
        try:
            text = label.decode("ascii")
        except UnicodeDecodeError:
            return None
        if not all(" " <= character <= "~" for character in text):
            return None
        if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", text):
            return [text]
        return [json.dumps(text)]
    return None


def _find_call_end(expression: str, open_index: int) -> int | None:
    depth = 0
    quote = None
    escaped = False
    for index in range(open_index, len(expression)):
        character = expression[index]
        if quote is not None:
            if escaped:
                escaped = False
            elif character == "\\":
                escaped = True
            elif character == quote:
                quote = None
            continue
        if character in {"'", '"'}:
            quote = character
        elif character == "(":
            depth += 1
        elif character == ")":
            depth -= 1
            if depth == 0:
                return index + 1
    return None


def _format_named_action2_calls(expression: str, feature: str) -> str:
    table = ACTION2_VARIABLE_TABLES.get(feature, {})
    entries = dict(table)
    for entry in table.values():
        replaced_by = entry.get("replaced_by")
        if isinstance(replaced_by, str):
            entries.setdefault(replaced_by, entry)

    replacements = []
    index = 0
    while index < len(expression):
        if expression[index] in {"'", '"'}:
            quote = expression[index]
            index += 1
            escaped = False
            while index < len(expression):
                character = expression[index]
                index += 1
                if escaped:
                    escaped = False
                elif character == "\\":
                    escaped = True
                elif character == quote:
                    break
            continue
        if not (expression[index].isalpha() or expression[index] == "_"):
            index += 1
            continue

        name_start = index
        index += 1
        while index < len(expression) and (
            expression[index].isalnum() or expression[index] == "_"
        ):
            index += 1
        name = expression[name_start:index]
        open_index = index
        while open_index < len(expression) and expression[open_index].isspace():
            open_index += 1
        entry = entries.get(name)
        if entry is None or not entry.get("param_function"):
            continue
        if open_index >= len(expression) or expression[open_index] != "(":
            continue
        end = _find_call_end(expression, open_index)
        if end is None:
            continue

        arguments = _split_expression_arguments(
            expression[open_index + 1:end - 1]
        )
        param_function = str(entry["param_function"])
        if not arguments:
            continue
        if param_function == "cargo_accepted_nearby":
            param_value = _parse_integer_literal(arguments[0])
            if param_value is not None:
                decoded = _decode_action2_parameter(param_function, param_value)
                if decoded is not None:
                    arguments[0] = decoded[0]
                    replacements.append(
                        (
                            name_start,
                            end,
                            f"{name}({', '.join(arguments)})",
                        )
                    )
                    index = end
            continue
        if len(arguments) != 1:
            continue
        param_value = _parse_integer_literal(arguments[0])
        if param_value is None:
            continue
        decoded = _decode_action2_parameter(param_function, param_value)
        if decoded is not None:
            replacements.append(
                (name_start, end, f"{name}({', '.join(decoded)})")
            )
            index = end

    for start, end, replacement in reversed(replacements):
        expression = expression[:start] + replacement + expression[end:]
    return expression


def _entry_range(entry: dict[str, object]) -> tuple[int, int]:
    start = int(entry.get("start", 0))
    return start, start + int(entry.get("size", 32))


def _entry_transform(entry: dict[str, object]) -> tuple[object, object, object, object]:
    return (
        entry.get("value_function"),
        entry.get("value_function_args"),
        entry.get("param_function"),
        entry.get("param_function_args"),
    )


def _range_candidates(
    table: dict[str, dict[str, object]],
    variable_id: int,
    start: int,
    end: int,
) -> list[tuple[str, dict[str, object]]]:
    candidates = []
    for name, entry in table.items():
        if entry.get("var") != variable_id:
            continue
        entry_start, entry_end = _entry_range(entry)
        if entry_start <= start and end <= entry_end:
            candidates.append((name, entry))
    return candidates


def _preferred_range_candidate(
    candidates: list[tuple[str, dict[str, object]]],
    start: int,
) -> tuple[str, dict[str, object]] | None:
    if not candidates:
        return None
    return min(
        candidates,
        key=lambda candidate: (
            _entry_range(candidate[1])[1] - _entry_range(candidate[1])[0],
            candidate[1].get("start", 0) != start,
            candidate[0],
        ),
    )


def _variable_basis_comment(
    feature: str,
    variable_id: int,
    start: int,
    end: int,
) -> str:
    names = []
    for name, entry in VA2_VARIABLE_TABLES.get(feature, {}).items():
        if entry.get("var") != variable_id:
            continue
        entry_start, entry_end = _entry_range(entry)
        if entry_start < end and start < entry_end:
            names.append(
                (
                    entry_start <= start and end <= entry_end,
                    entry_start == start,
                    entry_end - entry_start,
                    name,
                )
            )
    if names:
        names.sort(
            key=lambda candidate: (
                not candidate[0],
                not candidate[1],
                candidate[2],
                candidate[3],
            )
        )
        source_name = names[0][3]
        action2_candidates = _range_candidates(
            ACTION2_VARIABLE_TABLES.get(feature, {}),
            variable_id,
            start,
            end,
        )
        action2_candidate = _preferred_range_candidate(
            action2_candidates, start
        )
        if action2_candidate is not None:
            target_name = str(
                action2_candidate[1].get("replaced_by") or action2_candidate[0]
            )
            if target_name != source_name:
                return (
                    f" /* based on VA2 variable {source_name}; "
                    f"NML variable {target_name} */"
                )
        return f" /* based on VA2 variable {source_name} */"

    action2_candidates = _range_candidates(
        ACTION2_VARIABLE_TABLES.get(feature, {}),
        variable_id,
        start,
        end,
    )
    action2_candidate = _preferred_range_candidate(
        action2_candidates, start
    )
    if action2_candidate is not None:
        target_name = str(
            action2_candidate[1].get("replaced_by") or action2_candidate[0]
        )
        return f" /* based on NML variable {target_name} */"
    return ""


def _raw_var_expression(
    variable: str,
    shift_text: str,
    mask_text: str | None,
    param_text: str | None,
    has_options: bool,
    comment: str = "",
) -> str:
    if has_options:
        parts = [variable, shift_text, mask_text or "0xFFFFFFFF"]
        if param_text is not None:
            parts.append(param_text)
        return f"var[{', '.join(parts)}]{comment}"
    return f"var[{variable}]{comment}"


def _persistent_storage_read(
    register: int,
    shift: int,
    mask: int,
) -> str | None:
    return _register_storage_read("LOAD_PERM", register, shift, mask, 0xFF)


def _register_storage_read(
    loader: str,
    register: int,
    shift: int,
    mask: int,
    max_register: int,
) -> str | None:
    if not 0 <= register <= max_register or not 0 <= shift <= 31:
        return None
    if not 0 <= mask <= 0xFFFFFFFF:
        return None
    if mask == 0:
        return "0"

    load = f"{loader}(0x{register:X})"
    if shift == 0 and mask == 0xFFFFFFFF:
        return load

    bit_count = min(mask.bit_length(), 32 - shift)
    extracted = f"getbits({load}, {shift}, {bit_count})"
    extracted_mask = mask & ((1 << bit_count) - 1)
    if extracted_mask != (1 << bit_count) - 1:
        return f"({extracted} & 0x{mask:X})"
    return extracted


def _grf_parameter_read(
    parameter: int,
    shift: int,
    mask: int,
) -> str | None:
    if not 0 <= parameter <= 0xFF or not 0 <= shift <= 31:
        return None
    if not 0 <= mask <= 0xFFFFFFFF:
        return None
    if mask == 0:
        return "0"

    value = f"param[0x{parameter:02X}]"
    if shift == 0 and mask == 0xFFFFFFFF:
        return value

    bit_count = min(mask.bit_length(), 32 - shift)
    extracted = f"getbits({value}, {shift}, {bit_count})"
    extracted_mask = mask & ((1 << bit_count) - 1)
    if extracted_mask != (1 << bit_count) - 1:
        return f"({extracted} & 0x{mask:X})"
    return extracted


def _va2_variable_expression(name: str, feature: str) -> str:
    source = VA2_VARIABLE_TABLES.get(feature, {}).get(name)
    if source is None:
        return name
    start, end = _entry_range(source)
    candidates = _range_candidates(
        ACTION2_VARIABLE_TABLES.get(feature, {}),
        int(source["var"]),
        start,
        end,
    )
    candidate = _preferred_range_candidate(candidates, start)
    if candidate is None:
        var_text = f"0x{int(source['var']):X}"
        mask = (1 << int(source["size"])) - 1
        raw = _raw_var_expression(
            var_text,
            str(start),
            f"0x{mask:X}",
            None,
            True,
            f" /* based on VA2 variable {name} */",
        )
        return raw

    target_name, target = candidate
    target_start, target_end = _entry_range(target)
    exact_range = (target_start, target_end) == (start, end)
    if target.get("param_function") or target.get("replaced_by"):
        return _raw_var_expression(
            f"0x{int(source['var']):X}",
            str(start),
            f"0x{((1 << int(source['size'])) - 1):X}",
            None,
            True,
            f" /* based on VA2 variable {name} */",
        )

    source_transform = _entry_transform(source)
    target_transform = _entry_transform(target)
    if exact_range and source_transform == target_transform:
        return target_name
    if (
        source_transform == (None, None, None, None)
        and target_transform == (None, None, None, None)
    ):
        return f"getbits({target_name}, {start - target_start}, {end - start})"

    return _raw_var_expression(
        f"0x{int(source['var']):X}",
        str(start),
        f"0x{((1 << int(source['size'])) - 1):X}",
        None,
        True,
        f" /* based on VA2 variable {name} */",
    )


def _format_va2_variable_names(expression: str, feature: str) -> str:
    variables = VA2_VARIABLE_TABLES.get(feature, {})
    if not variables:
        return expression

    replacements = []
    index = 0
    while index < len(expression):
        if expression.startswith("/*", index):
            comment_end = expression.find("*/", index + 2)
            index = len(expression) if comment_end < 0 else comment_end + 2
            continue
        if expression.startswith("//", index):
            newline = expression.find("\n", index + 2)
            index = len(expression) if newline < 0 else newline + 1
            continue
        if expression[index] in {"'", '"'}:
            quote = expression[index]
            index += 1
            escaped = False
            while index < len(expression):
                character = expression[index]
                index += 1
                if escaped:
                    escaped = False
                elif character == "\\":
                    escaped = True
                elif character == quote:
                    break
            continue
        if not (expression[index].isalpha() or expression[index] == "_"):
            index += 1
            continue

        name_start = index
        index += 1
        while index < len(expression) and (
            expression[index].isalnum() or expression[index] == "_"
        ):
            index += 1
        name = expression[name_start:index]
        if name not in variables:
            continue
        open_index = index
        while open_index < len(expression) and expression[open_index].isspace():
            open_index += 1
        if open_index < len(expression) and expression[open_index] == "(":
            continue
        replacements.append(
            (name_start, index, _va2_variable_expression(name, feature))
        )

    for start, end, replacement in reversed(replacements):
        expression = expression[:start] + replacement + expression[end:]
    return expression


def _format_var_inner(
    arguments: str,
    feature: str = "",
    switch_ranges: list[tuple[int, int]] | None = None,
    default_range_exists: bool = False,
    allow_persistent_storage: bool = True,
) -> str:
    first, *rest = [part.strip() for part in arguments.split(",", 1)]
    variable = first.strip()
    options = rest[0] if rest else ""
    if not variable.startswith("0x") and variable.isdigit():
        variable = f"0x{int(variable, 10):X}"
    elif variable.lower().startswith("0x"):
        variable = f"0x{int(variable, 16):X}"

    shift_match = re.search(r"\bshift\s*=\s*([^,\s]+)", options)
    mask_match = re.search(r"\band\s*=\s*([^,\s]+)", options)
    param_match = re.search(r"\bparam\s*=\s*\(([^)]*)\)", options)

    variable_id = int(variable, 16)
    shift = shift_match.group(1) if shift_match else "0"
    if shift.isdigit():
        shift = str(int(shift, 10))
    else:
        try:
            shift = str(int(shift, 16 if shift.lower().startswith("0x") else 10))
        except ValueError:
            pass
    shift_value = 0
    try:
        shift_value = int(shift, 0)
    except ValueError:
        pass

    shift_text = "0"
    if shift_match:
        raw_shift = shift_match.group(1)
        if raw_shift.isdigit():
            shift_text = str(int(raw_shift, 10))
        elif raw_shift.lower().startswith("0x"):
            shift_text = f"0x{int(raw_shift, 16):X}"
        else:
            shift_text = raw_shift

    mask_text = None
    if mask_match:
        raw_mask = mask_match.group(1)
        if raw_mask.isdigit():
            mask_text = f"0x{int(raw_mask, 10):X}"
        elif raw_mask.lower().startswith("0x"):
            mask_text = f"0x{int(raw_mask, 16):X}"
        else:
            mask_text = raw_mask

    param_text = None
    if param_match:
        raw_param = param_match.group(1).strip()
        if raw_param.isdigit():
            param_text = str(int(raw_param, 10))
        elif raw_param.lower().startswith("0x"):
            param_text = f"0x{int(raw_param, 16):X}"
        else:
            param_text = raw_param

    mask_value = (
        _parse_integer_literal(mask_match.group(1))
        if mask_match
        else 0xFFFFFFFF
    )
    param_value = (
        _parse_integer_literal(param_match.group(1))
        if param_match
        else None
    )
    storage_error = None
    if variable_id == 0x7C:
        if not allow_persistent_storage:
            storage_error = (
                "Persistent Storage access may use a GRFID from TEMP[0x100]"
            )
        elif param_value is None:
            storage_error = (
                "Persistent Storage access requires a constant register number"
            )
        else:
            persistent_storage_read = _persistent_storage_read(
                param_value,
                shift_value,
                mask_value if mask_value is not None else -1,
            )
            if persistent_storage_read is not None:
                return persistent_storage_read
            storage_error = (
                "Persistent Storage access requires register 0..255, "
                "shift 0..31, and a 32-bit mask"
            )
    elif variable_id == 0x7D:
        if param_value is None:
            storage_error = (
                "Temporary Storage access requires a constant register number"
            )
        else:
            temporary_storage_read = _register_storage_read(
                "LOAD_TEMP",
                param_value,
                shift_value,
                mask_value if mask_value is not None else -1,
                0x7F,
            )
            if temporary_storage_read is not None:
                return temporary_storage_read
            storage_error = (
                "Temporary Storage access requires register 0..127, "
                "shift 0..31, and a 32-bit mask"
            )
    elif variable_id == 0x7F:
        if param_value is None:
            storage_error = (
                "GRF parameter access requires a constant parameter number"
            )
        else:
            parameter_read = _grf_parameter_read(
                param_value,
                shift_value,
                mask_value if mask_value is not None else -1,
            )
            if parameter_read is not None:
                return parameter_read
            storage_error = (
                "GRF parameter access requires parameter 0..255, "
                "shift 0..31, and a 32-bit mask"
            )

    if not shift_match and not mask_match and not param_match:
        bare_candidates = [
            (name, entry)
            for name, entry in ACTION2_VARIABLE_TABLES.get(feature, {}).items()
            if entry.get("var") == variable_id
            and entry.get("start", 0) == 0
            and not entry.get("param_function")
            and not entry.get("replaced_by")
        ]
        if bare_candidates:
            largest_size = max(
                int(entry.get("size", 0)) for _, entry in bare_candidates
            )
            largest_candidates = [
                (name, entry)
                for name, entry in bare_candidates
                if entry.get("size") == largest_size
            ]
            if len(largest_candidates) == 1:
                return largest_candidates[0][0]

    if not mask_match and param_value is not None:
        parameter_entries = [
            entry
            for entry in ACTION2_VARIABLE_TABLES.get(feature, {}).values()
            if entry.get("var") == variable_id
            and entry.get("start", 0) == shift_value
            and entry.get("param_function")
        ]
        if parameter_entries:
            mask_value = (1 << int(parameter_entries[0].get("size", 32))) - 1
    mask_valid = mask_value is not None and 0 <= mask_value <= 0xFFFFFFFF
    if mask_valid and mask_value == 0 and param_value is None:
        return "0"

    if mask_valid and shift_value >= 0:
        width = mask_value.bit_length()
        query_end = shift_value + width
        if (
            switch_ranges
            and default_range_exists
            and mask_value == (1 << width) - 1
            and all(0 <= low <= high for low, high in switch_ranges)
        ):
            narrow_candidates = [
                (name, entry)
                for name, entry in ACTION2_VARIABLE_TABLES.get(
                    feature, {}
                ).items()
                if entry.get("var") == variable_id
                and entry.get("start", 0) == shift_value
                and shift_value < query_end
                and _entry_range(entry)[1] <= query_end
                and int(entry.get("size", 32)) < width
                and not entry.get("param_function")
                and not entry.get("replaced_by")
                and not entry.get("value_function")
            ]
            valid_candidates = [
                candidate
                for candidate in narrow_candidates
                if all(
                    high < (1 << int(candidate[1].get("size", 32)))
                    for _, high in switch_ranges
                )
            ]
            if valid_candidates:
                smallest_size = min(
                    int(entry.get("size", 32))
                    for _, entry in valid_candidates
                )
                smallest_candidates = [
                    candidate
                    for candidate in valid_candidates
                    if int(candidate[1].get("size", 32)) == smallest_size
                ]
                smallest_candidates.sort(key=lambda candidate: candidate[0])
                return smallest_candidates[0][0]

        candidates = _range_candidates(
            ACTION2_VARIABLE_TABLES.get(feature, {}),
            variable_id,
            shift_value,
            query_end,
        )
        candidate = _preferred_range_candidate(
            candidates, shift_value
        )
        if candidate is not None:
            name, entry = candidate
            entry_start, entry_end = _entry_range(entry)
            exact_range = (entry_start, entry_end) == (
                shift_value,
                query_end,
            )
            full_mask = mask_value == (1 << width) - 1
            if param_value is not None:
                if (
                    exact_range
                    and full_mask
                    and entry.get("param_function")
                    and not entry.get("replaced_by")
                ):
                    param_function = str(entry["param_function"])
                    if param_function in {
                        "signed_tile_offset",
                        "unsigned_tile_offset",
                    }:
                        x, y = _parse_packed_tile_offset(
                            param_value,
                            signed=param_function == "signed_tile_offset",
                        )
                        return f"{name}({x}, {y})"
                    decoded = _decode_action2_parameter(
                        param_function, param_value
                    )
                    if decoded is not None:
                        return f"{name}({', '.join(decoded)})"
            elif not entry.get("param_function") and not entry.get(
                "replaced_by"
            ):
                if exact_range and full_mask:
                    return name
                if not entry.get("value_function"):
                    relative_start = shift_value - entry_start
                    extracted = (
                        f"getbits({name}, {relative_start}, {width})"
                    )
                    if mask_value != (1 << width) - 1:
                        extracted = f"({extracted} & 0x{mask_value:X})"
                    return extracted

    end_for_comment = (
        shift_value + mask_value.bit_length()
        if mask_valid and shift_value >= 0
        else shift_value + 1
    )
    comment = _variable_basis_comment(
        feature,
        variable_id,
        shift_value,
        max(end_for_comment, shift_value + 1),
    )
    if storage_error:
        comment = f" /* TODO: {storage_error} */" + comment
    return _raw_var_expression(
        variable,
        shift_text,
        mask_text,
        param_text,
        bool(shift_match or mask_match or param_text is not None),
        comment,
    )


def _format_var_expression(
    match: re.Match[str],
    feature: str = "",
    allow_persistent_storage: bool = True,
) -> str:
    return _format_var_inner(
        match.group(1),
        feature,
        allow_persistent_storage=allow_persistent_storage,
    )


def _split_expression_arguments(text: str) -> list[str]:
    arguments = []
    start = 0
    depth = 0
    quote = None
    escaped = False
    for index, char in enumerate(text):
        if quote is not None:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == quote:
                quote = None
            continue
        if char in {"'", '"'}:
            quote = char
            continue
        if char in "([":
            depth += 1
        elif char in ")]":
            depth -= 1
        elif char == "," and depth == 0:
            arguments.append(text[start:index].strip())
            start = index + 1
    arguments.append(text[start:].strip())
    return arguments


def _matching_delimiter(text: str, open_index: int) -> int | None:
    opening = text[open_index]
    closing = {"(": ")", "[": "]"}.get(opening)
    if closing is None:
        return None

    depth = 1
    quote = None
    escaped = False
    for index in range(open_index + 1, len(text)):
        character = text[index]
        if quote is not None:
            if escaped:
                escaped = False
            elif character == "\\":
                escaped = True
            elif character == quote:
                quote = None
            continue
        if character in {"'", '"'}:
            quote = character
        elif character == opening:
            depth += 1
        elif character == closing:
            depth -= 1
            if depth == 0:
                return index
    return None


def _split_top_level_operator(
    expression: str,
    operator: str,
) -> list[str] | None:
    parts = []
    start = 0
    depth = 0
    quote = None
    escaped = False
    for index, character in enumerate(expression):
        if quote is not None:
            if escaped:
                escaped = False
            elif character == "\\":
                escaped = True
            elif character == quote:
                quote = None
            continue
        if character in {"'", '"'}:
            quote = character
        elif character in "([":
            depth += 1
        elif character in ")]":
            depth -= 1
        elif depth == 0 and expression.startswith(operator, index):
            if operator in {"+", "*"} and index == start:
                continue
            if operator == "+" and expression[index - 1:index] in {
                "=", "!", "<", ">"
            }:
                continue
            if operator == "+" and expression[index + 1:index + 2] == "=":
                continue
            if operator == "*" and expression[index + 1:index + 2] == "*":
                continue
            parts.append(expression[start:index].strip())
            start = index + len(operator)
    if not parts:
        return None
    parts.append(expression[start:].strip())
    return parts


def _literal_integer(expression: str) -> int | None:
    return _parse_integer_literal(expression.strip())


def _known_expression_bitmask(expression: str) -> int | None:
    expression = expression.strip()
    while (
        expression.startswith("(")
        and _matching_delimiter(expression, 0) == len(expression) - 1
    ):
        expression = expression[1:-1].strip()

    literal = _literal_integer(expression)
    if literal is not None:
        return literal & 0xFFFFFFFF if literal >= 0 else None

    and_parts = _split_top_level_operator(expression, "&")
    if and_parts is not None and len(and_parts) == 2:
        for possible_mask in (and_parts[1], and_parts[0]):
            mask = _literal_integer(possible_mask)
            if mask is not None and 0 <= mask <= 0xFFFFFFFF:
                return mask
        return None

    shift_parts = _split_top_level_operator(expression, "<<")
    if shift_parts is not None and len(shift_parts) == 2:
        shift = _literal_integer(shift_parts[1])
        value_mask = _known_expression_bitmask(shift_parts[0])
        if shift is not None and 0 <= shift < 32 and value_mask is not None:
            return (value_mask << shift) & 0xFFFFFFFF

    if expression.startswith("getbits("):
        open_index = expression.find("(")
        if _matching_delimiter(expression, open_index) == len(expression) - 1:
            arguments = _split_expression_arguments(expression[open_index + 1:-1])
            if len(arguments) == 3:
                first = _literal_integer(arguments[1])
                amount = _literal_integer(arguments[2])
                if (
                    first is not None
                    and amount is not None
                    and 0 <= first < 32
                    and 0 <= amount <= 32 - first
                ):
                    return (1 << amount) - 1
    return None


def _simplify_nml_expression(expression: str) -> str:
    expression = expression.strip()
    if not expression:
        return expression

    if (
        expression.startswith("(")
        and _matching_delimiter(expression, 0) == len(expression) - 1
    ):
        return f"({_simplify_nml_expression(expression[1:-1])})"

    rebuilt = []
    index = 0
    while index < len(expression):
        character = expression[index]
        if character in {"'", '"'}:
            quote = character
            end = index + 1
            escaped = False
            while end < len(expression):
                current = expression[end]
                end += 1
                if escaped:
                    escaped = False
                elif current == "\\":
                    escaped = True
                elif current == quote:
                    break
            rebuilt.append(expression[index:end])
            index = end
            continue
        if character not in "([":
            rebuilt.append(character)
            index += 1
            continue

        close_index = _matching_delimiter(expression, index)
        if close_index is None:
            rebuilt.append(expression[index:])
            break
        inner = expression[index + 1:close_index]
        if character == "(":
            name_start = index
            while name_start > 0 and (
                expression[name_start - 1].isalnum()
                or expression[name_start - 1] == "_"
            ):
                name_start -= 1
            function_name = expression[name_start:index]
            if function_name:
                arguments = [
                    _simplify_nml_expression(argument)
                    for argument in _split_expression_arguments(inner)
                ]
                if (
                    function_name == "getbits"
                    and len(arguments) == 3
                    and _literal_integer(arguments[1]) == 0
                    and _literal_integer(arguments[2]) == 32
                ):
                    value = arguments[0]
                    is_atomic = bool(
                        re.fullmatch(
                            r"(?:[A-Za-z_][A-Za-z0-9_]*|0[xX][0-9A-Fa-f]+|[0-9]+)",
                            value,
                        )
                    )
                    if not is_atomic and "(" in value:
                        call_open = value.find("(")
                        is_atomic = (
                            call_open > 0
                            and _matching_delimiter(value, call_open)
                            == len(value) - 1
                        )
                    for _ in function_name:
                        if rebuilt:
                            rebuilt.pop()
                    rebuilt.append(
                        value if is_atomic else f"({value})"
                    )
                else:
                    rebuilt.append(f"({', '.join(arguments)})")
                index = close_index + 1
                continue
        rebuilt.append(
            character
            + _simplify_nml_expression(inner)
            + expression[close_index]
        )
        index = close_index + 1

    simplified = "".join(rebuilt).strip()
    plus_parts = _split_top_level_operator(simplified, "+")
    if plus_parts is not None:
        simplified_parts = [
            _simplify_nml_expression(part) for part in plus_parts
        ]
        masks = [
            _known_expression_bitmask(part) for part in simplified_parts
        ]
        if all(mask is not None for mask in masks):
            occupied = 0
            disjoint = True
            for mask in masks:
                if occupied & mask:
                    disjoint = False
                    break
                occupied |= mask
            if disjoint:
                return " | ".join(simplified_parts)
        return " + ".join(simplified_parts)

    multiplication_parts = _split_top_level_operator(simplified, "*")
    if multiplication_parts is not None and len(multiplication_parts) == 2:
        left, right = multiplication_parts
        left_value = _literal_integer(left)
        right_value = _literal_integer(right)
        factor = right_value if left_value is None else left_value
        operand = left if left_value is None else right
        if factor is not None and factor > 1 and factor & (factor - 1) == 0:
            shift = factor.bit_length() - 1
            if shift < 32:
                return f"({operand} << {shift})"
        return f"{left} * {right}"
    return simplified


def _format_pseudo_operator(expression: str) -> str:
    names = (
        "cmpu",
        "cmps",
        "cmp",
        "ucmp",
        "minu",
        "maxu",
        "mins",
        "maxs",
        "divu",
        "modu",
        "divs",
        "mods",
        "rotu",
        "TSTO",
        "PSTO",
        "hasbit",
        "nhasbit",
        "SHRU",
        "SHR",
        "SHL",
    )

    for name in names:
        pattern = rf"\b{re.escape(name)}\("
        cursor = 0
        while True:
            match = re.search(pattern, expression[cursor:])
            if match is None:
                break
            start = cursor + match.start()
            open_index = start + len(name)
            depth = 0
            end = open_index
            while end < len(expression):
                if expression[end] == "(":
                    depth += 1
                elif expression[end] == ")":
                    depth -= 1
                    if depth == 0:
                        end += 1
                        break
                end += 1
            if end > len(expression):
                break
            inner = expression[open_index + 1:end - 1]
            arguments = _split_expression_arguments(inner)

            if name in {"cmpu", "cmps", "cmp", "ucmp"} and len(arguments) == 2:
                left = _format_pseudo_operator(arguments[0].strip())
                right = _format_pseudo_operator(arguments[1].strip())
                replacement = (
                    f"({left} < {right} ? 0 : "
                    f"({left} == {right} ? 1 : 2))"
                )
            elif name in {"mins", "maxs", "minu", "maxu"} and len(arguments) == 2:
                left = _format_pseudo_operator(arguments[0].strip())
                right = _format_pseudo_operator(arguments[1].strip())
                function = "min" if name in {"mins", "minu"} else "max"
                replacement = f"{function}({left}, {right})"
            elif name in {"divu", "modu", "divs", "mods"} and len(arguments) == 2:
                left = _format_pseudo_operator(arguments[0].strip())
                right = _format_pseudo_operator(arguments[1].strip())
                operator = "/" if name in {"divu", "divs"} else "%"
                replacement = f"({left} {operator} {right})"
            elif name == "rotu" and len(arguments) == 2:
                left = _format_pseudo_operator(arguments[0].strip())
                right = _format_pseudo_operator(arguments[1].strip())
                replacement = (
                    f"(({left} >> {right}) | "
                    f"({left} << (32 - ({right}))))"
                )
            elif name == "TSTO" and len(arguments) == 2:
                value = _format_pseudo_operator(arguments[0].strip())
                address = arguments[1].strip()
                try:
                    address_value = int(
                        address,
                        16 if address.lower().startswith("0x") else 10,
                    )
                except ValueError:
                    address_value = 0
                    address = f"UNKNOWN({address})"
                replacement = (
                    f"STORE_TEMP({value}, 0x{address_value:X})"
                    if address_value or address.isdigit()
                    else f"STORE_TEMP({value}, {address})"
                )
            elif name == "PSTO" and len(arguments) == 2:
                value = _format_pseudo_operator(arguments[0].strip())
                address = arguments[1].strip()
                try:
                    address_value = int(
                        address,
                        16 if address.lower().startswith("0x") else 10,
                    )
                except ValueError:
                    address_value = 0
                    address = f"UNKNOWN({address})"
                replacement = (
                    f"STORE_PERM({value}, 0x{address_value:X})"
                    if address_value or address.isdigit()
                    else f"STORE_PERM({value}, {address})"
                )
            elif name == "hasbit" and len(arguments) == 2:
                value = _format_pseudo_operator(arguments[0].strip())
                bit = _format_pseudo_operator(arguments[1].strip())
                replacement = f"hasbit({value}, {bit})"
            elif name == "nhasbit" and len(arguments) == 2:
                value = _format_pseudo_operator(arguments[0].strip())
                bit = _format_pseudo_operator(arguments[1].strip())
                replacement = f"!hasbit({value}, {bit})"
            elif name in {"SHRU", "SHR", "SHL"} and len(arguments) == 2:
                left = _format_pseudo_operator(arguments[0].strip())
                right = _format_pseudo_operator(arguments[1].strip())
                operator = "<<" if name == "SHL" else ">>"
                replacement = f"({left} {operator} {right})"
            else:
                cursor = end
                continue

            expression = expression[:start] + replacement + expression[end:]
            cursor = start + len(replacement)

    return expression


def _split_switch_statements(code: str) -> list[str]:
    statements = []
    start = 0
    depth = 0
    quote = None
    triple_quote = False
    escaped = False
    index = 0

    while index < len(code):
        char = code[index]

        if quote is not None:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif triple_quote and code.startswith(quote * 3, index):
                quote = None
                triple_quote = False
                index += 2
            elif not triple_quote and char == quote:
                quote = None
        elif char in {"'", '"'}:
            quote = char
            triple_quote = code.startswith(char * 3, index)
            if triple_quote:
                index += 2
        elif char in "([{":
            depth += 1
        elif char in ")]}":
            depth -= 1
        elif char in "\r\n" and depth == 0:
            statement = code[start:index].strip()
            if statement:
                statements.append(statement)
            if char == "\r" and index + 1 < len(code) and code[index + 1] == "\n":
                index += 1
            start = index + 1

        index += 1

    statement = code[start:].strip()
    if statement:
        statements.append(statement)
    return statements


def _format_switch_expression(
    code: object,
    feature: str = "",
    switch_ranges: list[tuple[int, int]] | None = None,
    default_range_exists: bool = False,
    allow_persistent_storage: bool = True,
    callback_variable_contexts: dict[str, str] | None = None,
) -> tuple[str, str | None]:
    if not isinstance(code, str):
        return str(code), "// TODO: Cannot convert non-string switch expression"

    expression = code.strip()
    allow_persistent_storage = (
        allow_persistent_storage
        and feature not in {"FEAT_TOWNS", "TOWN", "TOWNS"}
    )
    statements = _split_switch_statements(expression)
    if len(statements) > 1:
        formatted_statements = [
            _format_switch_expression(
                statement,
                feature,
                switch_ranges if index == len(statements) - 1 else None,
                default_range_exists if index == len(statements) - 1 else False,
                allow_persistent_storage,
                callback_variable_contexts,
            )[0]
            for index, statement in enumerate(statements)
        ]
        return f"[{', '.join(formatted_statements)}]", None

    expression = _format_expression_constants(
        expression, feature, callback_variable_contexts
    )
    expression = re.sub(r"\bu/\s*", " / ", expression)
    expression = re.sub(r"\bu>>\s*", " >> ", expression)
    expression = re.sub(r"\bs>>\s*", " >> ", expression)
    expression = re.sub(r"\b([us])<<\s*", " << ", expression)
    for old_name, modern_expression in INDUSTRY_VARIABLE_ALIASES.items():
        expression = re.sub(
            rf"\b{re.escape(old_name)}\b",
            modern_expression,
            expression,
        )
    expression = _format_va2_variable_names(expression, feature)
    expression = _format_pseudo_operator(expression)
    var_placeholders: dict[str, str] = {}

    def protect_var(match: re.Match[str]) -> str:
        placeholder = f"__DECOMP_VAR_{len(var_placeholders)}__"
        var_placeholders[placeholder] = _format_var_expression(
            match,
            feature,
            allow_persistent_storage,
        )
        return placeholder

    var_parts = []
    cursor = 0
    while True:
        start = expression.find("var(", cursor)
        if start < 0:
            var_parts.append(expression[cursor:])
            break
        var_parts.append(expression[cursor:start])
        open_index = start + 3
        depth = 0
        end = open_index
        while end < len(expression):
            if expression[end] == "(":
                depth += 1
            elif expression[end] == ")":
                depth -= 1
                if depth == 0:
                    end += 1
                    break
            end += 1
        inner = expression[open_index + 1:end - 1]
        placeholder = f"__DECOMP_VAR_{len(var_placeholders)}__"
        var_placeholders[placeholder] = _format_var_inner(
            inner,
            feature,
            switch_ranges,
            default_range_exists,
            allow_persistent_storage,
        )
        var_parts.append(placeholder)
        cursor = end
    expression = "".join(var_parts)

    subscript_parts = []
    cursor = 0
    while True:
        match = re.search(r"\bvar\s*\[", expression[cursor:])
        if match is None:
            subscript_parts.append(expression[cursor:])
            break
        start = cursor + match.start()
        open_index = expression.find("[", start)
        subscript_parts.append(expression[cursor:start])
        depth = 1
        end = open_index + 1
        while end < len(expression) and depth:
            if expression[end] == "[":
                depth += 1
            elif expression[end] == "]":
                depth -= 1
            end += 1
        if depth:
            subscript_parts.append(expression[start:])
            break

        arguments = _split_expression_arguments(
            expression[open_index + 1:end - 1]
        )
        variable_id = (
            _parse_integer_literal(arguments[0]) if arguments else None
        )
        if len(arguments) == 4 and variable_id in {0x7C, 0x7D, 0x7F}:
            var_arguments = (
                f"{arguments[0]}, shift={arguments[1]}, "
                f"and={arguments[2]}, param=({arguments[3]})"
            )
            placeholder = f"__DECOMP_VAR_{len(var_placeholders)}__"
            var_placeholders[placeholder] = _format_var_inner(
                var_arguments,
                feature,
                switch_ranges,
                default_range_exists,
                allow_persistent_storage,
            )
            subscript_parts.append(placeholder)
        else:
            subscript_parts.append(expression[start:end])
        cursor = end
    expression = "".join(subscript_parts)
    expression = _format_named_action2_calls(expression, feature)

    assignment_split = []
    depth = 0
    start = 0
    index = 0
    while index < len(expression):
        char = expression[index]
        if char in "([":
            depth += 1
        elif char in ")]":
            depth -= 1
        elif char == "=" and depth == 0:
            before = expression[index - 1] if index > 0 else ""
            after = expression[index + 1] if index + 1 < len(expression) else ""
            if before not in "=!<>":
                assignment_split.append(expression[start:index].strip())
                start = index + 1
                index += 1
                continue
        index += 1
    if start > 0:
        assignment_split.append(expression[start:].strip())
    if len(assignment_split) > 1:
        value = assignment_split[-1].strip()
        targets = assignment_split[:-1]
        stores = []
        for target in targets:
            target_match = re.search(
                r"(TEMP|PERM)\[([^\]]+)\]\s*$",
                target,
            )
            if not target_match:
                continue
            storage, address = target_match.groups()
            address = _format_register_address(address)
            value_expression = re.sub(
                r"\b(TEMP|PERM)\[([^\]]+)\]",
                lambda match: (
                    f"LOAD_{match.group(1)}({_format_register_address(match.group(2))})"
                ),
                value,
            )
            for placeholder, formatted in var_placeholders.items():
                value_expression = value_expression.replace(placeholder, formatted)
            value_expression = re.sub(r"\s+", " ", value_expression).strip()
            value_expression = _simplify_nml_expression(value_expression)
            function = f"STORE_{storage}"
            stores.append(f"{function}({value_expression}, {address})")

        if stores:
            if len(stores) == 1:
                formatted = stores[0]
            else:
                formatted = "[" + ", ".join(stores) + "]"
            return formatted, None

    expression = re.sub(
        r"\b(TEMP|PERM)\[([^\]]+)\]",
        lambda match: (
            f"LOAD_{match.group(1)}({_format_register_address(match.group(2))})"
        ),
        expression,
    )
    for placeholder, formatted in var_placeholders.items():
        expression = expression.replace(placeholder, formatted)
    expression = re.sub(r"\s+", " ", expression).strip()
    expression = _simplify_nml_expression(expression)
    return expression, None


def _switch_return_value(value: object) -> str:
    if isinstance(value, ast.Call) and isinstance(value.func, ast.Name):
        if value.func.id == "Ref" and len(value.args) == 1:
            try:
                result = ast.literal_eval(value.args[0])
            except (ValueError, TypeError):
                result = ast.unparse(value.args[0])
            if (
                isinstance(result, int)
                and not isinstance(result, bool)
                and 0 <= result <= 0xFF
            ):
                reference = f"ref_{result}_XX"
                return (
                    f"{reference}; // TODO: Manually find the matching "
                    f"switch with ref_id={result} and replace {reference}."
                )
            return f"// TODO: Cannot decode Ref target {result!r}"

    if isinstance(value, ast.Name):
        return f"{value.id};"
    if isinstance(value, ast.Constant):
        if isinstance(value.value, int):
            return f"return {value.value};"
        if isinstance(value.value, str):
            return f'return "{value.value}";'
    if isinstance(value, ast.Call):
        if (
            isinstance(value.func, ast.Name)
            and value.func.id == "CB"
            and len(value.args) == 1
        ):
            return f"return {ast.unparse(value.args[0])};"
        call = ast.unparse(value)
        if call.startswith("Ref("):
            return f"// TODO: Cannot decode Ref value: {call}"
        return f"return {call};"
    return f"// TODO: Cannot decode switch return: {ast.unparse(value)}"


def _switch_range_key(
    value: ast.AST, context: str | None = None
) -> str:
    if isinstance(value, ast.Constant) and isinstance(value.value, int):
        number = value.value
        constant_name = _global_constant_name(number, context)
        if constant_name is not None:
            return constant_name
        if 0 <= number <= 9:
            return str(number)
        return f"0x{number:X}"
    if isinstance(value, ast.Tuple) and len(value.elts) == 2:
        start = _switch_range_key(value.elts[0], context)
        end = _switch_range_key(value.elts[1], context)
        return f"{start} .. {end}"
    return ast.unparse(value)


def _switch_range_bounds(value: ast.AST) -> tuple[int, int] | None:
    integer = _ast_integer(value)
    if integer is not None:
        return integer, integer
    if isinstance(value, ast.Tuple) and len(value.elts) == 2:
        start = _ast_integer(value.elts[0])
        end = _ast_integer(value.elts[1])
        if start is not None and end is not None:
            return start, end
    return None


def _range_key_contains(key_node: ast.AST, result: int) -> bool:
    integer = _ast_integer(key_node)
    if integer is not None:
        return integer == result
    if isinstance(key_node, ast.Tuple) and len(key_node.elts) == 2:
        start = _ast_integer(key_node.elts[0])
        end = _ast_integer(key_node.elts[1])
        if start is not None and end is not None:
            return start <= result <= end
    return False


def _targets_equal(targets: set[str | None]) -> bool:
    return len(targets) == 1


def _parse_comparison_call(code: str) -> tuple[str, str, str] | None:
    expression = code.strip()
    match = re.fullmatch(r"(cmpu|cmps|cmp|ucmp)\s*\((.*)\)", expression, re.DOTALL)
    if not match:
        return None
    operator = match.group(1).lower()
    arguments = _split_expression_arguments(match.group(2))
    if len(arguments) != 2:
        return None
    left = _format_pseudo_operator(arguments[0].strip())
    right = _format_pseudo_operator(arguments[1].strip())
    signed = operator in {"cmp", "cmps"}
    return operator, left, right


def _optimize_comparison_switch(
    code: str,
    range_entries: list[tuple[ast.AST, str]],
    default_node: ast.AST | None,
) -> tuple[str, list[tuple[str, str]], str | None] | None:
    parsed = _parse_comparison_call(code)
    if parsed is None:
        return None

    _, left, right = parsed
    default_target = (
        _switch_return_value(default_node) if default_node is not None else None
    )
    if default_target is not None and default_target.startswith("//"):
        return None

    result_targets: dict[int, str | None] = {}
    explicit_results = set()
    for result in (0, 1, 2):
        target = default_target
        for key_node, return_value in range_entries:
            if _range_key_contains(key_node, result):
                explicit_results.add(result)
                if not return_value.startswith("//"):
                    target = return_value
                else:
                    target = None
                break
        result_targets[result] = target

    if explicit_results in ({0, 2}, {0, 1, 2}):
        return None

    candidates_by_used = {
        frozenset({0}): (
            (f"({left} < {right})", {0}, {1, 2}),
        ),
        frozenset({1}): (
            (f"({left} == {right})", {1}, {0, 2}),
        ),
        frozenset({2}): (
            (f"({left} > {right})", {2}, {0, 1}),
        ),
        frozenset({0, 1}): (
            (f"({left} <= {right})", {0, 1}, {2}),
        ),
        frozenset({1, 2}): (
            (f"({left} >= {right})", {1, 2}, {0}),
        ),
    }
    candidates = candidates_by_used.get(frozenset(explicit_results))
    if candidates is None:
        candidates = (
            (f"({left} < {right})", {0}, {1, 2}),
            (f"({left} == {right})", {1}, {0, 2}),
            (f"({left} <= {right})", {0, 1}, {2}),
            (f"({left} >= {right})", {1, 2}, {0}),
            (f"({left} > {right})", {2}, {0, 1}),
        )

    for expression, true_results, false_results in candidates:
        true_targets = {result_targets[result] for result in true_results}
        false_targets = {result_targets[result] for result in false_results}
        if not _targets_equal(true_targets) or not _targets_equal(false_targets):
            continue

        true_target = next(iter(true_targets))
        false_target = next(iter(false_targets))
        optimized_ranges = []
        optimized_default = false_target

        if true_target is not None and true_target != false_target:
            optimized_ranges.append(("1", true_target))
        elif true_target is not None and true_target == false_target:
            optimized_default = true_target

        if true_target is None:
            optimized_ranges = []
            optimized_default = false_target

        if true_target is None and false_target is not None:
            # A condition true has no target: there is no NML range for 1,
            # and the default must represent both false and true? This is
            # not an equality-preserving common relation, so keep ternary.
            continue

        return expression, optimized_ranges, optimized_default

    return None


def _parse_var_spec(
    code: object,
    default_mask: int = 0xFFFFFFFF,
) -> tuple[int, int, int, int | None] | None:
    if not isinstance(code, str):
        return None
    try:
        parseable_code = re.sub(r"\band(?=\s*=)", "msk", code.strip())
        expression = ast.parse(parseable_code, mode="eval").body
    except SyntaxError:
        return None

    if (
        isinstance(expression, ast.Subscript)
        and isinstance(expression.value, ast.Name)
        and expression.value.id == "var"
    ):
        elts = (
            expression.slice.elts
            if isinstance(expression.slice, ast.Tuple)
            else [expression.slice]
        )
        if not elts:
            return None
        variable_id = _ast_integer(elts[0])
        start = _ast_integer(elts[1]) if len(elts) >= 2 else 0
        mask = _ast_integer(elts[2]) if len(elts) >= 3 else default_mask
        param = _ast_integer(elts[3]) if len(elts) >= 4 else None
        if variable_id is None or start is None or mask is None:
            return None
        if len(elts) >= 4 and param is None:
            return None
        return variable_id, start, mask, param

    if (
        isinstance(expression, ast.Call)
        and isinstance(expression.func, ast.Name)
        and expression.func.id == "var"
        and expression.args
    ):
        variable_id = _ast_integer(expression.args[0])
        if variable_id is None:
            return None
        start = 0
        mask = default_mask
        param = None
        for keyword in expression.keywords:
            if keyword.arg == "shift":
                parsed = _ast_integer(keyword.value)
                if parsed is None:
                    return None
                start = parsed
            elif keyword.arg in {"and", "msk"}:
                parsed = _ast_integer(keyword.value)
                if parsed is None:
                    return None
                mask = parsed
            elif keyword.arg == "param":
                parsed = _ast_integer(keyword.value)
                if parsed is None:
                    return None
                param = parsed
        return variable_id, start, mask, param

    return None


def _rewrite_industry_var_64_switch(
    feature: str,
    effective_code: object,
    ranges_node: ast.AST | None,
) -> tuple[str, list[tuple[int, int]], str | None] | None:
    if feature != "FEAT_INDUSTRIES" or not isinstance(ranges_node, ast.Dict):
        return None
    spec = _parse_var_spec(effective_code, default_mask=0xFFFFFFFF)
    if spec is None:
        return None
    variable_id, start, mask, param = spec
    if (
        variable_id != 0x64
        or start != 0
        or mask not in {0xFFFF, 0xFFFFFFFF}
        or param is None
        or not 0 <= param <= 0xFF
    ):
        return None
    if not ranges_node.keys:
        return None

    parsed_ranges: list[tuple[int, int]] = []
    for key_node in ranges_node.keys:
        if key_node is None:
            return None
        bounds = _switch_range_bounds(key_node)
        if bounds is None:
            return None
        parsed_ranges.append(bounds)

    if param & 0x80:
        arg_text = str(param & 0x7F)
    else:
        arg_text = f"{param}, 0"

    if (
        len(parsed_ranges) == 1
        and parsed_ranges[0] == (mask, mask)
    ):
        note = (
            f"// NOTE: Converted var[0x64] == 0x{mask:X} (no instance found) "
            f"to industry_count({arg_text}) == 0; var 0x64 ignores the "
            f"current industry instance if already built."
        )
        return f"industry_count({arg_text})", [(0, 0)], note

    remapped_ranges = [
        (
            0xFFFF if low == 0xFFFFFFFF else low,
            0xFFFF if high == 0xFFFFFFFF else high,
        )
        for low, high in parsed_ranges
    ]
    return f"industry_distance({arg_text})", remapped_ranges, None


def _is_raw_transported_pct_expression(
    feature: str,
    effective_code: object,
    ranges_node: ast.AST | None,
) -> bool:
    if feature != "FEAT_INDUSTRIES" or not isinstance(effective_code, str):
        return False
    stripped = effective_code.strip()
    if stripped in {
        "transported_last_month_pct_1",
        "transported_last_month_pct_2",
    }:
        return True
    spec = _parse_var_spec(stripped, default_mask=0xFF)
    if spec is not None:
        variable_id, start, mask, _ = spec
        if (
            variable_id in {0x9C, 0x9D, 0x71}
            and start == 0
            and mask in {0xFF, 0xFFFF, 0xFFFFFFFF}
        ):
            return True
    if (
        re.fullmatch(r"transported_last_month_pct\s*\(\s*CARGO_OUTPUT_[12]\s*\)", stripped)
        and isinstance(ranges_node, ast.Dict)
    ):
        for key_node in ranges_node.keys:
            if key_node is None:
                continue
            bounds = _switch_range_bounds(key_node)
            if bounds is not None and bounds[1] > 100:
                return True
    return False


def _scale_raw_pct_value(value: int) -> int:
    clamped = max(0, min(255, value))
    return (clamped * 101) // 256


def _format_scaled_pct_key(bounds: tuple[int, int]) -> tuple[str, tuple[int, int]]:
    low = _scale_raw_pct_value(bounds[0])
    high = _scale_raw_pct_value(bounds[1])
    if low == high:
        return str(low), (low, high)
    return f"{low} .. {high}", (low, high)


def _format_range_bounds(bounds: tuple[int, int]) -> str:
    def format_one(number: int) -> str:
        if 0 <= number <= 9:
            return str(number)
        return f"0x{number:X}"

    low, high = bounds
    if low == high:
        return format_one(low)
    return f"{format_one(low)} .. {format_one(high)}"


def generate_switch(
    node: Node,
    callback_variable_contexts: dict[str, str] | None = None,
) -> str:
    args_node = {keyword.arg: keyword.value for keyword in node.call.keywords}
    args = get_arguments(node)

    feature = _feature(args.get("feature", "UNKNOWN"))
    scope = "PARENT" if args.get("related_scope") is True else "SELF"
    switch_name = node.name or f"switch_{feature.lower()}_{node.line}"
    code = args.get("code", "")

    ranges_node = args_node.get("ranges")
    range_entries = []
    switch_notes: list[str] = []

    default_node = args_node.get("default")
    optimized_range_entries = None
    optimized_default = None
    switch_ranges = None
    effective_code = code
    code_statements: list[str] = []
    if isinstance(code, str):
        code_statements = _split_switch_statements(code.strip())
        if len(code_statements) > 1:
            effective_code = code_statements[-1]

    var64_rewrite = _rewrite_industry_var_64_switch(
        feature, effective_code, ranges_node
    )
    if var64_rewrite is not None:
        replacement_expr, remapped_bounds, var64_note = var64_rewrite
        if len(code_statements) > 1:
            code = "\n".join(code_statements[:-1] + [replacement_expr])
        else:
            code = replacement_expr
        effective_code = replacement_expr
        if var64_note:
            switch_notes.append(var64_note)
        for bounds, value_node in zip(remapped_bounds, ranges_node.values):
            range_entries.append(
                (
                    _format_range_bounds(bounds),
                    _switch_return_value(value_node),
                )
            )
    else:
        if (
            isinstance(effective_code, str)
            and re.fullmatch(
                r"\s*var\s*\(.*\)\s*|\s*var\s*\[.*\]\s*",
                effective_code,
                re.DOTALL,
            )
            and default_node is not None
            and isinstance(ranges_node, ast.Dict)
            and ranges_node.keys
        ):
            parsed_ranges = [
                _switch_range_bounds(key_node)
                for key_node in ranges_node.keys
                if key_node is not None
            ]
            if len(parsed_ranges) == len(ranges_node.keys) and all(
                bounds is not None for bounds in parsed_ranges
            ):
                switch_ranges = [
                    bounds for bounds in parsed_ranges if bounds is not None
                ]
        code_constant_context = _constant_context_for_expression(
            effective_code, feature, switch_ranges, callback_variable_contexts
        )
        scale_pct = _is_raw_transported_pct_expression(
            feature, effective_code, ranges_node
        )
        if scale_pct:
            pct_spec = _parse_var_spec(effective_code, default_mask=0xFF)
            if pct_spec is not None and pct_spec[0] in {0x9C, 0x9D}:
                replacement_expr = (
                    "transported_last_month_pct(CARGO_OUTPUT_1)"
                    if pct_spec[0] == 0x9C
                    else "transported_last_month_pct(CARGO_OUTPUT_2)"
                )
                if len(code_statements) > 1:
                    code = "\n".join(code_statements[:-1] + [replacement_expr])
                else:
                    code = replacement_expr
                effective_code = replacement_expr
        scaled_bounds_seen: list[tuple[int, int]] = []
        if isinstance(ranges_node, ast.Dict):
            for key_node, value_node in zip(ranges_node.keys, ranges_node.values):
                if key_node is None:
                    continue
                bounds = _switch_range_bounds(key_node) if scale_pct else None
                if scale_pct and bounds is not None:
                    key_text, scaled_bounds = _format_scaled_pct_key(bounds)
                    if any(
                        not (scaled_bounds[1] < prev[0] or scaled_bounds[0] > prev[1])
                        for prev in scaled_bounds_seen
                    ):
                        overlap_note = (
                            "// TODO: Overlapping percentage ranges after "
                            "0..255 -> 0..100% conversion (adjust boundary manually)."
                        )
                        if overlap_note not in switch_notes:
                            switch_notes.append(overlap_note)
                    scaled_bounds_seen.append(scaled_bounds)
                else:
                    key_text = _switch_range_key(key_node, code_constant_context)
                range_entries.append(
                    (
                        key_text,
                        _switch_return_value(value_node),
                    )
                )
        elif isinstance(ranges_node, ast.Constant) and isinstance(
            ranges_node.value, dict
        ):
            for key, value in ranges_node.value.items():
                range_entries.append((str(key), str(value)))

    ast_range_entries = []
    if isinstance(ranges_node, ast.Dict):
        ast_range_entries = [
            (_switch_return_value(value_node), key_node)
            for key_node, value_node in zip(ranges_node.keys, ranges_node.values)
            if key_node is not None
        ]
        ast_range_entries = [
            (key_node, return_value)
            for return_value, key_node in ast_range_entries
        ]

    optimized = _optimize_comparison_switch(
        code,
        ast_range_entries,
        default_node,
    )
    if optimized is not None:
        expression, optimized_range_entries, optimized_default = optimized
        expression, expression_todo = _format_switch_expression(
            expression,
            feature,
            callback_variable_contexts=callback_variable_contexts,
        )
        range_entries = optimized_range_entries or []
        range_entries = [
            (key, target)
            for key, target in range_entries
        ]
    else:
        expression, expression_todo = _format_switch_expression(
            code,
            feature,
            switch_ranges,
            default_node is not None,
            callback_variable_contexts=callback_variable_contexts,
        )

    lines = [
        f"switch({feature}, {scope}, {switch_name}, {expression}) {{"
    ]
    for note in switch_notes:
        lines.append(f"    {note}")
    if expression_todo:
        lines.append(f"    {expression_todo}")

    for range_key, return_value in range_entries:
        if return_value.startswith("//"):
            lines.append(f"    {range_key}: {return_value}")
        else:
            lines.append(f"    {range_key}: {return_value}")

    if optimized is not None:
        if optimized_default is not None:
            if optimized_default.startswith("//"):
                lines.append(f"    {optimized_default}")
            else:
                lines.append(f"    {optimized_default}")
    else:
        if default_node is not None:
            return_value = _switch_return_value(default_node)
            if return_value.startswith("//"):
                lines.append(f"    {return_value}")
            else:
                lines.append(f"    {return_value}")

        else:
            lines.append(f"    {return_value}")

    lines.append("}")
    return _mark_generator_comments("\n".join(lines))


def _sprite_helpers(node: Node, all_nodes: list[Node]) -> list[Node]:
    node_index = next(
        (index for index, candidate in enumerate(all_nodes) if candidate is node),
        None,
    )
    if node_index is None:
        return []

    helpers = []
    for candidate in all_nodes[node_index + 1:]:
        if candidate.kind == "Comment":
            continue
        if candidate.kind not in {"ImageFile", "FileSprite"}:
            break
        helpers.append(candidate)
    return helpers


def _image_file_paths(nodes: list[Node]) -> dict[str, str]:
    image_paths = {}
    for node in nodes:
        if node.kind != "ImageFile" or node.name is None or not node.call.args:
            continue
        path_node = node.call.args[0]
        if isinstance(path_node, ast.Constant) and isinstance(path_node.value, str):
            image_paths[node.name] = path_node.value
    return image_paths


def _file_sprite_info(
    node: Node,
    image_paths: dict[str, str],
) -> tuple[FileSpriteInfo | None, list[str]]:
    call = node.call
    if len(call.args) < 5:
        return None, ["FileSprite requires an image and four source rectangle values"]

    image_node = call.args[0]
    if isinstance(image_node, ast.Name):
        filename = image_paths.get(image_node.id)
        if filename is None:
            return None, [f"Cannot resolve ImageFile reference {image_node.id!r}"]
    elif isinstance(image_node, ast.Constant) and isinstance(image_node.value, str):
        filename = image_node.value
    elif (
        isinstance(image_node, ast.Call)
        and isinstance(image_node.func, ast.Name)
        and image_node.func.id == "ImageFile"
        and image_node.args
        and isinstance(image_node.args[0], ast.Constant)
        and isinstance(image_node.args[0].value, str)
    ):
        filename = image_node.args[0].value
    else:
        return None, [f"Unsupported FileSprite image {ast.unparse(image_node)!r}"]

    keyword_nodes = {
        keyword.arg: keyword.value
        for keyword in call.keywords
        if keyword.arg is not None
    }

    def value_text(value: ast.AST | None, fallback: str) -> str:
        return ast.unparse(value) if value is not None else fallback

    xofs_node = keyword_nodes.get("xofs")
    yofs_node = keyword_nodes.get("yofs")
    if len(call.args) > 5:
        xofs_node = call.args[5]
    if len(call.args) > 6:
        yofs_node = call.args[6]

    zoom_node = keyword_nodes.get("zoom")
    if len(call.args) > 7:
        zoom_node = call.args[7]
    if zoom_node is None:
        zoom_name = "ZOOM_NORMAL"
    elif isinstance(zoom_node, ast.Name):
        zoom_name = zoom_node.id
    else:
        return None, [f"Unsupported FileSprite zoom {ast.unparse(zoom_node)!r}"]
    if zoom_name not in SOURCE_ZOOM_LEVELS:
        return None, [f"Unsupported FileSprite zoom {zoom_name!r}"]
    zoom = SOURCE_ZOOM_LEVELS[zoom_name]

    depth_node = keyword_nodes.get(
        "bit_depth",
        keyword_nodes.get("bpp", keyword_nodes.get("type")),
    )
    if depth_node is None:
        bit_depth = "BIT_DEPTH_8BPP"
    elif isinstance(depth_node, ast.Name) and depth_node.id in {
        "BIT_DEPTH_8BPP",
        "BIT_DEPTH_32BPP",
    }:
        bit_depth = depth_node.id
    elif isinstance(depth_node, ast.Constant) and depth_node.value in {8, 32}:
        bit_depth = f"BIT_DEPTH_{depth_node.value}BPP"
    else:
        return None, [f"Unsupported FileSprite bit depth {ast.unparse(depth_node)!r}"]

    flags_node = keyword_nodes.get("flags")
    mask_node = keyword_nodes.get("mask")
    mask = None
    if mask_node is not None:
        if isinstance(mask_node, ast.Constant) and isinstance(mask_node.value, str):
            mask = json.dumps(mask_node.value)
        elif isinstance(mask_node, ast.Name) and mask_node.id in image_paths:
            mask = json.dumps(image_paths[mask_node.id])
        else:
            mask = ast.unparse(mask_node)

    supported_keywords = {
        "xofs",
        "yofs",
        "zoom",
        "flags",
        "mask",
        "bit_depth",
        "bpp",
        "type",
    }
    warnings = [
        f"Unsupported FileSprite option {keyword.arg!r}"
        for keyword in call.keywords
        if keyword.arg is not None and keyword.arg not in supported_keywords
    ]

    info = FileSpriteInfo(
        zoom=zoom,
        bit_depth=bit_depth,
        filename=filename,
        coordinates=(
            ast.unparse(call.args[1]),
            ast.unparse(call.args[2]),
            ast.unparse(call.args[3]),
            ast.unparse(call.args[4]),
        ),
        xofs=value_text(xofs_node, "0"),
        yofs=value_text(yofs_node, "0"),
        flags=ast.unparse(flags_node) if flags_node is not None else None,
        mask=mask,
    )
    return info, warnings


def _render_file_sprite(
    sprite: FileSpriteInfo,
    default_filename: str | None,
) -> str:
    parts = [
        *sprite.coordinates,
        sprite.xofs,
        sprite.yofs,
    ]
    if sprite.flags is not None:
        parts.append(sprite.flags)
    if sprite.filename != default_filename or sprite.mask is not None:
        parts.append(json.dumps(sprite.filename))
    if sprite.mask is not None:
        parts.append(sprite.mask)
    return "[" + ", ".join(parts) + "]"


def _generate_old_sprite_set(
    block_name: str,
    first_sprite: int,
    sprites: list[FileSpriteInfo],
    zoom: str | None,
    bit_depth: str,
    lines: list[str],
) -> bool:
    if not sprites:
        return False

    filenames = {sprite.filename for sprite in sprites}
    default_filename = next(iter(filenames)) if len(filenames) == 1 else None
    if zoom is None and bit_depth == "BIT_DEPTH_8BPP":
        parameters = [str(first_sprite)]
        if default_filename is not None:
            parameters.append(json.dumps(default_filename))
        lines.append(f"replace {block_name}({', '.join(parameters)}) {{")
    else:
        if zoom is None:
            zoom = "ZOOM_LEVEL_NORMAL"
        parameters = [block_name, zoom, bit_depth]
        if default_filename is not None:
            parameters.append(json.dumps(default_filename))
        lines.append(f"alternative_sprites({', '.join(parameters)}) {{")

    for sprite in sprites:
        lines.append(f"    {_render_file_sprite(sprite, default_filename)}")
    lines.append("}")
    return True


def _render_spriteset_sprite(
    sprite: FileSpriteInfo,
    default_filename: str | None,
    x_width: int,
    offset_width: int,
) -> str:
    x, y, width, height = sprite.coordinates
    parts = [
        x,
        y,
        width,
        height,
        sprite.xofs.rjust(offset_width),
        sprite.yofs.rjust(offset_width),
    ]
    if sprite.flags is not None:
        parts.append(sprite.flags)
    if sprite.filename != default_filename or sprite.mask is not None:
        parts.append(json.dumps(sprite.filename))
    if sprite.mask is not None:
        parts.append(sprite.mask)
    x_padding = " " * (x_width - len(x) + 1)
    return "[" + x + "," + x_padding + ", ".join(parts[1:]) + "]"


def _action1_counts(node: Node) -> tuple[int, int] | None:
    arguments = get_arguments(node)
    set_count = arguments.get("set_count")
    sprite_count = arguments.get("sprite_count")
    if (
        not isinstance(set_count, int)
        or isinstance(set_count, bool)
        or set_count <= 0
        or not isinstance(sprite_count, int)
        or isinstance(sprite_count, bool)
        or sprite_count <= 0
    ):
        return None
    return set_count, sprite_count


def _spriteset_name(filename: str) -> str:
    name = re.sub(r"\W", "_", Path(filename).stem)
    if not name or name[0].isdigit():
        name = f"_{name}"
    return f"{name}_sprites"


def _action1_spriteset_name(node: Node, all_nodes: list[Node]) -> str | None:
    image_paths = _image_file_paths(all_nodes)
    for helper in _sprite_helpers(node, all_nodes):
        if helper.kind != "FileSprite":
            continue
        sprite, _ = _file_sprite_info(helper, image_paths)
        if sprite is not None:
            return _spriteset_name(sprite.filename)
    return None


def _keyword_values(call: ast.Call) -> dict[str, ast.AST]:
    return {
        keyword.arg: keyword.value
        for keyword in call.keywords
        if keyword.arg is not None
    }


def _dict_values(node: ast.AST) -> dict[str, ast.AST] | None:
    if not isinstance(node, ast.Dict):
        return None
    result = {}
    for key, value in zip(node.keys, node.values):
        if isinstance(key, ast.Constant) and isinstance(key.value, str):
            result[key.value] = value
    return result


def _action1_sprite_reference(
    sprite_id: int,
    feature: str | None,
    layout: Node,
    all_nodes: list[Node],
) -> tuple[str | None, str | None]:
    matches = []
    for candidate in all_nodes:
        if candidate.kind != "Action1" or candidate.line >= layout.line:
            continue
        arguments = _keyword_values(candidate.call)
        candidate_feature = arguments.get("feature")
        if feature is not None and (
            candidate_feature is None
            or ast.unparse(candidate_feature) != feature
        ):
            continue
        counts = _action1_counts(candidate)
        if counts is None:
            continue
        set_count, sprite_count = counts
        first_set_node = arguments.get("first_set")
        if (
            first_set_node is None
            or isinstance(first_set_node, ast.Constant)
            and first_set_node.value is None
        ):
            first_set = 0
        else:
            first_set = _integer_expression(first_set_node)
            if first_set is None:
                continue
        if first_set <= sprite_id < first_set + set_count:
            matches.append((candidate.line, candidate, first_set, sprite_count))

    if not matches:
        feature_label = f" for {feature}" if feature is not None else ""
        return None, (
            f"Cannot resolve non-global SpriteRef id {sprite_id}{feature_label} "
            "to a preceding Action1 spriteset."
        )

    _, action1, first_set, sprite_count = max(matches, key=lambda match: match[0])
    spriteset_name = _action1_spriteset_name(action1, all_nodes)
    if spriteset_name is None:
        return None, f"Action1 spriteset containing id {sprite_id} has no usable FileSprite."

    sprite_index = (sprite_id - first_set) * sprite_count
    if sprite_count == 1:
        index_expression = str(sprite_index)
    elif sprite_count == 2:
        index_expression = (
            f"{sprite_index} + (construction_state == 3 ? 1 : 0)"
        )
    elif sprite_count == 3:
        index_expression = (
            f"{sprite_index} + "
            "(construction_state == 0 ? 0 : "
            "(construction_state == 3 ? 2 : 1))"
        )
    else:
        index_expression = f"{sprite_index} + construction_state"
    return f"{spriteset_name}({index_expression})", None


def generate_action1(node: Node, all_nodes: list[Node]) -> str:
    counts = _action1_counts(node)
    if counts is None:
        return generate_stub(node)
    set_count, sprite_count = counts

    helpers = _sprite_helpers(node, all_nodes)
    file_sprite_nodes = [helper for helper in helpers if helper.kind == "FileSprite"]
    if not file_sprite_nodes:
        return "/// TODO: Action1 has no associated FileSprite entries"

    lines = []
    image_paths = _image_file_paths(all_nodes)
    sprites = []
    for helper in file_sprite_nodes:
        sprite, warnings = _file_sprite_info(helper, image_paths)
        lines.extend(f"/// TODO: {warning}" for warning in warnings)
        if sprite is None:
            continue
        if sprite.zoom is not None or sprite.bit_depth != "BIT_DEPTH_8BPP":
            lines.append(
                f"/// TODO: Action1 spriteset does not support "
                f"{sprite.zoom or 'ZOOM_NORMAL'}/{sprite.bit_depth}; "
                "this sprite was omitted."
            )
            continue
        sprites.append(sprite)

    expected_count = set_count * sprite_count
    if len(sprites) != expected_count:
        lines.append(
            f"/// TODO: Action1 declares {expected_count} sprites, "
            f"but {len(sprites)} usable FileSprite entries were found."
        )
    if not sprites:
        return "\n".join(lines)

    filenames = {sprite.filename for sprite in sprites}
    default_filename = next(iter(filenames)) if len(filenames) == 1 else None
    name = _spriteset_name(sprites[0].filename)
    parameters = [name]
    if default_filename is not None:
        parameters.append(json.dumps(default_filename))
    lines.append(f"spriteset({', '.join(parameters)}) {{")

    x_width = max(len(sprite.coordinates[0]) for sprite in sprites)
    offset_width = max(
        max(len(sprite.xofs), len(sprite.yofs))
        for sprite in sprites
    )
    for sprite in sprites:
        lines.append(
            "    "
            + _render_spriteset_sprite(
                sprite,
                default_filename,
                x_width,
                offset_width,
            )
        )
    lines.append("}")
    return _mark_generator_comments("\n".join(lines))


def _sprite_ref_output(
    sprite_node: ast.AST,
    feature: str | None,
    layout: Node,
    all_nodes: list[Node],
    part_kind: str,
) -> tuple[str | None, list[str], list[str]]:
    if not (
        isinstance(sprite_node, ast.Call)
        and isinstance(sprite_node.func, ast.Name)
        and sprite_node.func.id == "SpriteRef"
    ):
        return ast.unparse(sprite_node), [], []

    fields = _keyword_values(sprite_node)
    id_node = fields.get("id")
    if id_node is None:
        return None, [], ["SpriteRef is missing its id"]

    is_global_node = fields.get("is_global")
    if not (
        isinstance(is_global_node, ast.Constant)
        and type(is_global_node.value) is bool
    ):
        return None, [], ["SpriteRef has no decodable is_global flag"]
    is_global = is_global_node.value
    sprite_id = _integer_expression(id_node)
    if is_global:
        sprite = (
            GLOBAL_SPRITE_NAMES.get(
                sprite_id,
                _format_contextual_constant(
                    sprite_id, "ground_sprite", str(sprite_id)
                ),
            )
            if sprite_id is not None
            else ast.unparse(id_node)
        )
    else:
        if sprite_id is None:
            return None, [], [
                f"Cannot resolve non-global SpriteRef id {ast.unparse(id_node)!r}"
            ]
        sprite, error = _action1_sprite_reference(
            sprite_id,
            feature,
            layout,
            all_nodes,
        )
        if error is not None:
            return None, [], [error]

    def boolean_field(name: str, default: bool) -> bool | None:
        value = fields.get(name)
        if value is None:
            return default
        if isinstance(value, ast.Constant) and type(value.value) is bool:
            return value.value
        return None

    use_recolour = boolean_field("use_recolour", False)
    always_transparent = boolean_field("always_transparent", False)
    no_transparent = boolean_field("no_transparent", False)
    if None in {use_recolour, always_transparent, no_transparent}:
        return None, [], ["SpriteRef has an undecodable transparency/recolour flag"]
    if use_recolour and always_transparent:
        return None, [], [
            "SpriteRef cannot request both remapping and transparent recolouring"
        ]

    properties = []
    if no_transparent and part_kind != "ground":
        properties.append("always_draw: 1;")
    if use_recolour or always_transparent:
        mode = (
            "RECOLOUR_TRANSPARENT"
            if always_transparent
            else "RECOLOUR_REMAP"
        )
        palette_node = fields.get("pal")
        palette_id = _integer_expression(palette_node) if palette_node is not None else 0
        palette = (
            SPRITE_PALETTE_NAMES.get(
                palette_id,
                _format_contextual_constant(
                    palette_id, "palette", str(palette_id)
                ),
            )
            if palette_id is not None
            else ast.unparse(palette_node)
        )
        properties.extend(
            [
                f"recolour_mode: {mode};",
                f"palette: {palette};",
            ]
        )

    supported_fields = {
        "id",
        "pal",
        "is_global",
        "use_recolour",
        "always_transparent",
        "no_transparent",
    }
    warnings = [
        f"Unsupported SpriteRef option {name!r}"
        for name in fields
        if name not in supported_fields
    ]
    return sprite, properties, warnings


def _layout_fields(node: ast.AST) -> dict[str, ast.AST] | None:
    fields = _dict_values(node)
    if fields is not None:
        return fields
    if (
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id == "SpriteRef"
    ):
        return {"sprite": node}
    return None


def _layout_tuple(node: ast.AST, count: int) -> list[str] | None:
    if not isinstance(node, (ast.Tuple, ast.List)) or len(node.elts) != count:
        return None
    if any(
        isinstance(value, ast.Constant) and value.value is None
        for value in node.elts
    ):
        return None
    return [ast.unparse(value) for value in node.elts]


def _render_layout_part(
    part_kind: str,
    part_node: ast.AST,
    feature: str | None,
    layout: Node,
    all_nodes: list[Node],
    warnings: list[str],
) -> list[str] | None:
    fields = _layout_fields(part_node)
    if fields is None:
        warnings.append(f"Cannot decode {part_kind} sprite definition")
        return None

    sprite_node = fields.get("sprite")
    if sprite_node is None:
        warnings.append(f"{part_kind} sprite definition has no sprite")
        return None
    sprite, sprite_properties, sprite_warnings = _sprite_ref_output(
        sprite_node,
        feature,
        layout,
        all_nodes,
        part_kind,
    )
    warnings.extend(sprite_warnings)
    if sprite is None:
        return None

    lines = [f"    {part_kind} {{", f"        sprite: {sprite};"]
    coordinate_fields = {
        "offset": ("xoffset", "yoffset", "zoffset"),
        "extent": ("xextent", "yextent", "zextent"),
        "pixel_offset": ("xoffset", "yoffset"),
    }
    allowed_fields = {"sprite"}
    for source_name, target_names in coordinate_fields.items():
        values_node = fields.get(source_name)
        if values_node is None:
            continue
        allowed_fields.add(source_name)
        if source_name == "pixel_offset" and part_kind != "childsprite":
            warnings.append(
                f"pixel_offset is only supported for child sprites (line {layout.line})"
            )
            return None
        if source_name in {"offset", "extent"} and part_kind != "building":
            warnings.append(
                f"{source_name} is only supported for building sprites "
                f"(line {layout.line})"
            )
            return None
        values = _layout_tuple(values_node, len(target_names))
        if values is None:
            warnings.append(
                f"Cannot decode {source_name} for {part_kind} sprite "
                f"(line {layout.line})"
            )
            return None
        if source_name == "offset":
            signed_values = []
            for index, (value_node, value) in enumerate(
                zip(values_node.elts, values)
            ):
                if index < 2:
                    integer = _integer_expression(value_node)
                    if integer is not None:
                        value = str(_signed_byte(integer))
                signed_values.append(value)
            values = signed_values
        lines.extend(
            f"        {target_name}: {value};"
            for target_name, value in zip(target_names, values)
        )

    for name in fields:
        if name not in allowed_fields:
            warnings.append(
                f"Unsupported {part_kind} sprite option {name!r} "
                f"(line {layout.line})"
            )
    lines.extend(f"        {prop}" for prop in sprite_properties)
    lines.append("    }")
    return lines


def _is_empty_basic_building(part_node: ast.AST) -> bool:
    fields = _layout_fields(part_node)
    if fields is None or "sprite" not in fields:
        return False
    sprite_node = fields["sprite"]
    if not (
        isinstance(sprite_node, ast.Call)
        and isinstance(sprite_node.func, ast.Name)
        and sprite_node.func.id == "SpriteRef"
    ):
        return False
    sprite_fields = _keyword_values(sprite_node)
    sprite_id = _integer_expression(sprite_fields.get("id", ast.Constant(None)))
    is_global = sprite_fields.get("is_global")
    return (
        sprite_id == 0
        and isinstance(is_global, ast.Constant)
        and is_global.value is True
    )


def generate_sprite_layout(node: Node, all_nodes: list[Node]) -> str:
    arguments = _keyword_values(node.call)
    feature_node = arguments.get("feature")
    feature = ast.unparse(feature_node) if feature_node is not None else None
    if node.name is not None:
        layout_name = node.name
    else:
        ref_id = arguments.get("ref_id")
        suffix = ast.unparse(ref_id) if ref_id is not None else str(node.line)
        safe_suffix = re.sub(r"\W", "_", suffix)
        layout_name = f"sprite_layout_{safe_suffix}"
        if layout_name[-1].isdigit() and not layout_name[0].isalpha():
            layout_name = f"_{layout_name}"

    warnings = []
    ground_node = arguments.get("ground")
    if ground_node is None:
        return f"/// TODO: Sprite layout {layout_name} has no ground sprite"
    ground = _render_layout_part(
        "ground",
        ground_node,
        feature,
        node,
        all_nodes,
        warnings,
    )
    if ground is None:
        return "\n".join(f"/// TODO: {warning}" for warning in warnings)

    parts = [ground]
    if node.kind == "BasicSpriteLayout":
        building_node = arguments.get("building")
        if (
            building_node is not None
            and not (
                isinstance(building_node, ast.Constant)
                and building_node.value is None
            )
            and not _is_empty_basic_building(building_node)
        ):
            building = _render_layout_part(
                "building",
                building_node,
                feature,
                node,
                all_nodes,
                warnings,
            )
            if building is not None:
                parts.append(building)
    else:
        buildings_node = arguments.get("buildings")
        if isinstance(buildings_node, (ast.List, ast.Tuple)):
            for building_node in buildings_node.elts:
                fields = _layout_fields(building_node)
                if fields is None:
                    warnings.append(
                        f"Cannot decode extended building sprite (line {node.line})"
                    )
                    continue
                part_kind = (
                    "childsprite" if "pixel_offset" in fields else "building"
                )
                building = _render_layout_part(
                    part_kind,
                    building_node,
                    feature,
                    node,
                    all_nodes,
                    warnings,
                )
                if building is not None:
                    parts.append(building)
        elif buildings_node is not None:
            warnings.append(
                f"Cannot decode extended building sprites (line {node.line})"
            )

    supported_arguments = {
        "feature",
        "ref_id",
        "ground",
        "building",
        "buildings",
    }
    warnings.extend(
        f"Unsupported {node.kind} option {name!r} (line {node.line})"
        for name in arguments
        if name not in supported_arguments
    )
    lines = [f"spritelayout {layout_name} {{"]
    for part in parts:
        lines.extend(part)
    lines.append("}")
    return _mark_generator_comments(
        "\n".join(
            [*(f"/// TODO: {warning}" for warning in warnings), *lines]
        )
    )


def generate_replace_old_sprites(node: Node, all_nodes: list[Node]) -> str:
    sets = get_arguments(node).get("sets")
    if not isinstance(sets, (list, tuple)) or not sets:
        return "/// TODO: ReplaceOldSprites has no decodable sprite sets"

    valid_sets = []
    lines = ["/// NFO Action A sprite replacements."]
    for entry in sets:
        if (
            not isinstance(entry, (list, tuple))
            or len(entry) != 2
            or any(not isinstance(value, int) or isinstance(value, bool) for value in entry)
            or entry[0] <= 0
            or entry[1] < 0
        ):
            lines.append(f"/// TODO: Invalid Action A sprite set {entry!r}")
            continue
        first_sprite, count = entry
        valid_sets.append((first_sprite, count))

    if not valid_sets:
        return "\n".join(lines)

    helpers = _sprite_helpers(node, all_nodes)
    image_paths = _image_file_paths(all_nodes)
    zoom_groups: dict[tuple[str | None, str], list[FileSpriteInfo]] = {}
    for helper in helpers:
        if helper.kind != "FileSprite":
            continue
        sprite, warnings = _file_sprite_info(helper, image_paths)
        for warning in warnings:
            lines.append(f"/// TODO: {warning}")
        if sprite is None:
            continue
        zoom_groups.setdefault((sprite.zoom, sprite.bit_depth), []).append(sprite)

    expected_count = sum(count for _, count in valid_sets)
    base_key = (None, "BIT_DEPTH_8BPP")
    zoom_groups.setdefault(base_key, [])
    for (zoom, bit_depth), sprites in zoom_groups.items():
        if len(sprites) != expected_count:
            zoom_label = zoom or "ZOOM_NORMAL"
            lines.append(
                f"/// TODO: Action A declares {expected_count} sprites per "
                f"zoom/depth, but {len(sprites)} FileSprite entries were found "
                f"for {zoom_label}/{bit_depth}."
            )

    base_sprites = zoom_groups.get(base_key, [])
    complete_base_sets = set()
    sprite_offset = 0
    for set_index, (first_sprite, count) in enumerate(valid_sets):
        sprite_set = list(base_sprites[sprite_offset:sprite_offset + count])
        sprite_offset += count
        if len(sprite_set) < count:
            lines.append(
                f"/// TODO: Action A set starting at {first_sprite} is missing "
                f"{count - len(sprite_set)} normal 8bpp FileSprite entries; "
                "missing replacements were omitted."
            )
        if _generate_old_sprite_set(
            f"old_sprites_{node.line}_{set_index}",
            first_sprite,
            sprite_set,
            None,
            "BIT_DEPTH_8BPP",
            lines,
        ) and len(sprite_set) == count:
            complete_base_sets.add(set_index)

    for (zoom, bit_depth), sprites in zoom_groups.items():
        if (zoom, bit_depth) == base_key:
            continue
        sprite_offset = 0
        for set_index, (_, count) in enumerate(valid_sets):
            sprite_set = list(sprites[sprite_offset:sprite_offset + count])
            sprite_offset += count
            if len(sprite_set) != count:
                lines.append(
                    f"/// TODO: Skipping incomplete alternative sprite set "
                    f"{set_index} for {zoom or 'ZOOM_NORMAL'}/{bit_depth}."
                )
                continue
            if set_index not in complete_base_sets:
                lines.append(
                    f"/// TODO: Cannot attach alternative sprites for set "
                    f"{set_index} without a complete normal 8bpp replacement."
                )
                continue
            _generate_old_sprite_set(
                f"old_sprites_{node.line}_{set_index}",
                valid_sets[set_index][0],
                sprite_set,
                zoom,
                bit_depth,
                lines,
            )

    return _mark_generator_comments("\n".join(lines))


def _sprite_helper_is_consumed(node: Node, all_nodes: list[Node]) -> bool:
    for candidate in all_nodes:
        if (
            candidate.kind not in {"Action1", "ReplaceOldSprites"}
            or candidate.line >= node.line
        ):
            continue
        if candidate.kind == "Action1":
            if _action1_counts(candidate) is None:
                continue
        helpers = _sprite_helpers(candidate, all_nodes)
        if any(helper is node for helper in helpers):
            return True
    return False


def generate_stub(node: Node) -> str:
    label = node.name or node.kind
    return _mark_generator_comments(
        f"// TODO: {node.kind} (line {node.line})"
        + (f", source name: {label}" if node.name else "")
        + "\n// Recognized construct is not supported by the generator yet."
    )


def _node_switch_ref_id(node: Node) -> int | None:
    if node.kind != "Switch":
        return None
    for keyword in node.call.keywords:
        if keyword.arg == "ref_id":
            return _ast_integer(keyword.value)
    return None


def _action3_target(
    value: ast.AST,
    nodes_by_name: dict[str, Node],
    switches_by_ref_id: dict[int, list[str]],
) -> str:
    if isinstance(value, ast.Name):
        target_node = nodes_by_name.get(value.id)
        if target_node is not None and target_node.kind == "Switch":
            return f"{value.id};"
        return f"// TODO: Unresolved Action2 switch reference {value.id!r}"

    if isinstance(value, ast.Call) and isinstance(value.func, ast.Name):
        if value.func.id == "CB" and len(value.args) == 1:
            return f"return {ast.unparse(value.args[0])};"
        if value.func.id == "Ref" and len(value.args) == 1:
            reference_id = _ast_integer(value.args[0])
            matching_switches = (
                switches_by_ref_id.get(reference_id, [])
                if reference_id is not None
                else []
            )
            if len(matching_switches) == 1:
                return f"{matching_switches[0]};"
            return (
                f"// TODO: Cannot resolve Action2 Ref({ast.unparse(value.args[0])}) "
                "to a unique switch"
            )
        return f"// TODO: Unsupported Action3 target {ast.unparse(value)}"

    if isinstance(value, ast.Constant) and isinstance(value.value, int):
        return f"return {value.value};"
    return f"// TODO: Unsupported Action3 target {ast.unparse(value)}"


def _is_current_callback_expression(code: object) -> bool:
    if not isinstance(code, str):
        return False
    try:
        expression = ast.parse(code, mode="eval").body
    except SyntaxError:
        return False

    def is_callback_name(node: ast.AST) -> bool:
        return isinstance(node, ast.Name) and node.id in {
            "current_callback",
            "current_callback_byte",
        }

    if is_callback_name(expression):
        return True
    if (
        isinstance(expression, ast.Call)
        and isinstance(expression.func, ast.Name)
        and expression.func.id == "getbits"
        and len(expression.args) == 3
        and is_callback_name(expression.args[0])
        and _ast_integer(expression.args[1]) == 0
        and _ast_integer(expression.args[2]) == 8
    ):
        return True
    if (
        isinstance(expression, ast.Call)
        and isinstance(expression.func, ast.Name)
        and expression.func.id == "var"
        and len(expression.args) == 1
        and _ast_integer(expression.args[0]) == 0x0C
        and all(
            (
                keyword.arg == "shift"
                and _ast_integer(keyword.value) == 0
            )
            or (
                keyword.arg == "and"
                and _ast_integer(keyword.value) in {0xFF, 0xFFFF}
            )
            for keyword in expression.keywords
        )
    ):
        return True
    return False


def _action3_dispatcher(
    action3: Node,
    feature: str,
    nodes_by_name: dict[str, Node],
) -> tuple[str, list[tuple[ast.AST, ast.AST]], ast.AST | None] | None:
    default_node = next(
        (keyword.value for keyword in action3.call.keywords if keyword.arg == "default"),
        None,
    )
    if not isinstance(default_node, ast.Name):
        return None
    dispatcher = nodes_by_name.get(default_node.id)
    if dispatcher is None or dispatcher.kind != "Switch":
        return None
    dispatcher_args = get_arguments(dispatcher)
    if (
        _feature(dispatcher_args.get("feature", "UNKNOWN")) != feature
        or not _is_current_callback_expression(dispatcher_args.get("code"))
    ):
        return None

    ranges_node = next(
        (keyword.value for keyword in dispatcher.call.keywords if keyword.arg == "ranges"),
        None,
    )
    if not isinstance(ranges_node, ast.Dict):
        return default_node.id, [], next(
            (
                keyword.value
                for keyword in dispatcher.call.keywords
                if keyword.arg == "default"
            ),
            None,
        )

    ranges = []
    for key_node, value_node in zip(ranges_node.keys, ranges_node.values):
        if key_node is not None:
            ranges.append((key_node, value_node))
    dispatcher_default = next(
        (
            keyword.value
            for keyword in dispatcher.call.keywords
            if keyword.arg == "default"
        ),
        None,
    )
    return default_node.id, ranges, dispatcher_default


def _generate_feature_action3(
    node: Node,
    args: dict[str, object],
    feature: str,
    dispatcher: tuple[
        str,
        list[tuple[ast.AST, ast.AST]],
        ast.AST | None,
    ]
    | None,
    callback_names: dict[int, str | None],
    nodes_by_name: dict[str, Node],
    switches_by_ref_id: dict[int, list[str]],
    declared_items: set[tuple[str, str]] | None = None,
) -> str:
    ids = args.get("ids", [])
    if not isinstance(ids, (list, tuple)) or not ids:
        return f"/// TODO: {feature} Action3 has no decodable IDs"

    default_node = next(
        (keyword.value for keyword in node.call.keywords if keyword.arg == "default"),
        None,
    )
    default_target = (
        _action3_target(default_node, nodes_by_name, switches_by_ref_id)
        if default_node is not None
        else f"// TODO: {feature} Action3 has no default target"
    )
    lines = []
    for item_id in ids:
        if not isinstance(item_id, int) or isinstance(item_id, bool):
            lines.append(f"// TODO: Cannot decode {feature} item ID {item_id!r}")
            continue

        item_name = (
            f"industry_tile_{item_id}"
            if feature == "FEAT_INDUSTRYTILES"
            else f"item_{item_id}"
        )
        lines.extend(
            [
                _format_item_header(feature, item_name, item_id, declared_items),
                "    graphics {",
            ]
        )
        if args.get("wagon_override") is True:
            lines.append(f"        // TODO: {feature} wagon overrides are unsupported")
        if args.get("maps") not in ({}, None):
            lines.append(f"        // TODO: {feature} Action3 maps are unsupported")

        if dispatcher is None:
            if default_target.startswith("// TODO:"):
                lines.append(f"        {default_target}")
            else:
                lines.append(f"        default: {default_target}")
        else:
            dispatcher_name, callback_ranges, dispatcher_default = dispatcher
            lines.append(
                f"        // Callback entries expanded from Action2 dispatcher "
                f"{dispatcher_name}."
            )
            for key_node, target_node in callback_ranges:
                callback_id = _ast_integer(key_node)
                if callback_id is None:
                    lines.append(
                        "        // TODO: Unsupported callback range "
                        f"{ast.unparse(key_node)}"
                    )
                    continue
                callback_name = callback_names.get(callback_id)
                if callback_name is None:
                    lines.append(
                        f"        // TODO: No unique NML callback name for "
                        f"{feature} callback ID 0x{callback_id:X}"
                    )
                    continue
                callback_target = _action3_target(
                    target_node,
                    nodes_by_name,
                    switches_by_ref_id,
                )
                lines.append(f"        {callback_name}: {callback_target}")
            if dispatcher_default is not None:
                item_default = _action3_target(
                    dispatcher_default,
                    nodes_by_name,
                    switches_by_ref_id,
                )
                lines.append(f"        default: {item_default}")

        lines.extend(["    }", "}"])
    return _mark_generator_comments("\n".join(lines))


def generate_action3(
    node: Node,
    all_nodes: list[Node],
    declared_items: set[tuple[str, str]] | None = None,
) -> str:
    nodes_by_name = {
        candidate.name: candidate
        for candidate in all_nodes
        if candidate.name is not None
    }
    switches_by_ref_id: dict[int, list[str]] = {}
    for candidate in all_nodes:
        reference_id = _node_switch_ref_id(candidate)
        if reference_id is not None and candidate.name is not None:
            switches_by_ref_id.setdefault(reference_id, []).append(candidate.name)

    feature_node = next(
        (keyword.value for keyword in node.call.keywords if keyword.arg == "feature"),
        None,
    )
    if feature_node is None:
        return generate_stub(node)

    args = get_arguments(node)
    feature = _feature(args.get("feature", "UNKNOWN"))
    if feature == "FEAT_INDUSTRYTILES":
        dispatcher = _action3_dispatcher(
            node,
            feature,
            nodes_by_name,
        )
        return _generate_feature_action3(
            node,
            args,
            feature,
            dispatcher,
            ACTION3_CALLBACK_NAMES.get(feature, {}),
            nodes_by_name,
            switches_by_ref_id,
            declared_items,
        )
    if feature not in ACTION3_FEATURE_NAMES.values():
        return generate_stub(node)

    callback_names = ACTION3_CALLBACK_NAMES.get(feature, {})
    # Cargo-mapped feature graphics need their own Action3 mapping path.
    if feature != "FEAT_INDUSTRIES" and not callback_names:
        return generate_stub(node)

    dispatcher = _action3_dispatcher(
        node,
        feature,
        nodes_by_name,
    )
    if feature != "FEAT_INDUSTRIES":
        return _generate_feature_action3(
            node,
            args,
            feature,
            dispatcher,
            callback_names,
            nodes_by_name,
            switches_by_ref_id,
            declared_items,
        )
    ids = args.get("ids", [])
    if not isinstance(ids, (list, tuple)) or not ids:
        return "/// TODO: Industry Action3 has no decodable IDs"
    lines = []
    if dispatcher is not None:
        dispatcher_name, callback_ranges, dispatcher_default = dispatcher

    for industry_id in ids:
        if not isinstance(industry_id, int) or isinstance(industry_id, bool):
            lines.append(f"// TODO: Cannot decode industry ID {industry_id!r}")
            continue

        lines.extend(
            [
                "// This item maps callback bindings from the original Action3.",
                _format_item_header(
                    "FEAT_INDUSTRIES",
                    f"industry_{industry_id}",
                    industry_id,
                    declared_items,
                ),
                "    graphics {",
            ]
        )
        if args.get("wagon_override") is True:
            lines.append("        // TODO: Industry wagon overrides are unsupported")
        if args.get("maps") not in ({}, None):
            lines.append("        // TODO: Industry Action3 maps are unsupported")

        if dispatcher is not None:
            lines.append(
                f"        // Callback entries expanded from Action2 dispatcher "
                f"{dispatcher_name}."
            )
            for key_node, target_node in callback_ranges:
                callback_id = _ast_integer(key_node)
                if callback_id is None:
                    lines.append(
                        "        // TODO: Unsupported callback range "
                        f"{ast.unparse(key_node)}"
                    )
                    continue
                callback_name = INDUSTRY_CALLBACK_NAMES.get(callback_id)
                if callback_name is None:
                    lines.append(
                        f"        // TODO: No unique NML callback name for "
                        f"industry callback ID 0x{callback_id:X}"
                    )
                    continue
                target = _action3_target(
                    target_node,
                    nodes_by_name,
                    switches_by_ref_id,
                )
                lines.append(f"        {callback_name}: {target}")

            if dispatcher_default is not None:
                default_target = _action3_target(
                    dispatcher_default,
                    nodes_by_name,
                    switches_by_ref_id,
                )
                lines.append(f"        default: {default_target}")
        else:
            lines.append(
                "        // TODO: Cannot resolve the Action3 callback dispatcher"
            )
        lines.extend(["    }", "}"])

    return _mark_generator_comments("\n".join(lines))


def generate_industry_production_callback(node: Node) -> str:
    args = get_arguments(node)
    version = args.get("version")
    callback_name = node.name or f"industry_production_callback_{node.line}"
    inputs = args.get("inputs", [])
    outputs = args.get("outputs", [])
    do_again = args.get("do_again", 0)

    lines = [
        f"// IndustryProductionCallback version {version}",
    ]

    if version == 0:
        if (
            isinstance(inputs, (tuple, list))
            and isinstance(outputs, (tuple, list))
            and all(value == 0 for value in inputs)
            and all(value == 0 for value in outputs)
            and do_again == 0
        ):
            lines.append(f"produce({callback_name}, [], [])")
        else:
            lines.append(
                f"// TODO: Version 0 fixed-cargo production callback "
                f"requires cargo labels; inputs={inputs!r}, "
                f"outputs={outputs!r}, do_again={do_again!r}"
            )
        return _mark_generator_comments("\n".join(lines))

    if version == 1:
        consume_pairs = []
        if isinstance(inputs, (tuple, list)):
            for index, register in enumerate(inputs[:3], start=1):
                if isinstance(register, int) and not isinstance(register, bool):
                    consume_pairs.append(
                        f"CARGO_INPUT_{index}: LOAD_TEMP(0x{register:X});"
                    )

        produce_pairs = []
        if isinstance(outputs, (tuple, list)):
            for index, register in enumerate(outputs[:2], start=1):
                if isinstance(register, int) and not isinstance(register, bool):
                    produce_pairs.append(
                        f"CARGO_OUTPUT_{index}: LOAD_TEMP(0x{register:X});"
                    )

        lines.append(
            "// Version 1: input register numbers define consumed cargo amounts;"
        )
        lines.append(
            "// output register numbers define produced cargo amounts."
        )
        lines.append(
            "// TODO: Replace CARGO_INPUT_* and CARGO_OUTPUT_* placeholders "
            "with cargo labels from the industry's cargo_types property."
        )
        lines.append(f"produce({callback_name},")
        lines.append(
            "    [" + " ".join(consume_pairs) + "],"
            if consume_pairs
            else "    [],"
        )
        lines.append(
            "    [" + " ".join(produce_pairs) + "]"
            if produce_pairs
            else "    []"
        )
        if isinstance(do_again, int) and not isinstance(do_again, bool):
            lines.append(f"    , LOAD_TEMP(0x{do_again:X}))")
        else:
            lines.append(")")
        return _mark_generator_comments("\n".join(lines))

    if version == 2:
        consume_pairs = []
        if isinstance(inputs, (tuple, list)):
            for item in inputs:
                if isinstance(item, (tuple, list)) and len(item) == 2:
                    cargo_id, register = item
                    if isinstance(cargo_id, int) and isinstance(register, int):
                        consume_pairs.append(
                            f"CARGO_0x{cargo_id:02X}: LOAD_TEMP({register});"
                        )
        produce_pairs = []
        if isinstance(outputs, (tuple, list)):
            for item in outputs:
                if isinstance(item, (tuple, list)) and len(item) == 2:
                    cargo_id, register = item
                    if isinstance(cargo_id, int) and isinstance(register, int):
                        produce_pairs.append(
                            f"CARGO_0x{cargo_id:02X}: LOAD_TEMP({register});"
                        )

        if consume_pairs or produce_pairs:
            lines.append(f"// TODO: Replace CARGO_0xXX placeholders with cargo labels.")
            lines.append(f"produce({callback_name},")
            lines.append("    [" + " ".join(consume_pairs) + "],")
            lines.append("    [" + " ".join(produce_pairs) + "]")
            if isinstance(do_again, int):
                lines.append(f"    , LOAD_TEMP({do_again}))")
            else:
                lines.append(")")
        else:
            lines.append(
                "// TODO: Cannot decode version 2 cargo/register pairs "
                f"inputs={inputs!r}, outputs={outputs!r}"
            )
        return _mark_generator_comments("\n".join(lines))

    lines.append(f"// TODO: Unsupported production callback version {version!r}")
    return _mark_generator_comments("\n".join(lines))


def _collect_switch_callback_contexts(
    all_nodes: list[Node],
) -> dict[str, dict[str, str]]:
    nodes_by_name = {
        candidate.name: candidate
        for candidate in all_nodes
        if candidate.name is not None
    }
    contexts_by_switch: dict[str, list[dict[str, str] | None]] = {}

    def walk_switches(root_name: str, context: dict[str, str] | None) -> None:
        stack = [root_name]
        visited: set[str] = set()
        while stack:
            current_name = stack.pop()
            if current_name in visited:
                continue
            visited.add(current_name)
            candidate = nodes_by_name.get(current_name)
            if candidate is None or candidate.kind != "Switch":
                continue
            contexts_by_switch.setdefault(current_name, []).append(context)
            for keyword in candidate.call.keywords:
                if keyword.arg == "default" and isinstance(
                    keyword.value, ast.Name
                ):
                    stack.append(keyword.value.id)
                elif keyword.arg == "ranges" and isinstance(
                    keyword.value, ast.Dict
                ):
                    for value_node in keyword.value.values:
                        if isinstance(value_node, ast.Name):
                            stack.append(value_node.id)

    for node in all_nodes:
        if node.kind != "Action3":
            continue
        args = get_arguments(node)
        feature = _feature(args.get("feature", "UNKNOWN"))
        dispatcher = _action3_dispatcher(node, feature, nodes_by_name)
        if dispatcher is None:
            continue
        _, callback_ranges, dispatcher_default = dispatcher
        if isinstance(dispatcher_default, ast.Name):
            walk_switches(dispatcher_default.id, None)
        for key_node, target_node in callback_ranges:
            if not isinstance(target_node, ast.Name):
                continue
            bounds = _switch_range_bounds(key_node)
            if bounds is None:
                walk_switches(target_node.id, None)
                continue
            low, high = bounds
            if high - low > 16:
                walk_switches(target_node.id, None)
                continue
            contexts = [
                CALLBACK_VARIABLE_CONSTANT_CONTEXTS.get((feature, cb_id))
                for cb_id in range(low, high + 1)
            ]
            if (
                contexts
                and contexts[0] is not None
                and all(ctx == contexts[0] for ctx in contexts)
            ):
                walk_switches(target_node.id, contexts[0])
            else:
                walk_switches(target_node.id, None)

    resolved: dict[str, dict[str, str]] = {}
    for switch_name, context_list in contexts_by_switch.items():
        first = context_list[0]
        if first is not None and all(ctx == first for ctx in context_list):
            resolved[switch_name] = first
    return resolved


def generate_node(
    node: Node,
    all_nodes: list[Node] | None = None,
    switch_callback_contexts: dict[str, dict[str, str]] | None = None,
    declared_items: set[tuple[str, str]] | None = None,
) -> str:
    context_nodes = all_nodes or [node]
    if node.kind == "Comment":
        return generate_comment(node)
    if node.kind == "Define":
        item_set = (
            declared_items
            if declared_items is not None
            else (_prior_declared_items(node, all_nodes) if all_nodes is not None else None)
        )
        return generate_define(node, item_set)
    if node.kind == "IndustryProductionCallback":
        return generate_industry_production_callback(node)
    if node.kind == "Switch":
        if switch_callback_contexts is None and any(
            candidate.kind == "Action3" for candidate in context_nodes
        ):
            switch_callback_contexts = _collect_switch_callback_contexts(
                context_nodes
            )
        callback_contexts = (
            switch_callback_contexts.get(node.name)
            if switch_callback_contexts and node.name
            else None
        )
        return generate_switch(node, callback_contexts)
    if node.kind == "Action3":
        item_set = (
            declared_items
            if declared_items is not None
            else (_prior_declared_items(node, all_nodes) if all_nodes is not None else None)
        )
        return generate_action3(node, context_nodes, item_set)
    if node.kind == "Action1":
        return generate_action1(node, context_nodes)
    if node.kind in {"BasicSpriteLayout", "ExtendedSpriteLayout"}:
        return generate_sprite_layout(node, context_nodes)
    if node.kind == "ReplaceOldSprites":
        return generate_replace_old_sprites(node, context_nodes)
    if node.kind in {"ImageFile", "FileSprite"}:
        if _sprite_helper_is_consumed(node, context_nodes):
            return ""
        return _mark_generator_comments(
            f"/// TODO: {node.kind} is not associated with a supported sprite block"
        )
    if node.kind in STUB_KINDS:
        return generate_stub(node)
    return f"/// TODO: No generator for {node.kind} (line {node.line})"
