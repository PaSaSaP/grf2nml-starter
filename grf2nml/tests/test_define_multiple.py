import ast
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from grf2nml.generator import generate_node
from grf2nml.parser import parse_file


def run_define_multiple(source: str) -> str:
    with TemporaryDirectory() as d:
        p = Path(d) / "dm.py"
        p.write_text(source, encoding="utf-8")
        nodes = list(parse_file(str(p)))
    return generate_node(nodes[0], nodes)


class DefineMultipleExpansionTests(unittest.TestCase):
    def test_basic_expansion_ids(self):
        src = "DefineMultiple(feature=INDUSTRY_TILE, first_id=33, count=3, props={'anim_speed': [2, 2, 2]})"
        out = run_define_multiple(src)
        self.assertIn("industry_tile_33", out)
        self.assertIn("industry_tile_34", out)
        self.assertIn("industry_tile_35", out)

    def test_property_values_assigned_per_index(self):
        src = "DefineMultiple(feature=INDUSTRY_TILE, first_id=10, count=2, props={'substitute_type': [35, 36]})"
        out = run_define_multiple(src)
        self.assertIn("substitute: 35;", out)
        self.assertIn("substitute: 36;", out)

    def test_multiple_properties_order(self):
        src = "DefineMultiple(feature=INDUSTRY_TILE, first_id=1, count=1, props={'substitute_type': [5], 'anim_speed': [3]})"
        out = run_define_multiple(src)
        self.assertIn("substitute: 5;", out)
        self.assertIn("animation_speed: 3;", out)

    def test_count_one(self):
        src = "DefineMultiple(feature=INDUSTRY_TILE, first_id=7, count=1, props={'anim_speed': [2]})"
        out = run_define_multiple(src)
        self.assertIn("industry_tile_7", out)
        self.assertEqual(out.count("item(FEAT_INDUSTRYTILES"), 1)

    def test_empty_props(self):
        src = "DefineMultiple(feature=INDUSTRY_TILE, first_id=5, count=2, props={})"
        out = run_define_multiple(src)
        self.assertIn("industry_tile_5", out)
        self.assertIn("industry_tile_6", out)

    def test_nested_values_preserved(self):
        src = "DefineMultiple(feature=INDUSTRY_TILE, first_id=1, count=1, props={'x': [[1, 2], [3, 4]]})"
        out = run_define_multiple(src)
        # nested list indexed only outer -> value is [3,4]? Actually count=1 so index 0 -> [1,2]
        self.assertIn("[1, 2]", out) or self.assertIn("1, 2", out)

    def test_two_features_train(self):
        src = "DefineMultiple(feature=TRAIN, first_id=1, count=2, props={'introduction_date': [100, 200]})"
        out = run_define_multiple(src)
        self.assertIn("item(FEAT_TRAINS", out)

    def test_industry_tile_example(self):
        src = """DefineMultiple(feature=INDUSTRY_TILE, first_id=33, count=7, props={'substitute_type': [35, 35, 35, 36, 37, 38, 36]})
"""
        out = run_define_multiple(src)
        for i in range(33, 40):
            self.assertIn("industry_tile_%d" % i, out)
        self.assertEqual(out.count("item(FEAT_INDUSTRYTILES"), 7)

    def test_unsupported_feature_todo(self):
        src = "DefineMultiple(feature=UNKNOWN_FEATURE, first_id=1, count=2, props={'a': [1, 2]})"
        out = run_define_multiple(src)
        self.assertIn("TODO", out)

    def test_invalid_length(self):
        src = "DefineMultiple(feature=INDUSTRY_TILE, first_id=1, count=3, props={'a': [1, 2]})"
        out = run_define_multiple(src)
        self.assertIn("TODO", out)

    def test_count_zero(self):
        src = "DefineMultiple(feature=INDUSTRY_TILE, first_id=1, count=0, props={'a': []})"
        out = run_define_multiple(src)
        self.assertEqual(out.strip(), "")


if __name__ == "__main__":
    unittest.main()
