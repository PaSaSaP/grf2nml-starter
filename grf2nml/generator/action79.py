"""Handling of Action 7/9 (If) and Action 10 (Label) in the GRF → NML converter.

Each If (Action 7/9) is rendered as a single independent NML block:

    if (condition) { /* skip=N ... */ }

The block does not reconstruct GRF control flow or skip ranges.  Each If is
processed independently; neighbouring Ifs are not merged or nested.

Each Label (Action 10) is rendered as a comment at its original stream
position:

    /// Label N: "text"

Action 7 (is_static=False) and Action 9 (is_static=True) are distinguished by
the is_static flag; the flag is never inferred from other parameters.

Documentation references:
- external_doc/GRFSpecs/Action7.txt - Action 7 & 9: conditional skip / jump
- external_doc/GRFSpecs/Action9.txt - redirect of Action7
- external_doc/GRFSpecs/Action10.txt - Action 10: GOTO labels
"""

from ..parser import Node, get_arguments, get_positional
from .comments import generate_stub
from .data.global_constants import constant_numbers as _ALL_CONSTANT_NUMBERS
from .global_variables import resolve_global_var


CONDITION_OPERATORS = {
    0x00: "hasbit",      # Test for bit given by value being set
    0x01: "!hasbit",     # Test for bit given by value being clear
    0x02: "==",          # Parameter is equal to value
    0x03: "!=",          # Parameter is not equal to value
    0x04: "<",            # Parameter is less than value
    0x05: ">",            # Parameter is greater than value
}

# Variable ID for openttd_version (0xA1 = 161)
OPENTTD_VERSION_VAR = 161

# Variable ID for GRF parameters / GRFIDs (0x58 = 88)
GRFID_VAR = 88

# In static (Action 9) conditions, variable 0 refers to the loading_stage
# global variable (0x84) rather than GRF parameter 0.
STATIC_LOADING_STAGE_VAR = 0x84

# Condition type for "greater than"
CONDITION_GREATER_THAN = 0x05

# Stable release flag value in the rS byte of openttd_version encoding.
_OPENTTD_STABLE_FLAG = 8


def _decode_openttd_version(value: int) -> dict[str, int] | None:
    """Decode an openttd_version integer into its component fields.

    The variable A1 (0xA1) stores the OpenTTD version as MmrSbbbb, encoded
    in little-endian as bb bb rS Mm.  When read as a 32-bit integer:

        value = (Mm << 24) | (rS << 16) | bbbb

    Where:
    - Mm byte: M (major) in high nibble, m (minor) in low nibble
    - rS byte: r (revision) in high nibble, S (stable flag: 8 = release) in low nibble
    - bbbb: 16-bit build value

    Returns a dict with major, minor, revision, stable, build, or None if
    the value cannot be decoded.
    """
    if not isinstance(value, int) or isinstance(value, bool):
        return None
    if not 0 <= value <= 0xFFFFFFFF:
        return None

    mm = (value >> 24) & 0xFF
    rs = (value >> 16) & 0xFF
    bbbb = value & 0xFFFF

    return {
        "major": mm >> 4,
        "minor": mm & 0x0F,
        "revision": rs >> 4,
        "stable": rs & 0x0F,
        "build": bbbb,
    }


