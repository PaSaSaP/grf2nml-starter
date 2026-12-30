"""TRAIN sort_purchase_list property: formatter, adapter and registration.

Not a property; an action. No NML equivalent. Cannot be translated.
"""

from __future__ import annotations

from ...property_specs import (
    PropertyContext,
    PropertyResult,
    PropertySpec,
    SpecialConfig,
)


def _format_train_sort_purchase_list(value: object) -> tuple[str | None, str | None]:
    return None, "// TODO: sort_purchase_list (prop 0x1A) is an action, not a property; no NML equivalent"


def _adapt_train_sort_purchase_list(
    value: object, spec: PropertySpec, context: PropertyContext
) -> PropertyResult:
    formatted, todo = _format_train_sort_purchase_list(value)
    return PropertyResult(value=formatted, todo=todo)


SORT_PURCHASE_LIST_SPEC = PropertySpec(
    "sort_purchase_list",
    "sort_purchase_list",
    "special",
    SpecialConfig(formatter=_adapt_train_sort_purchase_list),
)
