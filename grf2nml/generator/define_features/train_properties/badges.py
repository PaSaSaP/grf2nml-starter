"""TRAIN badges property: formatter, adapter and registration.

Array of badge labels from the badgetable. OpenTTD 15+.
"""

from __future__ import annotations

from ...property_specs import (
    PropertyContext,
    PropertyResult,
    PropertySpec,
    SpecialConfig,
)


def _format_train_badges(value: object) -> tuple[str | None, str | None]:
    if not isinstance(value, (list, tuple)):
        return None, f"// TODO: badges must be a list: {value!r}"
    labels: list[str] = []
    for entry in value:
        if isinstance(entry, str):
            labels.append(entry)
        elif isinstance(entry, int) and not isinstance(entry, bool):
            labels.append(str(entry))
        else:
            return None, f"// TODO: Invalid badge entry: {entry!r}"
    return f"[{', '.join(labels)}]", None


def _adapt_train_badges(
    value: object, spec: PropertySpec, context: PropertyContext
) -> PropertyResult:
    formatted, todo = _format_train_badges(value)
    return PropertyResult(value=formatted, todo=todo)


BADGES_SPEC = PropertySpec(
    "badges",
    "badges",
    "special",
    SpecialConfig(formatter=_adapt_train_badges),
)
