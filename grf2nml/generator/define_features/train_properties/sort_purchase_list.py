"""TRAIN sort_purchase_list property spec.

The action is emitted by :mod:`grf2nml.generator.train_sort_purchase_list`
and suppressed here. This formatter is only a fallback for direct property
rendering and intentionally reports a TODO instead of pretending it is a
plain property.
"""

from __future__ import annotations

from ...property_specs import (
  PropertyContext,
  PropertyResult,
  PropertySpec,
  SpecialConfig,
)


def _format_train_sort_purchase_list(value: object) -> tuple[str | None, str | None]:
  return None, "// TODO: sort_purchase_list (prop 0x1A) is an action; see train_sort_purchase_list.py"


def _adapt_train_sort_purchase_list(value: object, spec: PropertySpec, context: PropertyContext) -> PropertyResult:
  formatted, todo = _format_train_sort_purchase_list(value)
  return PropertyResult(value=formatted, todo=todo)


SORT_PURCHASE_LIST_SPEC = PropertySpec(
  "sort_purchase_list",
  "sort_purchase_list",
  "special",
  SpecialConfig(formatter=_adapt_train_sort_purchase_list),
)
