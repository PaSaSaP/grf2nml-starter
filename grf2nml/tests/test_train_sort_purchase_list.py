from __future__ import annotations

import os
import tempfile
import unittest
from collections.abc import Sequence

from grf2nml.converter import convert


def _source(ids: Sequence[int], operations: Sequence[tuple[int, int]]) -> str:
  operated = {vehicle_id for vehicle_id, _ in operations}
  lines: list[str] = [
    f"Define(feature=TRAIN, id={vehicle_id}, props={{}})" for vehicle_id in ids if vehicle_id not in operated
  ]
  lines.extend(
    f"Define(feature=TRAIN, id={vehicle_id}, props={{'sort_purchase_list': {target_id}}})"
    for vehicle_id, target_id in operations
  )
  return "\n".join(lines)


def _apply_operations(
  ids: Sequence[int],
  operations: Sequence[tuple[int, int]],
) -> list[int]:
  order = list(ids)
  for vehicle_id, target_id in operations:
    order.remove(vehicle_id)
    target_index = order.index(target_id)
    order.insert(target_index, vehicle_id)
  return order


def _expected_sort_ids(
  initial_order: Sequence[int],
  final_order: Sequence[int],
) -> list[int]:
  initial_positions = {vehicle_id: index for index, vehicle_id in enumerate(initial_order)}
  final_positions = {vehicle_id: index for index, vehicle_id in enumerate(final_order)}
  changed_ids = {
    vehicle_id for vehicle_id in initial_order if initial_positions[vehicle_id] != final_positions[vehicle_id]
  }
  if not changed_ids:
    return []
  first = min(initial_positions[vehicle_id] for vehicle_id in changed_ids)
  last = max(initial_positions[vehicle_id] for vehicle_id in changed_ids)
  affected_ids = set(initial_order[first : last + 1])
  return [vehicle_id for vehicle_id in final_order if vehicle_id in affected_ids]


def _extract_sort_list(output: str) -> list[int] | None:
  prefix = "sort(FEAT_TRAINS, ["
  suffix = "]);"
  for line in output.splitlines():
    if line.startswith(prefix) and line.endswith(suffix):
      body = line[len(prefix) : -len(suffix)]
      return [int(part) for part in body.split(", ")]
  return None


def _apply_sort_block(
  initial_order: Sequence[int],
  sort_ids: Sequence[int],
) -> list[int]:
  affected_ids = set(sort_ids)
  first = min(initial_order.index(vehicle_id) for vehicle_id in affected_ids)
  last = max(initial_order.index(vehicle_id) for vehicle_id in affected_ids)
  return initial_order[:first] + list(sort_ids) + initial_order[last + 1 :]


