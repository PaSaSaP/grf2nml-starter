from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from grf2nml.generator import generate_node
from grf2nml.parser import parse_file


def run_switch(source: str) -> str:
    with TemporaryDirectory() as d:
        p = Path(d) / "s.py"
        p.write_text(source, encoding="utf-8")
        nodes = list(parse_file(str(p)))
    return generate_node(nodes[0], nodes)


class VariableParentResolutionRegressionTests(unittest.TestCase):
    def test_reproducer_parent_uses_town_variable(self):
        src = (
            "ref_206_9 = Switch(feature=INDUSTRY, ref_id=206, related_scope=True, "
            "code='cmpu(produced_this_month_1, var(0x1c, shift=0, and=0xffff))', "
            "ranges={0: ref_112_12}, default=ref_206_8)"
        )
        out = run_switch(src)
        self.assertIn("town_zone_0_radius_square", out)
        self.assertNotIn('this_month_production("CERE")', out)

    def test_self_still_produces_industry_alias(self):
        src = (
            "ref_206_9 = Switch(feature=INDUSTRY, ref_id=206, related_scope=False, "
            "code='cmpu(produced_this_month_1, var(0x1c, shift=0, and=0xffff))', "
            "ranges={0: ref_112_12}, default=ref_206_8)"
        )
        out = run_switch(src)
        self.assertIn('this_month_production', out)

    def test_explicit_var_in_parent_context(self):
        src = (
            "ref_206_9 = Switch(feature=INDUSTRY, ref_id=206, related_scope=True, "
            "code='var(0x94, shift=0, and=0xffff)', "
            "ranges={0: ref_112_12}, default=ref_206_8)"
        )
        out = run_switch(src)
        self.assertIn("town_zone_0_radius_square", out)


if __name__ == "__main__":
    unittest.main()
