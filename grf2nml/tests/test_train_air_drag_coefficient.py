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


class AirDragCoefficientTests(unittest.TestCase):
  def test_normalized_values(self) -> None:
    expected = {0: "0", 15: "0.0588", 128: "0.502", 255: "1"}
    for raw, formatted in expected.items():
      source = f"Define(feature=TRAIN, id=1, props={{'air_drag_coefficient': {raw}}})\n"
      output = convert_source(source)
      self.assertIn(f"air_drag_coefficient: {formatted};", output, msg=f"value {raw}")


if __name__ == "__main__":
  unittest.main()
