import os
import tempfile
import unittest

from grf2nml.converter import convert


class TrainPurchaseExpansionTests(unittest.TestCase):
  def _convert(self, source: str) -> str:
    with tempfile.TemporaryDirectory() as directory:
      input_path = os.path.join(directory, "input.py")
      output_path = os.path.join(directory, "output.nml")
      with open(input_path, "w", encoding="utf-8") as handle:
        handle.write(source)
      convert(input_path, output_path)
      with open(output_path, "r", encoding="utf-8") as handle:
        return handle.read()

  def test_purchase_subdispatcher_expands_branches(self) -> None:
    source = (
      "ref_300_1 = Switch(feature=TRAIN, ref_id=300, related_scope=False, code='current_callback', ranges={0: ref_301_1, 0x16: ref_302_1, 0x23: CB(85), 0x2D: ref_303_1, 0x36: ref_304_1}, default=ref_305_1)\n"
      "ref_301_1 = Switch(feature=TRAIN, ref_id=301, related_scope=False, code='1', ranges={}, default=CB(4))\n"
      "ref_302_1 = Switch(feature=TRAIN, ref_id=302, related_scope=False, code='1', ranges={}, default=CB(5))\n"
      "ref_303_1 = Switch(feature=TRAIN, ref_id=303, related_scope=False, code='1', ranges={}, default=CB(6))\n"
      "ref_304_1 = Switch(feature=TRAIN, ref_id=304, related_scope=False, code='getbits(extra_callback_info1,0,8)', ranges={0x0D: ref_306_1}, default=ref_301_1)\n"
      "ref_305_1 = Switch(feature=TRAIN, ref_id=305, related_scope=False, code='1', ranges={}, default=CB(7))\n"
      "ref_306_1 = Switch(feature=TRAIN, ref_id=306, related_scope=False, code='1', ranges={}, default=CB(8))\n"
      "Action3(feature=TRAIN, wagon_override=False, ids=[1], maps={0xFF: ref_300_1}, default=ref_305_1)\n"
    )
    output = self._convert(source)
    self.assertIn("purchase: cb_purchase_switch_veh_ref_301_1;", output)
    self.assertIn("articulated_part: cb_purchase_switch_veh_ref_302_1;", output)
    self.assertIn("additional_text: return 85;", output)
    self.assertIn("purchase_colour_mapping: cb_purchase_switch_veh_ref_303_1;", output)
    self.assertIn("purchase_running_cost_factor: cb_purchase_switch_veh_ref_306_1;", output)
    self.assertIn(
      "/// NOTICE: Skipping purchase default pointing to cb_purchase_switch_veh_ref_305_1; handled by graphics default.",
      output,
    )
    self.assertNotIn("purchase: cb_purchase_switch_veh_ref_300_1;", output)

  def test_purchase_multiline_change_properties(self) -> None:
    source = (
      "ref_300_1 = Switch(feature=TRAIN, ref_id=300, related_scope=False, code='current_callback', "
      "ranges={0: ref_301_1, 0x36: ref_304_1}, default=ref_305_1)\n"
      "ref_301_1 = Switch(feature=TRAIN, ref_id=301, related_scope=False, code='1', ranges={}, default=CB(4))\n"
      "ref_304_1 = Switch(feature=TRAIN, ref_id=304, related_scope=False, "
      "code='TEMP[0x100] = 1\\ngetbits(extra_callback_info1,0,8)', "
      "ranges={0x0D: ref_306_1}, default=ref_301_1)\n"
      "ref_305_1 = Switch(feature=TRAIN, ref_id=305, related_scope=False, code='1', ranges={}, default=CB(7))\n"
      "ref_306_1 = Switch(feature=TRAIN, ref_id=306, related_scope=False, code='1', ranges={}, default=CB(8))\n"
      "Action3(feature=TRAIN, wagon_override=False, ids=[1], maps={0xFF: ref_300_1}, default=ref_305_1)\n"
    )
    output = self._convert(source)
    self.assertIn("purchase_running_cost_factor: cb_", output)

  def test_non_purchase_switch_is_not_expanded(self) -> None:
    source = (
      "ref_300_1 = Switch(feature=TRAIN, ref_id=300, related_scope=False, code='current_callback', ranges={0: ref_301_1}, default=ref_301_1)\n"
      "ref_301_1 = Switch(feature=TRAIN, ref_id=301, related_scope=False, code='1', ranges={}, default=CB(4))\n"
      "Action3(feature=TRAIN, wagon_override=False, ids=[1], maps={0: ref_300_1}, default=ref_300_1)\n"
    )
    output = self._convert(source)
    self.assertIn("CARGO_0x00: cb_cargo_00_switch_veh_ref_300_1;", output)

  def test_purchase_default_notice_uses_switch_name(self) -> None:
    source = (
      "ref_300_1 = Switch(feature=TRAIN, ref_id=300, related_scope=False, code='current_callback', ranges={0: ref_301_1}, default=ref_302_1)\n"
      "ref_301_1 = Switch(feature=TRAIN, ref_id=301, related_scope=False, code='1', ranges={}, default=CB(4))\n"
      "ref_302_1 = Switch(feature=TRAIN, ref_id=302, related_scope=False, code='1', ranges={}, default=CB(5))\n"
      "Action3(feature=TRAIN, wagon_override=False, ids=[1], maps={0xFF: ref_300_1}, default=ref_302_1)\n"
    )
    output = self._convert(source)
    self.assertIn(
      "/// NOTICE: Skipping purchase default pointing to cb_purchase_switch_veh_ref_302_1; handled by graphics default.",
      output,
    )


if __name__ == "__main__":
  unittest.main()
