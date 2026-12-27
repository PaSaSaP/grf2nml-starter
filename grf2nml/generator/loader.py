"""Ładowanie tabel zmiennych i stałych z plików w ``external_doc/``.

Funkcje w tym module parsują pliki Pythona z dokumentacją GRF (przy użyciu
``ast`` — nie wykonują kodu) i budują tablice używane przez generator.
Wszystkie ścieżki są wyliczane względem katalogu głównego projektu.
"""

import ast
from pathlib import Path

from .ast_helpers import _ast_integer
from .constants import ACTION3_FEATURE_NAMES

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent


def _load_global_constants() -> tuple[dict[str, int], set[str]]:
    constants_file = PROJECT_ROOT / "external_doc" / "global_constants.py"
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


def _load_action2_variable_tables() -> dict[str, dict[str, dict[str, object]]]:
    variable_file = PROJECT_ROOT / "external_doc" / "action2var_variables.py"
    if not variable_file.is_file():
        return {}

    try:
        tree = ast.parse(
            variable_file.read_text(encoding="utf-8"), filename=str(variable_file)
        )
    except (OSError, SyntaxError):
        return {}

    assignments: dict[str, ast.Dict] = {}
    for statement in tree.body:
        if isinstance(statement, ast.Assign) and len(statement.targets) == 1:
            target = statement.targets[0]
            if isinstance(target, ast.Name) and isinstance(statement.value, ast.Dict):
                assignments[target.id] = statement.value

    def parse_table(
        table_name: str, seen: set[str] | None = None
    ) -> dict[str, dict[str, object]]:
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
            if not isinstance(key_node, ast.Constant) or not isinstance(
                key_node.value, str
            ):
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
                elif entry_key == "param":
                    integer = _ast_integer(entry_value_node)
                    if integer is not None:
                        entry[entry_key] = integer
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
        "FEAT_TOWNS": "varact2vars_towns",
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
        "FEAT_TOWNS": "varact2vars60x_towns",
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


def _load_va2_variable_tables() -> dict[str, dict[str, dict[str, object]]]:
    variable_file = PROJECT_ROOT / "external_doc" / "va2vars.py"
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
                elif entry_key == "param":
                    integer = _ast_integer(entry_value_node)
                    if integer is not None:
                        entry[entry_key] = integer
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
        "FEAT_TOWNS": "NML_VA2_TOWNS",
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


def _load_action3_callback_names() -> dict[str, dict[int, str | None]]:
    callback_file = PROJECT_ROOT / "external_doc" / "action3_callbacks.py"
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


GLOBAL_CONSTANT_NUMBERS, GLOBAL_CONSTANT_NUMERIC_NAMES = _load_global_constants()
ACTION2_VARIABLE_TABLES = _load_action2_variable_tables()
VA2_VARIABLE_TABLES = _load_va2_variable_tables()
ACTION3_CALLBACK_NAMES = _load_action3_callback_names()
INDUSTRY_CALLBACK_NAMES = ACTION3_CALLBACK_NAMES.get("FEAT_INDUSTRIES", {})
