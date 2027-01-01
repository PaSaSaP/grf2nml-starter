"""Collect and emit TRAIN sort_purchase_list operations as a single sort() block."""

from __future__ import annotations

_OPERATIONS: list[tuple[int, int]] = []
_TRAIN_IDS: set[int] = []
_INVALID: list[str] = []


def reset_sort_purchase_list_state() -> None:
  global _OPERATIONS, _TRAIN_IDS, _INVALID
  _OPERATIONS = []
  _TRAIN_IDS = set()
  _INVALID = []


def register_train_id(item_id: object) -> None:
  if isinstance(item_id, int) and not isinstance(item_id, bool):
    _TRAIN_IDS.add(item_id)


def register_sort_purchase_list_operation(vehicle_id: object, target_id: object) -> bool:
  if (
    isinstance(vehicle_id, int)
    and not isinstance(vehicle_id, bool)
    and isinstance(target_id, int)
    and not isinstance(target_id, bool)
  ):
    _OPERATIONS.append((vehicle_id, target_id))
    return True
  _INVALID.append(f"{vehicle_id!r} -> {target_id!r}")
  return False


def _validate_operation(
  vehicle_id: int,
  target_id: int,
  final_order: list[int],
) -> str | None:
  if vehicle_id not in final_order:
    return f"// TODO: sort_purchase_list references unknown vehicle id {vehicle_id}"
  if target_id not in final_order:
    return f"// TODO: sort_purchase_list references unknown target id {target_id}"
  if vehicle_id == target_id:
    return f"// TODO: sort_purchase_list self-referencing operation {vehicle_id}"
  return None


def _has_cycle(operations: list[tuple[int, int]]) -> bool:
  graph: dict[int, list[int]] = {}
  indegree: dict[int, int] = {}
  for vehicle_id, target_id in operations:
    graph.setdefault(vehicle_id, []).append(target_id)
    graph.setdefault(target_id, [])
    indegree.setdefault(vehicle_id, 0)
    indegree[target_id] = indegree.get(target_id, 0) + 1

  queue = [vehicle_id for vehicle_id, degree in indegree.items() if degree == 0]
  processed = 0
  while queue:
    vehicle_id = queue.pop()
    processed += 1
    for target_id in graph[vehicle_id]:
      indegree[target_id] -= 1
      if indegree[target_id] == 0:
        queue.append(target_id)
  return processed != len(indegree)


def build_sort_purchase_list_block() -> list[str]:
  lines: list[str] = []
  if _INVALID:
    lines.append("// TODO: sort_purchase_list has a non-integer vehicle id or target id")
    return lines
  if not _OPERATIONS:
    return lines

  initial_order = sorted(_TRAIN_IDS)
  final_order = initial_order.copy()

  for vehicle_id, target_id in _OPERATIONS:
    error = _validate_operation(vehicle_id, target_id, final_order)
    if error is not None:
      lines.append(error)
      return lines

  if _has_cycle(_OPERATIONS):
    lines.append("// TODO: sort_purchase_list contains a cycle")
    return lines

  for vehicle_id, target_id in _OPERATIONS:
    final_order.remove(vehicle_id)
    target_index = final_order.index(target_id)
    final_order.insert(target_index, vehicle_id)

  initial_positions = {vehicle_id: index for index, vehicle_id in enumerate(initial_order)}
  final_positions = {vehicle_id: index for index, vehicle_id in enumerate(final_order)}
  changed_ids = {
    vehicle_id for vehicle_id in initial_order if initial_positions[vehicle_id] != final_positions[vehicle_id]
  }

  if changed_ids:
    first = min(initial_positions[vehicle_id] for vehicle_id in changed_ids)
    last = max(initial_positions[vehicle_id] for vehicle_id in changed_ids)
    affected_ids = set(initial_order[first : last + 1])
    sort_ids = [vehicle_id for vehicle_id in final_order if vehicle_id in affected_ids]
    lines.append(f"sort(FEAT_TRAINS, {sort_ids});")
  return lines
