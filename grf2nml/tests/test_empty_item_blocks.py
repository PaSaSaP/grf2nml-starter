from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from grf2nml.main import convert


def convert_source(source: str) -> str:
  with TemporaryDirectory() as directory:
    input_path = Path(directory) / "input.py"
    output_path = Path(directory) / "output.nml"
    input_path.write_text(source, encoding="utf-8")
    convert(str(input_path), str(output_path))
    return output_path.read_text(encoding="utf-8")


class EmptyItemBlockTests(unittest.TestCase):
  def test_empty_property_replaces_item_with_notice(self) -> None:
    output = convert_source("Define(feature=TRAIN, id=714, props={})")

    self.assertIn(
      "/// NOTICE item(FEAT_TRAINS, train_714, 714) empty property/callback",
      output,
    )
    self.assertNotIn("item(FEAT_TRAINS, train_714, 714) {", output)
    self.assertNotIn("property {", output)

  def test_empty_graphics_replaces_item_and_preserves_dispatcher_notice(self) -> None:
    output = convert_source(
      "dispatcher = Switch(feature=TRAIN, ref_id=7, related_scope=False, "
      "code='current_callback', ranges={})\n"
      "Action3(feature=TRAIN, ids=[714], default=dispatcher)"
    )

    self.assertIn(
      "/// NOTICE item(FEAT_TRAINS, item_714, 714) empty property/callback",
      output,
    )
    self.assertIn("/// Callback entries expanded from Action2 dispatcher dispatcher.", output)
    self.assertNotIn("item(FEAT_TRAINS, item_714, 714) {", output)
    self.assertNotIn("graphics {", output)

  def test_empty_property_preserves_additional_notice_below_empty_notice(self) -> None:
    output = convert_source("Define(feature=TRAIN, id=714, props={'callback_flags': 0})")

    self.assertIn(
      "/// NOTICE item(FEAT_TRAINS, train_714, 714) empty property/callback\n"
      "/// NOTICE: callback_flags is deprecated (original value: 0)",
      output,
    )
    self.assertNotIn("item(FEAT_TRAINS, train_714, 714) {", output)

  def test_empty_property_does_not_remove_item_with_graphics_content(self) -> None:
    output = convert_source(
      "Define(feature=TRAIN, id=714, props={})\n"
      "target = Switch(feature=TRAIN, ref_id=7, related_scope=False, "
      "code='1', ranges={}, default=CB(0))\n"
      "Action3(feature=TRAIN, ids=[714], default=target)"
    )

    self.assertNotIn("empty property/callback", output)
    self.assertNotIn("property {", output)
    self.assertIn("graphics {", output)
    self.assertIn("item(FEAT_TRAINS, item_714, 714) {", output)

  def test_train_disable_item_semantics_are_unchanged(self) -> None:
    output = convert_source("Define(feature=TRAIN, id=727, props={'climates_available': grf.NO_CLIMATE})")

    self.assertIn("disable_item(FEAT_TRAINS, 727);", output)
    self.assertNotIn("empty property/callback", output)
    self.assertNotIn("item(FEAT_TRAINS, train_727", output)

  def test_split_output_also_normalizes_empty_items(self) -> None:
    with TemporaryDirectory() as directory:
      input_path = Path(directory) / "input.py"
      output_path = Path(directory) / "output.nml"
      split_dir = Path(directory) / "split"
      input_path.write_text("Define(feature=TRAIN, id=714, props={})", encoding="utf-8")

      convert(str(input_path), str(output_path), split_dir=str(split_dir))
      split_output = (split_dir / "train_714.pnml").read_text(encoding="utf-8")

    self.assertIn(
      "/// NOTICE item(FEAT_TRAINS, train_714, 714) empty property/callback",
      split_output,
    )
    self.assertNotIn("property {", split_output)
    self.assertNotIn("item(FEAT_TRAINS, train_714, 714) {", split_output)
