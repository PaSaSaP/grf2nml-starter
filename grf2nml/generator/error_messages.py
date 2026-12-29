"""Generowanie instrukcji NML error() dla węzłów ErrorMessage (Action 0B)."""

from ..parser import Node, NodeArguments
from .comments import generate_stub, _mark_generator_comments
from .node_args import ErrorMessageArgs

SEVERITY_MAP = {
    0x00: "NOTICE",
    0x01: "WARNING",
    0x02: "ERROR",
    0x03: "FATAL",
}

BUILTIN_MESSAGE_MAP = {
    0x00: "REQUIRES_TTDPATCH",
    0x01: "REQUIRES_DOS_WINDOWS",
    0x02: "USED_WITH",
    0x03: "INVALID_PARAMETER",
    0x04: "MUST_LOAD_BEFORE",
    0x05: "MUST_LOAD_AFTER",
    0x06: "REQUIRES_OPENTTD",
}


def _decode_text_param(value: object) -> str | None:
    """Dekoduje parametr text_param do ciągu znaków dla NML."""
    if value is None or value == "None":
        return None
    if isinstance(value, str):
        return value
    if isinstance(value, bytes):
        return value.decode("latin-1")
    return None


def _escape_comment_text(text: str) -> str:
    """Eskapuje tekst do bezpiecznego umieszczenia w komentarzu NML."""
    text = text.replace("\\", "\\\\")
    text = text.replace('"', '\\"')
    text = text.replace("\n", "\\n")
    text = text.replace("\r", "\\r")
    text = text.replace("\t", "\\t")
    return text


def _escape_nml_string(text: str) -> str:
    """Eskapuje tekst do bezpiecznego umieszczenia w stringu NML."""
    return _escape_comment_text(text)


def build_error_statement(node: Node) -> str:
    """Build the full error() NML statement (comment + call) for an ErrorMessage.

    Single shared formatter: standalone ``generate_error_message`` and the
    version-check idiom inside ``If`` blocks both produce identical output.
    """
    args: ErrorMessageArgs = NodeArguments(node).normalized

    severity = args.get("severity", 0)
    lang = args.get("lang", 0x7F)
    message_id = args.get("message", 0xFF)
    text_param = args.get("text_param")
    # Variant 2: if text_param is None/"None" but message contains raw bytes,
    # use message as the text source (Action 0B: message field holds custom
    # text when message-id==FF).
    if text_param is None or text_param == "None":
        message_raw = args.get("message")
        if isinstance(message_raw, bytes):
            text_param = message_raw
    params = args.get("params", [])

    # Track if message_id arrived as raw bytes (variant 2: text in message field).
    message_id_was_bytes = isinstance(message_id, bytes)

    if not isinstance(severity, int) or isinstance(severity, bool):
        return generate_stub(
            node, reason=f"Unsupported severity value: {severity!r}"
        )

    # Map lower 2 bits of severity to the NML level.
    severity_level = severity & 0x03
    level = SEVERITY_MAP.get(severity_level, "NOTICE")

    # Bit 0x80 means fatal during initialisation; NML has no direct equivalent.

    # Convert message_id bytes to 0xFF for downstream handling.
    if not isinstance(message_id, int) or isinstance(message_id, bool):
        if isinstance(message_id, bytes):
            message_id = 0xFF
        else:
            return generate_stub(
                node, reason=f"Unsupported message ID value: {message_id!r}"
            )

    # Special case: FATAL + lang-id 0x7F + message-id 0xFF → direct text,
    # without the ErrorMessage comment.
    if (
        severity_level == 0x03
        and isinstance(lang, int)
        and not isinstance(lang, bool)
        and lang == 0x7F
        and message_id == 0xFF
    ):
        text_value = _decode_text_param(text_param)
        if text_value is not None:
            escaped_text = _escape_nml_string(text_value)
            if message_id_was_bytes:
                # Variant 2: message came as raw bytes — include params.
                args_list = [f'"{escaped_text}"']
                for i in range(min(2, len(params))):
                    args_list.append(str(params[i]))
                return f'error(FATAL, {", ".join(args_list)});\n'
            return f'error(FATAL, "{escaped_text}");\n'

    error_args: list[str] = [level]

    if message_id in BUILTIN_MESSAGE_MAP:
        error_args.append(BUILTIN_MESSAGE_MAP[message_id])
        text_value = _decode_text_param(text_param)
        if text_value is not None:
            error_args.append(f'"{text_value}"')
        for i in range(min(2, len(params))):
            error_args.append(str(params[i]))
    elif message_id == 0xFF:
        error_args.append("string(STR_ERROR_MESSAGE)")
        # Variant 2: message came as raw bytes — use text_param directly.
        if message_id_was_bytes:
            text_value = _decode_text_param(text_param)
            if text_value is not None:
                error_args.append(f'"{text_value}"')
            for i in range(min(2, len(params))):
                error_args.append(str(params[i]))
    else:
        return generate_stub(
            node, reason=f"Unsupported error message ID: {message_id}"
        )

    # Comment carrying the original ErrorMessage data.
    lang_hex = f"0x{lang:02X}" if isinstance(lang, int) else str(lang)
    text_value = _decode_text_param(text_param)
    text_str = text_value if text_value is not None else ""
    escaped_text = _escape_comment_text(text_str)
    comment = f'// ErrorMessage: lang-id: {lang_hex}, text: "{escaped_text}"'

    return _mark_generator_comments(f"{comment}\nerror({', '.join(error_args)});")


def generate_error_message(node: Node, all_nodes: list[Node]) -> str:
    """Generuje instrukcję NML error() dla węzła ErrorMessage (Action 0B).

    Maps Action 0B fields to NML syntax:
      error(level, message[, extra_text[, parameter1[, parameter2]]]);

    Delegates to :func:`build_error_statement` so the comment format is shared
    with the version-check idiom generated inside ``If`` blocks.
    """
    return build_error_statement(node)