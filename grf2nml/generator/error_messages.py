"""Generowanie instrukcji NML error() dla węzłów ErrorMessage (Action 0B)."""

from ..parser import Node, get_arguments
from .comments import generate_stub, _mark_generator_comments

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


def generate_error_message(node: Node, all_nodes: list[Node]) -> str:
    """Generuje instrukcję NML error() dla węzła ErrorMessage (Action 0B).

    Mapuje pola Action 0B na składnię NML:
      error(level, message[, extra_text[, parameter1[, parameter2]]]);

    severity (bits 0-1) -> level: NOTICE, WARNING, ERROR, FATAL
    severity bit 0x80 -> fatal podczas inicjalizacji (nieobsługiwane w NML)
    message-id -> wbudowana nazwa lub string(STR_ERROR_MESSAGE)
    text_param -> extra_text dla wbudowanych, lub tekst komunikatu własnego
    params -> parameter1, parameter2
    """
    args = get_arguments(node)

    severity = args.get("severity", 0)
    lang = args.get("lang", 0x7F)
    message_id = args.get("message", 0xFF)
    text_param = args.get("text_param")
    params = args.get("params", [])

    if not isinstance(severity, int) or isinstance(severity, bool):
        return generate_stub(
            node, reason=f"Unsupported severity value: {severity!r}"
        )

    # Mapuj dolne 2 bity severity na poziom NML
    severity_level = severity & 0x03
    level = SEVERITY_MAP.get(severity_level, "NOTICE")

    # Bit 0x80 oznacza fatal podczas inicjalizacji - NML nie wspiera tego bezpośrednio

    # Sprawdź typ message_id
    if not isinstance(message_id, int) or isinstance(message_id, bool):
        return generate_stub(
            node, reason=f"Unsupported message ID value: {message_id!r}"
        )

    # Buduj argumenty dla error()
    error_args: list[str] = [level]

    if message_id in BUILTIN_MESSAGE_MAP:
        # Komunikat wbudowany
        error_args.append(BUILTIN_MESSAGE_MAP[message_id])

        # text_param jako extra_text
        text_value = _decode_text_param(text_param)
        if text_value is not None:
            error_args.append(f'"{text_value}"')

        # Parametry GRF
        for i in range(min(2, len(params))):
            error_args.append(str(params[i]))

    elif message_id == 0xFF:
        # Komunikat własny - odwołanie do zasobu językowego
        # Definicja STRING powinna znajdować się w pliku językowym (.lng)
        error_args.append("string(STR_ERROR_MESSAGE)")
    else:
        return generate_stub(
            node, reason=f"Unsupported error message ID: {message_id}"
        )

    # Komentarz z oryginalnymi danymi z ErrorMessage
    lang_hex = f"0x{lang:02X}" if isinstance(lang, int) else str(lang)
    text_value = _decode_text_param(text_param)
    text_str = text_value if text_value is not None else ""
    escaped_text = _escape_comment_text(text_str)
    comment = f'// ErrorMessage: lang-id: {lang_hex}, text: "{escaped_text}"'

    return _mark_generator_comments(
        f"{comment}\nerror({', '.join(error_args)});"
    )