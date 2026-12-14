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


def generate_define(node: Node) -> str:
    args = get_arguments(node)
    feature = _feature(args.get("feature", "UNKNOWN"))
    item_id = args.get("id", "UNKNOWN")
    props = args.get("props", {})

    if not isinstance(props, dict):
        return (
            f"// TODO: Define z nierozpoznanym formatem props (linia {node.line})\\n"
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

    unsupported = []
    for source_name, value in props.items():
        target_name = DEFINE_PROPERTY_MAP.get(source_name)
        if target_name is None:
            unsupported.append((source_name, value))
            continue
        lines.append(f"        {target_name}: {value};")

    lines.extend(["    }", "}"])

    if unsupported:
        lines.append("// TODO: Właściwości wymagające osobnego mapowania:")
        for key, value in unsupported:
            lines.append(f"//   {key} = {value!r}")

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
