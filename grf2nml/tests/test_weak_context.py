import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from grf2nml.converter import convert


def convert_source(source: str) -> str:
  with TemporaryDirectory() as tmp:
    input_path = Path(tmp) / "input.py"
    output_path = Path(tmp) / "out.nml"
    input_path.write_text(source, encoding="utf-8")
    convert(str(input_path), str(output_path))
    return output_path.read_text(encoding="utf-8")


class WeakContextTests(unittest.TestCase):
  def test_master_plus_weak_uses_master(self) -> None:
    source = (
      "disp = Switch(feature=INDUSTRY, ref_id=7, related_scope=False, "
      "code='current_callback', ranges={0x28: shared}, default=CB(0))\n"
      "shared = Switch(feature=INDUSTRY, ref_id=8, related_scope=False, "
      "code='build_type', ranges={1: CB(1)}, default=CB(0))\n"
      "Action3(feature=INDUSTRY, ids=[10], maps={255: shared}, default=disp)\n"
    )
    output = convert_source(source)
    self.assertIn("switch(FEAT_INDUSTRIES, SELF, cb_location_check_switch_ind_shared,", output)

  def test_single_weak_receives_name(self) -> None:
    source = (
      "shared = Switch(feature=INDUSTRY, ref_id=8, related_scope=False, "
      "code='build_type', ranges={1: CB(1)}, default=CB(0))\n"
      "Action3(feature=INDUSTRY, ids=[10], maps={255: shared}, default=shared)\n"
    )
    output = convert_source(source)
    self.assertIn("switch(FEAT_INDUSTRIES, SELF, cb_purchase_switch_ind_shared,", output)

  def test_multiple_weak_no_master_conflict(self) -> None:
    source = (
      "shared = Switch(feature=INDUSTRY, ref_id=8, related_scope=False, "
      "code='build_type', ranges={1: CB(1)}, default=CB(0))\n"
      "Action3(feature=INDUSTRY, ids=[10], maps={0: shared, 1: shared}, default=shared)\n"
    )
    output = convert_source(source)
    self.assertIn("switch(FEAT_INDUSTRIES, SELF, shared, build_type)", output)
    self.assertIn("Switch shared: no callback name - no callback context", output)

  def test_master_conflict_remains(self) -> None:
    source = (
      "shared = Switch(feature=INDUSTRY, ref_id=8, related_scope=False, "
      "code='build_type', ranges={1: CB(1)}, default=CB(0))\n"
      "Action3(feature=INDUSTRY, ids=[1], default=shared)\n"
      "Action3(feature=INDUSTRY, ids=[2], default=shared)\n"
    )
    output = convert_source(source)
    self.assertIn("switch(FEAT_INDUSTRIES, SELF, shared, build_type)", output)


if __name__ == "__main__":
  unittest.main()
