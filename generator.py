import ast

from .parser import Node, get_arguments, get_positional


FEATURE_NAMES = {
    "INDUSTRY_TILE": "FEAT_INDUSTRYTILES",
}

# Direct one-to-one mappings only. Anything ambiguous is deliberately TODO.
DEFINE_PROPERTY_MAP = {
    "substitute_type": "substitute",
    "land_shape_flags": "land_shape_flags",
    "cb_flags": "callback_flags",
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
                    if key == "land_shape_flags"
                    else None
                )
                if value is None:
                    value = ast.unparse(value_node)
            properties.append((str(key), value))
        return properties
    if isinstance(fallback, dict):
        return list(fallback.items())
    return None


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


def _format_land_shape_flags(value: object) -> tuple[str, str | None]:
    if not isinstance(value, int) or isinstance(value, bool) or value < 0:
        return str(value), None

    parts = [name for mask, name in LAND_SHAPE_FLAGS if value & mask]
    known_mask = sum(mask for mask, _ in LAND_SHAPE_FLAGS)
    unknown_bits = value & ~known_mask
    if unknown_bits:
        parts.append(f"0x{unknown_bits:X}")
    if not parts:
        return "0", None

    todo = (
        f"// TODO: Unmapped land_shape_flags bits: 0x{unknown_bits:X}"
        if unknown_bits
        else None
    )
    return " | ".join(parts), todo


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

    for source_name, value in props:
        target_name = DEFINE_PROPERTY_MAP.get(source_name)
        if target_name is None:
            lines.append(
                f"        // TODO: Unsupported property {source_name!r}: {value!r}"
            )
            continue
        if feature == "FEAT_INDUSTRYTILES" and source_name == "land_shape_flags":
            formatted_value, todo = _format_land_shape_flags(value)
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
