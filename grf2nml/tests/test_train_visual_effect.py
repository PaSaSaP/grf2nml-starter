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


class TrainVisualEffectPropertyTests(unittest.TestCase):
  def test_visual_effect_property_does_not_require_create_effect(self) -> None:
    source = "Define(feature=TRAIN, id=1, props={'visual_effect_and_powered': 0x28})\n"
    output = convert_source(source)
    self.assertIn("visual_effect_and_powered: visual_effect_and_powered(VISUAL_EFFECT_DIESEL, 0, ENABLE_WAGON_POWER);", output)
    self.assertNotIn("requires create_effect", output)

  def test_electric_and_disable(self) -> None:
    source = "Define(feature=TRAIN, id=1, props={'visual_effect_and_powered': 0x30})\n"
    output = convert_source(source)
    self.assertIn("VISUAL_EFFECT_ELECTRIC", output)

    source = "Define(feature=TRAIN, id=1, props={'visual_effect_and_powered': 0x40})\n"
    output = convert_source(source)
    self.assertIn("VISUAL_EFFECT_DISABLE", output)

  def test_spawn_model_range_requires_create_effect(self) -> None:
    source = "Define(feature=TRAIN, id=1, props={'visual_effect_and_powered': 0x41})\n"
    output = convert_source(source)
    self.assertIn("effect_spawn_model_and_powered", output)
    self.assertIn("requires create_effect", output)


class TrainVisualEffectCallbackTests(unittest.TestCase):
  def test_callback_0x10_without_create_effect(self) -> None:
    source = (
      "disp = Switch(feature=TRAIN, ref_id=3, related_scope=False, code='current_callback', ranges={0x10: target}, default=CB(0))\n"
      "target = Switch(feature=TRAIN, ref_id=2, related_scope=False, code='1', ranges={}, default=CB(1))\n"
      "Action3(feature=TRAIN, wagon_override=False, ids=[1], default=disp)\n"
    )
    output = convert_source(source)
    self.assertIn("visual_effect_and_powered:", output)
    self.assertNotIn("effect_spawn_model_and_powered:", output)

  def test_callback_0x10_with_create_effect(self) -> None:
    source = (
      "disp = Switch(feature=TRAIN, ref_id=3, related_scope=False, code='current_callback', ranges={0x10: target, 0x160: target}, default=CB(0))\n"
      "target = Switch(feature=TRAIN, ref_id=2, related_scope=False, code='1', ranges={}, default=CB(1))\n"
      "Action3(feature=TRAIN, wagon_override=False, ids=[1], default=disp)\n"
    )
    output = convert_source(source)
    self.assertIn("effect_spawn_model_and_powered:", output)
    self.assertNotIn("visual_effect_and_powered:", output)


if __name__ == "__main__":
  unittest.main()