def _format_openttd_version_comparison(
    var_name: str, value: int, op: str
) -> str | None:
    """Try to format an openttd_version comparison using version_openttd().

    Returns the full NML comparison expression, or None if the value cannot
    be converted to a version_openttd() call.

    Conversion rules:
    - Stable release (S==8, build==0): keep operator, use version_openttd()
    - Just before stable release (S!=8, build==0xFFFF):
        * '>' becomes '>= version_openttd()' (operator changes)
        * '<' stays '< version_openttd()'
        * '>=' and '<=' not convertible
    """
    decoded = _decode_openttd_version(value)
    if decoded is None:
        return None

    major = decoded["major"]
    minor = decoded["minor"]
    revision = decoded["revision"]
    stable = decoded["stable"]
    build = decoded["build"]

    version_expr = f"version_openttd({major}, {minor}, {revision})"

    # Case 1: Stable release (S==8, build==0) — direct equivalent.
    if stable == _OPENTTD_STABLE_FLAG and build == 0:
        return f"({var_name} {op} {version_expr})"

    # Case 2: Just before a stable release (S!=8, build==0xFFFF).
    # The next integer value is the stable release, so '>' becomes '>='.
    if stable != _OPENTTD_STABLE_FLAG and build == 0xFFFF:
        if op == ">":
            return f"({var_name} >= {version_expr})"
        if op == "<":
            return f"({var_name} < {version_expr})"
        # '>=' and '<=' are not convertible without changing semantics.
        return None

    return None


# ---------------------------------------------------------------------------
# Symbolic constant mapping for numeric comparison values
# ---------------------------------------------------------------------------

# Variable names that have documented symbolic constants, together with the
# constant names that apply to each variable.  Built from the comment blocks
# in the bundled global_constants table (e.g. "# loading stages", "# climates").
# Names are listed in priority order: when several names map to the same value
# within a variable, the first name in the list wins.  The order reflects
# documentation recommendation (current/non-deprecated name first, then
# canonical/short name, then aliases).
_VARIABLE_CONSTANT_PRIORITY: dict[str, list[str]] = {
    "climate": [
        "CLIMATE_TEMPERATE", "CLIMATE_ARCTIC", "CLIMATE_TROPIC",
        "CLIMATE_TOYLAND",
    ],
    "loading_stage": [
        "LOADING_STAGE_INITIALIZE", "LOADING_STAGE_RESERVE",
        "LOADING_STAGE_ACTIVATE", "LOADING_STAGE_TEST",
    ],
    "game_mode": [
        "GAMEMODE_MENU", "GAMEMODE_GAME", "GAMEMODE_EDITOR",
    ],
    "difficulty_level": [
        "DIFFICULTY_EASY", "DIFFICULTY_MEDIUM",
        "DIFFICULTY_HARD", "DIFFICULTY_CUSTOM",
    ],
    "traffic_side": [
        "TRAFFIC_SIDE_LEFT", "TRAFFIC_SIDE_RIGHT",
    ],
    "current_palette": [
        "PALETTE_DEFAULT", "PALETTE_DOS",
        "PALETTE_WIN", "PALETTE_LEGACY",
    ],
    "display_options": [
        "DISPLAY_TOWN_NAMES", "DISPLAY_STATION_NAMES",
        "DISPLAY_SIGNS", "DISPLAY_ANIMATION", "DISPLAY_FULL_DETAIL",
    ],
    "ttd_platform": [
        "PLATFORM_TTDPATCH", "PLATFORM_OPENTTD",
    ],
}


def _build_variable_constants() -> dict[str, dict[int, str]]:
    """Build variable → {value: constant_name} from global_constants.py.

    Every value with at least one matching constant is included.  When several
    names map to the same value within a variable, the first name in the
    variable's priority list wins, so the choice is deterministic and
    explicitly recorded.
    """
    result: dict[str, dict[int, str]] = {}
    for var_name, priority_names in _VARIABLE_CONSTANT_PRIORITY.items():
        priority = {name: idx for idx, name in enumerate(priority_names)}
        val_to_names: dict[int, list[str]] = {}
        for name in priority_names:
            if name in _ALL_CONSTANT_NUMBERS:
                val = _ALL_CONSTANT_NUMBERS[name]
                if isinstance(val, int) and not isinstance(val, bool):
                    val_to_names.setdefault(val, []).append(name)
        value_map: dict[int, str] = {}
        for val, name_list in val_to_names.items():
            # Pick the highest-priority name (earliest in priority list).
            best = min(name_list, key=lambda n: priority.get(n, len(priority)))
            value_map[val] = best
        result[var_name] = value_map
    return result


VARIABLE_CONSTANTS: dict[str, dict[int, str]] = _build_variable_constants()


