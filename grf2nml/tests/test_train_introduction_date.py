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


class TrainIntroductionDateTests(unittest.TestCase):
  def test_introduction_date(self) -> None:
    source = "import datetime\nDefine(feature=TRAIN, id=310, props={'introduction_date': datetime.date(2008, 4, 21)})\n"
    output = convert_source(source)
    self.assertIn("introduction_date: date(2008, 4, 21);", output)

  def test_leap_day(self) -> None:
    source = "import datetime\nDefine(feature=TRAIN, id=310, props={'introduction_date': datetime.date(2008, 2, 29)})\n"
    output = convert_source(source)
    self.assertIn("introduction_date: date(2008, 2, 29);", output)

  def test_date_call_string(self) -> None:
    source = "Define(feature=TRAIN, id=310, props={'introduction_date': 'datetime.date(2000, 2, 29)'})\n"
    output = convert_source(source)
    self.assertIn("introduction_date: date(2000, 2, 29);", output)


if __name__ == "__main__":
  unittest.main()