class TrainSortPurchaseListTests(unittest.TestCase):
  def _convert(self, source: str) -> str:
    with tempfile.TemporaryDirectory() as directory:
      input_path = os.path.join(directory, "input.py")
      output_path = os.path.join(directory, "output.nml")
      with open(input_path, "w", encoding="utf-8") as handle:
        handle.write(source)
      convert(input_path, output_path)
      with open(output_path, "r", encoding="utf-8") as handle:
        return handle.read()

  def _assert_sort_result(
    self,
    ids: Sequence[int],
    operations: Sequence[tuple[int, int]],
  ) -> tuple[list[int] | None, list[int]]:
    output = self._convert(_source(ids, operations))
    final_order = _apply_operations(ids, operations)
    expected_sort_ids = _expected_sort_ids(sorted(ids), final_order)
    sort_ids = _extract_sort_list(output)

    if expected_sort_ids:
      self.assertIsNotNone(sort_ids)
      if sort_ids is None:
        return sort_ids, final_order
      self.assertEqual(sort_ids, expected_sort_ids)
      self.assertEqual(_apply_sort_block(sorted(ids), sort_ids), final_order)
    else:
      self.assertIsNone(sort_ids)
      self.assertEqual(sorted(ids), final_order)

    self.assertNotIn("sort_purchase_list:", output)
    self.assertNotIn("// TODO", output)
    return sort_ids, final_order

  def test_sample_regression_matches_pseudocode(self) -> None:
    ids = list(range(728))
    operations = [
      (720, 3),
      (725, 720),
      (726, 725),
      (727, 726),
    ]
    sort_ids, _ = self._assert_sort_result(ids, operations)
    self.assertIsNotNone(sort_ids)
    if sort_ids is None:
      return
    self.assertEqual(sort_ids[:8], [727, 726, 725, 720, 3, 4, 5, 6])
    self.assertEqual(
      sort_ids[-8:],
      [716, 717, 718, 719, 721, 722, 723, 724],
    )

  def test_single_operation_moves_vehicle_before_target(self) -> None:
    self._assert_sort_result(
      list(range(10)),
      [(7, 2)],
    )

  def test_multiple_operations_accumulate_in_source_order(self) -> None:
    self._assert_sort_result(
      list(range(10)),
      [(7, 2), (8, 7)],
    )

  def test_define_multiple_expands_operations(self) -> None:
    source = "\n".join(
      [
        *[f"Define(feature=TRAIN, id={vehicle_id})" for vehicle_id in range(7)],
        "DefineMultiple(feature=TRAIN, first_id=7, count=2, props={'sort_purchase_list': [2, 7]})",
      ]
    )
    output = self._convert(source)
    final_order = _apply_operations(
      list(range(10)),
      [(7, 2), (8, 7)],
    )
    expected_sort_ids = _expected_sort_ids(list(range(10)), final_order)
    sort_ids = _extract_sort_list(output)
    self.assertIsNotNone(sort_ids)
    if sort_ids is None:
      return
    self.assertEqual(sort_ids, expected_sort_ids)
    self.assertEqual(_apply_sort_block(list(range(10)), sort_ids), final_order)
    self.assertNotIn("sort_purchase_list:", output)

  def test_reverse_direction_with_following_operations(self) -> None:
    self._assert_sort_result(
      list(range(728)),
      [(3, 720), (4, 3), (5, 4), (720, 2)],
    )

  def test_reverse_no_op_emits_no_sort(self) -> None:
    self._assert_sort_result(
      list(range(10)),
      [(3, 7)],
    )

  def test_opposite_operations_execute_in_source_order(self) -> None:
    ids = list(range(728))
    operations = [(720, 3), (3, 720)]
    sort_ids, final_order = self._assert_sort_result(ids, operations)
    self.assertIsNotNone(sort_ids)
    if sort_ids is None:
      return
    self.assertEqual(sort_ids, [720] + list(range(4, 720)))
    self.assertEqual(
      final_order,
      [0, 1, 2, 3, 720] + list(range(4, 720)) + list(range(721, 728)),
    )

  def test_reverse_operation_order_executes_in_source_order(self) -> None:
    ids = list(range(728))
    operations = [(3, 720), (720, 3)]
    sort_ids, final_order = self._assert_sort_result(ids, operations)
    self.assertIsNotNone(sort_ids)
    self.assertNotEqual(final_order, sorted(ids))

  def test_three_operation_graph_cycle_executes_in_source_order(self) -> None:
    ids = list(range(40))
    operations = [(10, 20), (20, 30), (30, 10)]
    sort_ids, final_order = self._assert_sort_result(ids, operations)
    self.assertIsNotNone(sort_ids)
    self.assertNotEqual(final_order, sorted(ids))

  def test_repeated_operations_on_same_vehicle_respect_order(self) -> None:
    ids = list(range(50))
    forward = [(10, 20), (10, 30), (10, 40)]
    reverse = [(10, 40), (10, 30), (10, 20)]
    forward_sort, forward_final = self._assert_sort_result(ids, forward)
    reverse_sort, reverse_final = self._assert_sort_result(ids, reverse)
    self.assertIsNotNone(forward_sort)
    self.assertIsNotNone(reverse_sort)
    self.assertNotEqual(forward_final, reverse_final)
    self.assertNotEqual(forward_sort, reverse_sort)

  def test_self_reference_emits_todo(self) -> None:
    source = "Define(feature=TRAIN, id=5, props={'sort_purchase_list': 5})"
    output = self._convert(source)
    self.assertIn("TODO: sort_purchase_list self-referencing operation 5", output)

  def test_unknown_target_emits_todo(self) -> None:
    source = "Define(feature=TRAIN, id=5, props={'sort_purchase_list': 999})"
    output = self._convert(source)
    self.assertIn("TODO: sort_purchase_list references unknown target id 999", output)

  def test_disjoint_chains_emit_one_sort(self) -> None:
    self._assert_sort_result(
      list(range(6)),
      [(5, 0), (3, 2)],
    )

  def test_non_integer_value_emits_todo(self) -> None:
    source = "Define(feature=TRAIN, id=5, props={'sort_purchase_list': '3'})"
    output = self._convert(source)
    self.assertIn("TODO: sort_purchase_list has a non-integer vehicle id or target id", output)
    self.assertNotIn("sort(FEAT_TRAINS", output)

  def test_no_property_does_not_emit_sort(self) -> None:
    source = "\n".join(
      [
        *[f"Define(feature=TRAIN, id={vehicle_id})" for vehicle_id in range(5)],
        "Define(feature=TRAIN, id=6, props={'name': 'Test'})",
      ]
    )
    output = self._convert(source)
    self.assertNotIn("sort(FEAT_TRAINS", output)


if __name__ == "__main__":
  unittest.main()