def _format_value_with_constant(
    var_name: str, value: int, varsize: int = 4, is_static: bool = False
) -> str:
    """Return the symbolic constant name for ``value`` if unambiguous for
    ``var_name``, otherwise the numeric value as a string.

    For static conditions (``is_static``) with a narrow ``varsize`` (< 4), an
    exact match may not exist but the comparison value may still correspond
    to the low ``varsize`` bytes of a constant; the first matching constant
    in priority order is used (e.g. value 1 with one byte resolves to
    LOADING_STAGE_RESERVE).  Exact matches apply regardless of ``is_static``;
    the low-byte fallback is scoped to static conditions so dynamic behaviour
    is unchanged.
    """
    value_map = VARIABLE_CONSTANTS.get(var_name)
    if value_map is not None and value in value_map:
        return value_map[value]
    if is_static and value_map is not None and varsize < 4:
        mask = (1 << (varsize * 8)) - 1
        for const_val, const_name in value_map.items():
            if (const_val & mask) == value:
                return const_name
    return str(value)


# GRFID status condition types (0x06-0x0A).  Mapped by condition type, not by
# a hard-coded variable, so condition type 0x08 is handled for any variable
# the GRF uses it with (including variable 136).
GRFID_CONDITION_TYPES = (0x06, 0x07, 0x08, 0x09, 0x0A)

# Label availability condition types (0x0B-0x12).  The boolean is True when
# the condition skips if the label is *not* available.
LABEL_CONDITIONS = {
    0x0B: ("cargotype_available", True),    # Cargo type is not available
    0x0C: ("cargotype_available", False),   # Cargo type is available
    0x0D: ("railtype_available", True),     # Railtype label is not defined
    0x0E: ("railtype_available", False),    # Railtype label is defined
    0x0F: ("roadtype_available", True),     # Roadtype label is not defined
    0x10: ("roadtype_available", False),    # Roadtype label is defined
    0x11: ("tramtype_available", True),     # Tramtype label is not defined
    0x12: ("tramtype_available", False),    # Tramtype label is defined
}


# ---------------------------------------------------------------------------
# Sprite / label indexing (kept for compatibility)
# ---------------------------------------------------------------------------

def _is_sprite_node(node: Node) -> bool:
    """Return True if ``node`` is a GRF stream instruction with a sprite number.

    ``ImageFile`` is a resource declaration (no sprite number) and ``Comment``
    is not a GRF instruction, so neither counts as a sprite.  ``FileSprite``
    and all other actions count as one sprite each.
    """
    return (
        node.sprite_number is not None
        and not isinstance(node.sprite_number, bool)
        and node.kind not in {"ImageFile", "Comment"}
    )


def build_sprite_index(all_nodes: list[Node]) -> dict[int, int]:
    """Build sprite number → node index mapping."""
    sprite_index: dict[int, int] = {}
    for index, node in enumerate(all_nodes):
        if _is_sprite_node(node):
            sprite_index[node.sprite_number] = index
    return sprite_index


def sorted_sprite_numbers(all_nodes: list[Node]) -> list[int]:
    """Return the sprite numbers present in all_nodes, sorted ascending."""
    return sorted(
        n.sprite_number
        for n in all_nodes
        if _is_sprite_node(n)
    )


def build_label_sprite_map(all_nodes: list[Node]) -> dict[int, int]:
    """Build label number → sprite number mapping for Label nodes.

    Stores the first occurrence of each label number globally.
    """
    label_sprite: dict[int, int] = {}
    for node in all_nodes:
        if node.kind == "Label" and _is_sprite_node(node):
            label_num = _get_label_number(node)
            if (
                isinstance(label_num, int)
                and not isinstance(label_num, bool)
                and label_num not in label_sprite
            ):
                label_sprite[label_num] = node.sprite_number
    return label_sprite


