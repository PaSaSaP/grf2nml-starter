import ast

from .parser import Node, get_arguments, get_positional


FEATURE_NAMES = {
    "INDUSTRY_TILE": "FEAT_INDUSTRYTILES",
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
    "BasicSpriteLayout",
    "ExtendedSpriteLayout",
    "Switch",
    "IndustryProductionCallback",
    "ReplaceOldSprites",
    "FileSprite",
    "ImageFile",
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


def _comment_text(value) -> str:
    if isinstance(value, bytes):
        # GRF comments commonly contain a leading control byte before the text.
        text = value.decode("latin-1")
    else:
        text = str(value)

    # Keep readable text; remove control characters used as formatting markers.
    text = "".join(" " if ord(ch) < 32 else ch for ch in text)
    return " ".join(text.split()).strip()


def _feature(value) -> str:
    if isinstance(value, str):
        return FEATURE_NAMES.get(value, value)
    return str(value)


def generate_comment(node: Node) -> str:
    args = get_positional(node)
    if not args:
        return "// TODO: Comment bez treści"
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
                    if key in CARGO_ACCEPTANCE_PROPERTIES and isinstance(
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


def _format_bitmask(
    value: object,
    named_flags: tuple[tuple[int, str], ...] = (),
    field_name: str = "flags",
) -> tuple[str, str | None]:
    if not isinstance(value, int) or isinstance(value, bool) or value < 0:
        return str(value), None

    parts = []
    remaining = value
    for mask, name in named_flags:
        if value & mask:
            parts.append(name)
            remaining &= ~mask
    if remaining:
        parts.append(f"0x{remaining:X}")
    if not parts:
        return "0x0", None

    todo = (
        f"// TODO: Unmapped {field_name} bits: 0x{remaining:X}"
        if remaining
        else None
    )
    return " | ".join(parts), todo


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
    frames = frames_minus_one + 1

    animation_mode = (
        "ANIMATION_LOOPING" if mode == 1 else "ANIMATION_NON_LOOPING"
    )
    warning = (
        f"// WARNING: {frames} animation frames may cause problems "
        "because the count exceeds 253"
        if frames > 253
        else None
    )
    return f"[{animation_mode}, {frames}]", warning


def generate_define(node: Node) -> str:
    args = get_arguments(node)
    feature = _feature(args.get("feature", "UNKNOWN"))
    item_id = args.get("id", "UNKNOWN")
    props = _define_properties(node, args.get("props", {}))

    if props is None:
        return (
            f"// TODO: Cannot parse Define properties (line {node.line})\n"
            f"// {node.source.replace(chr(10), chr(10) + '// ')}"
        )

    # The source name is not an NML identifier. Generate a predictable one.
    if feature == "FEAT_INDUSTRYTILES":
        item_name = f"industry_tile_{item_id}"
    else:
        item_name = f"item_{str(item_id).replace('-', '_')}"

    lines = [
        f"item({feature}, {item_name}, {item_id}) {{",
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
                lines.append(
                    "        // TODO: Legacy callback flags are not emitted; "
                    "handle callbacks in graphics {}."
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
            formatted_value, todo = _format_bitmask(
                value, named_flags, source_name
            )
            if todo is not None:
                lines.append(f"        {todo}")
            value = formatted_value
        lines.append(f"        {target_name}: {value};")

    lines.extend(["    }", "}"])

    return "\n".join(lines)


def generate_stub(node: Node) -> str:
    label = node.name or node.kind
    return (
        f"// TODO: {node.kind} (linia {node.line})"
        + (f", nazwa źródłowa: {label}" if node.name else "")
        + "\n// Konstrukcja rozpoznana, generator jeszcze jej nie obsługuje."
    )


def generate_node(node: Node) -> str:
    if node.kind == "Comment":
        return generate_comment(node)
    if node.kind == "Define":
        return generate_define(node)
    if node.kind in STUB_KINDS:
        return generate_stub(node)
    return f"// TODO: Brak generatora dla {node.kind} (linia {node.line})"
