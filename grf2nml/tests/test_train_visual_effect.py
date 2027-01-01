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
    self.assertIn(
      "visual_effect_and_powered: visual_effect_and_powered(VISUAL_EFFECT_DIESEL, 0, ENABLE_WAGON_POWER);", output
    )
    self.assertNotIn("requires create_effect", output)

  def test_electric_and_disable(self) -> None:
    source = "Define(feature=TRAIN, id=1, props={'visual_effect_and_powered': 0x30})\n"
    output = convert_source(source)
    self.assertIn("VISUAL_EFFECT_ELECTRIC", output)

    source = "Define(feature=TRAIN, id=1, props={'visual_effect_and_powered': 0x40})\n"
    output = convert_source(source)
    self.assertIn("VISUAL_EFFECT_DISABLE", output)

  def test_spawn_model_without_create_effect_uses_visual_fallback(self) -> None:
    source = "Define(feature=TRAIN, id=1, props={'visual_effect_and_powered': 0x41})\n"
    output = convert_source(source)
    self.assertIn(
      "visual_effect_and_powered: visual_effect_and_powered(VISUAL_EFFECT_DISABLE, -7, ENABLE_WAGON_POWER);",
      output,
    )
    self.assertNotIn("requires create_effect", output)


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


class TrainVisualEffectDefinePropertyTests(unittest.TestCase):
  def test_visual_effect_with_create_effect_uses_spawn_property(self) -> None:
    source = "Define(feature=TRAIN, id=702, props={'visual_effect_and_powered': 0x41, 'create_effect': 0})\n"
    output = convert_source(source)
    self.assertIn(
      "effect_spawn_model_and_powered: EFFECT_SPAWN_MODEL_STEAM | ENABLE_WAGON_POWER;",
      output,
    )
    self.assertIn("create_effect: 0;", output)
    self.assertNotIn("visual_effect_and_powered:", output)
    self.assertNotIn("effect_spawn_model_and_powered(", output)

  def test_effect_spawn_model_all_documented_models_and_power_flags(self) -> None:
    cases = [
      (0x40, "EFFECT_SPAWN_MODEL_NONE | ENABLE_WAGON_POWER"),
      (0x41, "EFFECT_SPAWN_MODEL_STEAM | ENABLE_WAGON_POWER"),
      (0x42, "EFFECT_SPAWN_MODEL_DIESEL | ENABLE_WAGON_POWER"),
      (0x43, "EFFECT_SPAWN_MODEL_ELECTRIC | ENABLE_WAGON_POWER"),
      (0xC0, "EFFECT_SPAWN_MODEL_NONE"),
      (0xC1, "EFFECT_SPAWN_MODEL_STEAM"),
      (0xC2, "EFFECT_SPAWN_MODEL_DIESEL"),
      (0xC3, "EFFECT_SPAWN_MODEL_ELECTRIC"),
    ]
    for value, expected in cases:
      with self.subTest(value=value):
        source = (
          f"Define(feature=TRAIN, id=704, props={{'visual_effect_and_powered': 0x{value:02X}, 'create_effect': 0}})\n"
        )
        output = convert_source(source)
        self.assertIn(f"effect_spawn_model_and_powered: {expected};", output)
        self.assertIn("create_effect: 0;", output)
        self.assertNotIn("visual_effect_and_powered:", output)
        self.assertNotIn("effect_spawn_model_and_powered(", output)

  def test_effect_spawn_model_unknown_value_emits_todo(self) -> None:
    source = "Define(feature=TRAIN, id=705, props={'visual_effect_and_powered': 0xC5, 'create_effect': 0})\n"
    output = convert_source(source)
    self.assertIn(
      "// TODO: effect_spawn_model_and_powered 0xC5 is not a documented spawn model",
      output,
    )
    self.assertNotIn("effect_spawn_model_and_powered: ", output)
    self.assertNotIn("effect_spawn_model_and_powered(", output)
    self.assertIn("create_effect: 0;", output)

  def test_visual_effect_without_create_effect_uses_visual_property(self) -> None:
    source = "Define(feature=TRAIN, id=703, props={'visual_effect_and_powered': 0x28})\n"
    output = convert_source(source)
    self.assertIn(
      "visual_effect_and_powered: visual_effect_and_powered(VISUAL_EFFECT_DIESEL, 0, ENABLE_WAGON_POWER);",
      output,
    )
    self.assertNotIn("effect_spawn_model_and_powered", output)
    self.assertNotIn("create_effect", output)


class TrainVisualEffectCallbackValueTests(unittest.TestCase):
  def test_callback_0x10_visual_effect_without_create_effect(self) -> None:
    source = (
      "disp = Switch(feature=TRAIN, ref_id=1, related_scope=False, code='current_callback', ranges={0x10: target}, default=CB(0))\n"
      "target = Switch(feature=TRAIN, ref_id=2, related_scope=False, code='1', ranges={}, default=CB(0x28))\n"
      "Action3(feature=TRAIN, wagon_override=False, ids=[1], default=disp)\n"
    )
    output = convert_source(source)
    self.assertIn(
      "return visual_effect_and_powered(VISUAL_EFFECT_DIESEL, 0, ENABLE_WAGON_POWER);",
      output,
    )
    self.assertNotIn("effect_spawn_model_and_powered", output)
    self.assertNotIn("requires create_effect", output)

  def test_callback_0x10_spawn_model_with_create_effect(self) -> None:
    source = (
      "disp = Switch(feature=TRAIN, ref_id=1, related_scope=False, code='current_callback', ranges={0x10: target, 0x160: create_target}, default=CB(0))\n"
      "target = Switch(feature=TRAIN, ref_id=2, related_scope=False, code='1', ranges={}, default=CB(0x41))\n"
      "create_target = Switch(feature=TRAIN, ref_id=3, related_scope=False, code='1', ranges={}, default=CB(2))\n"
      "Action3(feature=TRAIN, wagon_override=False, ids=[1], default=disp)\n"
    )
    output = convert_source(source)
    self.assertIn("return EFFECT_SPAWN_MODEL_STEAM | ENABLE_WAGON_POWER;", output)
    self.assertNotIn("visual_effect_and_powered", output)
    self.assertNotIn("effect_spawn_model_and_powered(", output)
    self.assertNotIn("requires create_effect", output)

  def test_multiple_spawn_models_uses_same_callback_name(self) -> None:
    source = (
      "disp = Switch(feature=TRAIN, ref_id=1, related_scope=False, code='current_callback', ranges={0x10: target, 0x160: create_target}, default=CB(0))\n"
      "target = Switch(feature=TRAIN, ref_id=2, related_scope=False, code='1', ranges={0: CB(0xC1), 1: CB(0xC2), 2: CB(0xC3)}, default=CB(0xC0))\n"
      "create_target = Switch(feature=TRAIN, ref_id=3, related_scope=False, code='1', ranges={}, default=CB(0))\n"
      "Action3(feature=TRAIN, wagon_override=False, ids=[1], default=disp)\n"
    )
    output = convert_source(source)
    self.assertIn("return EFFECT_SPAWN_MODEL_STEAM;", output)
    self.assertIn("return EFFECT_SPAWN_MODEL_DIESEL;", output)
    self.assertIn("return EFFECT_SPAWN_MODEL_ELECTRIC;", output)
    self.assertIn("return EFFECT_SPAWN_MODEL_NONE;", output)
    self.assertNotIn("visual_effect_and_powered", output)
    self.assertNotIn("effect_spawn_model_and_powered(", output)
    self.assertNotIn("requires create_effect", output)


if __name__ == "__main__":
  unittest.main()