def next_sprite_after(
    sorted_sprites: list[int], sprite: int
) -> int | None:
    """Return the sprite number immediately following ``sprite``."""
    try:
        pos = sorted_sprites.index(sprite)
    except ValueError:
        return None
    if pos + 1 < len(sorted_sprites):
        return sorted_sprites[pos + 1]
    return None


def sprite_n_positions_after(
    sorted_sprites: list[int], sprite: int, n: int
) -> int | None:
    """Return the sprite number ``n`` positions after ``sprite``."""
    try:
        pos = sorted_sprites.index(sprite)
    except ValueError:
        return None
    target = pos + n
    if target < len(sorted_sprites):
        return sorted_sprites[target]
    return None


# ---------------------------------------------------------------------------
# Condition formatting
# ---------------------------------------------------------------------------

def _format_variable_name(variable_id: int) -> str:
    """Resolve GRF variable ID to NML variable name, or hex fallback.

    GRF parameters 0x00-0x7F map to NML ``param[N]``.  Global variables
    (0x80-0xBF) are resolved through the bundled variable table.
    """
    if 0x00 <= variable_id <= 0x7F:
        return f"param[{variable_id}]"
    var_name = resolve_global_var(variable_id, 0, 0xFFFFFFFF, False, None)
    if var_name is not None:
        return var_name
    return f"0x{variable_id:X}"


def _varsize_mask(varsize: int) -> int:
    """Return the bitmask for a GRF variable of ``varsize`` bytes."""
    if varsize == 1:
        return 0xFF
    if varsize == 2:
        return 0xFFFF
    if varsize == 4:
        return 0xFFFFFFFF
    return 0xFFFFFFFF


def _split_grf_value(value: object, size: int):
    """Split a GRF value into a 4-character label and an optional mask."""
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        try:
            raw = value.to_bytes(size, "little")
        except OverflowError:
            return None
    elif isinstance(value, bytes):
        raw = value
    elif isinstance(value, str):
        try:
            raw = value.encode("latin-1")
        except UnicodeEncodeError:
            return None
    else:
        return None

    if len(raw) != size:
        return None
    if size == 4:
        return raw.decode("latin-1"), None
    if size == 8:
        return raw[:4].decode("latin-1"), raw[4:8].decode("latin-1")
    return None


def format_condition(
    variable_id: int,
    varsize: int,
    condition_type: int,
    value: object,
    is_static: bool = False,
) -> str | None:
    """Format an Action 7/9 condition as an NML expression.

    Supports numeric/bit conditions (0x00-0x05), GRFID status conditions
    (0x06-0x0A) and label availability conditions (0x0B-0x12).  Returns None
    when the combination is not supported.

    When ``is_static`` is True, ``variable_id == 0`` refers to the
    ``loading_stage`` variable (0x84) and the comparison value is interpreted
    with ``varsize`` (including low-byte constant matching).  Comparison
    operators are preserved exactly as given by ``condition_type``.
    """
    if not isinstance(variable_id, int) or isinstance(variable_id, bool):
        return None
    if not isinstance(varsize, int) or isinstance(varsize, bool):
        return None
    if not isinstance(condition_type, int) or isinstance(condition_type, bool):
        return None
    if is_static and variable_id == 0:
        variable_id = STATIC_LOADING_STAGE_VAR

    var_name = _format_variable_name(variable_id)

    if condition_type in (0x00, 0x01):
        if not isinstance(value, int) or isinstance(value, bool):
            return None
        var_expr = var_name
        if var_name.startswith("param["):
            mask = _varsize_mask(varsize)
            var_expr = f"({var_name} & 0x{mask:X})"
        hasbit_expr = f"hasbit({var_expr}, {value})"
        return hasbit_expr if condition_type == 0x00 else f"!{hasbit_expr}"

    if condition_type in (0x02, 0x03, 0x04, 0x05):
        if not isinstance(value, int) or isinstance(value, bool):
            return None
        op = CONDITION_OPERATORS.get(condition_type)
        if op is None:
            return None

        # Special handling for openttd_version: convert numeric thresholds
        # to version_openttd() calls where possible.
        if variable_id == OPENTTD_VERSION_VAR:
            result = _format_openttd_version_comparison(var_name, value, op)
            if result is not None:
                return result

        # GRF parameters (0x00-0x7F) are masked to their declared size.
        masked_var = var_name
        if var_name.startswith("param["):
            mask = _varsize_mask(varsize)
            masked_var = f"({var_name} & 0x{mask:X})"
        value_expr = _format_value_with_constant(var_name, value, varsize, is_static)
        return f"({masked_var} {op} {value_expr})"

    if condition_type in GRFID_CONDITION_TYPES:
        split = _split_grf_value(value, varsize)
        if split is None:
            return None
        label, mask = split
        label_arg = f'"{label}"' if mask is None else f'"{label}", "{mask}"'
        current = f"grf_current_status({label_arg})"
        future = f"grf_future_status({label_arg})"
        if condition_type == 0x06:
            return current
        if condition_type == 0x07:
            return f"!{current}"
        if condition_type == 0x08:
            return f"(!{current} && {future})"
        if condition_type == 0x09:
            return f"({current} || {future})"
        return f"(!{current} && !{future})"

    if condition_type in LABEL_CONDITIONS:
        if varsize != 4:
            return None
        split = _split_grf_value(value, 4)
        if split is None:
            return None
        label, _ = split
        function, negate = LABEL_CONDITIONS[condition_type]
        expression = f'{function}("{label}")'
        return f"!{expression}" if negate else expression

    return None


