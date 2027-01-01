"""TRAIN refittable_cargo_types (0x1D) -> cargo_allow_refit / cargo_disallow_refit.

GRF property 0x1D is a legacy per-cargo bitmask. Modern NML expresses the
result as exceptions to class-based refit rules (0x28/0x29/0x32):

    BASE(c)  = ANY(c, 0x28) AND ALL(c, 0x32) AND NOT ANY(c, 0x29)
    FINAL(c) = BASE(c) XOR legacy_bit(c)

Only cargos with the legacy bit set generate an exception: when BASE is true
the cargo is disallowed, otherwise it is allowed.
"""

from __future__ import annotations

from ...property_specs import (
  PropertyContext,
  PropertyResult,
  PropertySpec,
  SpecialConfig,
)
from ...data.cargo_popuar_class_mapping import CARGO_CLASSES


def _cargo_mask(cargo_classes: set[int] | None, mask: int | None) -> bool:
  if cargo_classes is None or mask is None:
    return False
  return bool(cargo_classes & mask)


def _format_refittable_cargo_types(value: object, context: PropertyContext) -> tuple[list[str], list[str]]:
  """Return (cargo_allow_refit entries, cargo_disallow_refit entries).

  Entries are NML property lines. Unknown/no-map cargo is skipped (no
  decision based on unknown data).
  """
  allow: list[str] = []
  disallow: list[str] = []
  if not isinstance(value, int) or isinstance(value, bool):
    return allow, disallow
  refittable_classes = context.values.get("refittable_cargo_classes")
  non_refittable_classes = context.values.get("non_refittable_cargo_classes")
  required_classes = context.values.get("required_cargo_classes")
  refittable_classes = refittable_classes if isinstance(refittable_classes, int) and not isinstance(refittable_classes, bool) else 0
  non_refittable_classes = (
    non_refittable_classes if isinstance(non_refittable_classes, int) and not isinstance(non_refittable_classes, bool) else 0
  )
  required_classes = required_classes if isinstance(required_classes, int) and not isinstance(required_classes, bool) else 0

  cargo_table = context.cargo_table
  if cargo_table is None:
    return allow, disallow

  for cargo_id in sorted(cargo_table.labels):
    cargo_label = cargo_table.lookup(cargo_id)
    if cargo_label is None:
      continue
    cargo_classes = CARGO_CLASSES.get(cargo_label)
    if cargo_classes is None:
      continue
    cargo_mask = sum(cargo_classes)
    base_refittable = (
      bool(cargo_mask & refittable_classes)
      and (cargo_mask & required_classes) == required_classes
      and not bool(cargo_mask & non_refittable_classes)
    )
    legacy_bit = bool((value >> cargo_id) & 1)
    if not legacy_bit:
      continue
    if base_refittable:
      if cargo_label not in disallow:
        disallow.append(cargo_label)
    else:
      if cargo_label not in allow:
        allow.append(cargo_label)

  lines: list[str] = []
  if allow:
    lines.append(f"        cargo_allow_refit: [{', '.join(allow)}];")
  if disallow:
    lines.append(f"        cargo_disallow_refit: [{', '.join(disallow)}];")
  return lines


def _adapt_train_refittable_cargo_types(value: object, spec: PropertySpec, context: PropertyContext) -> PropertyResult:
  lines = _format_refittable_cargo_types(value, context)
  return PropertyResult(lines=tuple(lines))


REFITTABLE_CARGO_TYPES_SPEC = PropertySpec(
  "refittable_cargo_types",
  "refittable_cargo_types",
  "special",
  SpecialConfig(formatter=_adapt_train_refittable_cargo_types),
)
