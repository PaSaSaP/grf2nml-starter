"""Pomocniki do generowania komentarzy i mapowania nazw cech (features)."""

import re

from .constants import FEATURE_NAMES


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


def generate_comment(node) -> str:
    from ..parser import get_positional

    args = get_positional(node)
    if not args:
        return "/// TODO: Comment has no text"
    return "// " + _comment_text(args[0])


def generate_stub(node, reason: str | None = None) -> str:
    from ..parser import Node

    label = node.name or node.kind
    reason_text = f" — {reason}" if reason else ""
    return _mark_generator_comments(
        f"// TODO: {node.kind} (line {node.line})"
        + (f", source name: {label}" if node.name else "")
        + reason_text
        + "\n// Recognized construct is not supported by the generator yet."
    )