def _strip_outer_parens(expression: str) -> str:
    """Drop one matching pair of enclosing parentheses, if present."""
    if not (expression.startswith("(") and expression.endswith(")")):
        return expression
    depth = 0
    for index, char in enumerate(expression):
        if char == "(":
            depth += 1
        elif char == ")":
            depth -= 1
            if depth == 0 and index != len(expression) - 1:
                return expression
    return expression[1:-1]


def _escape_nml_string(text: str) -> str:
    """Escape ``text`` for embedding inside a double-quoted string."""
    return (
        text.replace("\\", "\\\\")
        .replace('"', '\\"')
        .replace("\n", "\\n")
        .replace("\r", "\\r")
        .replace("\t", "\\t")
    )


def _get_label_number(node: Node) -> int | None:
    """Read the label number from keyword ``label`` or first positional arg.

    Real grf-py output uses positional args like ``Label(224, b'')``, while
    tests may use keyword args like ``Label(label=7)``.  Both must work.
    """
    args = get_arguments(node)
    label = args.get("label")
    if isinstance(label, int) and not isinstance(label, bool):
        return label
    # Fall back to first positional argument.
    try:
        positional = get_positional(node)
        if positional:
            value = positional[0]
            if isinstance(value, int) and not isinstance(value, bool):
                return value
    except Exception:
        pass
    return None


def _get_label_text(node: Node) -> str:
    """Read the Label text from keyword ``comment``/``text`` or second positional arg."""
    args = get_arguments(node)
    for key in ("comment", "text", "label_text"):
        if key in args and args[key] is not None:
            value = args[key]
            if isinstance(value, bytes):
                return value.decode("latin-1", errors="replace")
            return str(value)
    # Fall back to second positional argument.
    try:
        positional = get_positional(node)
        if len(positional) > 1:
            value = positional[1]
            if isinstance(value, bytes):
                return value.decode("latin-1", errors="replace")
            return str(value)
    except Exception:
        pass
    return ""


def _action_label(is_static) -> str:
    """Return a human-readable action label from the ``is_static`` flag.

    ``False`` is Action 7 (dynamic), ``True`` is Action 9 (static).  When the
    flag is absent the action is reported as the combined ``Action 7/9``; the
    type is never inferred from other parameters.
    """
    if is_static is False:
        return "Action 7"
    if is_static is True:
        return "Action 9"
    return "Action 7/9"


def _label_text(node: Node) -> str:
    """Return the original text of a Label, or an empty string."""
    return _get_label_text(node)


def _find_label_positions(all_nodes: list[Node], label_num: int) -> list[int]:
    """Return the indices of all Label nodes with ``label_num``."""
    positions: list[int] = []
    for index, node in enumerate(all_nodes):
        if node.kind != "Label":
            continue
        if _get_label_number(node) == label_num:
            positions.append(index)
    return positions


# ---------------------------------------------------------------------------
# Public generators
# ---------------------------------------------------------------------------

def generate_if_action(
    node: Node,
    all_nodes: list[Node],
    sprite_index: dict[int, int],
    sorted_sprites: list[int],
    label_sprite_map: dict[int, int],
    consumed_sprites: set[int],
    node_sprite: int | None,
    node_index: int | None = None,
    consumed_node_indices: set[int] | None = None,
    switch_callback_contexts=None,
    declared_items=None,
    cargo_labels=None,
    action2_nodes_by_name=None,
    action2_by_ref_id=None,
    size_config=None,
    switch_callback_names=None,
    object_new_names=None,
) -> str:
    """Generate NML for an If node (Action 7/9).

    Each If is rendered as a single independent block:

        if (condition) { /* skip=N ... */ }

    No GRF control flow is reconstructed.  Each If is processed independently.
    ``consumed_sprites`` and ``consumed_node_indices`` are not modified: no
    other node is consumed or skipped by this If.
    """
    args = get_arguments(node)
    variable = args.get("variable", 0)
    varsize = args.get("varsize", 1)
    condition_type = args.get("condition", 0)
    value = args.get("value", 0)
    skip = args.get("skip", 0)
    is_static = args.get("is_static", None)

    if (
        not isinstance(variable, int) or isinstance(variable, bool)
        or not isinstance(varsize, int) or isinstance(varsize, bool)
        or not isinstance(condition_type, int) or isinstance(condition_type, bool)
    ):
        return generate_stub(
            node,
            reason=(
                "Unsupported If parameters: "
                f"variable={variable!r}, varsize={varsize!r}, "
                f"condition={condition_type!r}"
            ),
        )

    condition = format_condition(
        variable, varsize, condition_type, value, bool(is_static)
    )
    if condition is None:
        return generate_stub(
            node,
            reason=(
                f"Unsupported condition type 0x{condition_type:02X} "
                f"(variable {variable}, skip {skip})"
            ),
        )
    condition = _strip_outer_parens(condition)

    _action_label(is_static)  # action type preserved for diagnostics; not inferred

    # Resolve the node's index so we can determine Label position relative to it.
    if node_index is None:
        try:
            node_index = all_nodes.index(node)
        except ValueError:
            node_index = None

    if skip == 0:
        skip_comment = "skip=0"
    elif not isinstance(skip, int) or isinstance(skip, bool) or skip < 0:
        skip_comment = f"skip={skip} sprites"
    else:
        # Determine whether skip refers to a Label and where it sits relative
        # to this If.  The skip value doubles as a label number per the spec.
        label_where = None
        if node_index is not None:
            positions = _find_label_positions(all_nodes, skip)
            if positions:
                if any(pos > node_index for pos in positions):
                    label_where = "below"
                else:
                    label_where = "above"
        if label_where == "below":
            skip_comment = f"skip={skip}, existing label below"
        elif label_where == "above":
            skip_comment = f"skip={skip}, existing label above"
        else:
            skip_comment = f"skip={skip} sprites"

    return f"if ({condition}) {{ /* {skip_comment} */ }}\n"


def generate_label_action(node: Node) -> str:
    """Generate NML for a Label node (Action 10).

    Emitted as a comment at the Label's original stream position:

        /// Label N: "text"

    Every Label is emitted, even when unused by any If.  The label is never
    removed after being used to determine below/above position.
    """
    label = _get_label_number(node)
    if not isinstance(label, int) or isinstance(label, bool):
        return ""
    text = _get_label_text(node)
    return f'/// Label {label}: "{_escape_nml_string(text)}"\n'
