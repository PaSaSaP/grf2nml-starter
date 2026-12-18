import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from grf2nml.converter import convert
from grf2nml.generator.callback_results import _PRODUCTION_CHANGE_CODES


def convert_source(source: str) -> str:
    with TemporaryDirectory() as tmp:
        input_path = Path(tmp) / "input.py"
        output_path = Path(tmp) / "out.nml"
        input_path.write_text(source, encoding="utf-8")
        convert(str(input_path), str(output_path))
        return output_path.read_text(encoding="utf-8")


def switch_block(
    output: str,
    name: str,
    feature: str = "FEAT_INDUSTRIES",
) -> str:
    marker = f"switch({feature}, SELF, {name},"
    start = output.find(marker)
    if start == -1:
        import re

        abbrev = {"FEAT_INDUSTRIES": "ind", "FEAT_INDUSTRYTILES": "it"}.get(
            feature, feature.lower()
        )
        pattern = rf"switch\({feature}, SELF, cb_\w+_\w+_{abbrev}_{re.escape(name)},\s*"
        match = re.search(pattern, output)
        if match:
            start = match.start()
        else:
            raise ValueError(f"Switch {name} not found in output")
    end = output.find("\nswitch(", start)
    if end == -1:
        end = len(output)
    return output[start:end]


def production_source(
    ranges: str,
    default: str = "CB(0)",
    callback_ids: tuple[int, ...] = (0x29,),
) -> str:
    entries = ", ".join(f"{callback_id}: target" for callback_id in callback_ids)
    return "\n".join(
        [
            "disp = Switch(feature=INDUSTRY, ref_id=7, related_scope=False, "
            f"code='current_callback', ranges={{{entries}}}, default=CB(0))",
            "target = Switch(feature=INDUSTRY, ref_id=8, related_scope=False, "
            f"code='build_type', ranges={ranges}, default={default})",
            "Action3(feature=INDUSTRY, ids=[7], default=disp)",
        ]
    )


class ProductionCallbackFlagTests(unittest.TestCase):
    def test_all_documented_production_codes_without_flags(self) -> None:
        for code, constant in sorted(_PRODUCTION_CHANGE_CODES.items()):
            with self.subTest(code=code):
                output = convert_source(
                    production_source(f"{{0x02: CB(0x{code:02X})}}")
                )
                block = switch_block(output, "target")
                self.assertIn(f"return {constant};", block)

    def test_bit_7_suppresses_news_message(self) -> None:
        output = convert_source(production_source("{0x0E: CB(0x8E)}"))
        block = switch_block(output, "target")
        self.assertIn(
            "CB_RESULT_IND_PROD_INCREMENT_BY_1 | bitmask(7);", block
        )

    def test_bit_8_overrides_news_message(self) -> None:
        output = convert_source(production_source("{0x02: CB(0x102)}"))
        block = switch_block(output, "target")
        self.assertIn("CB_RESULT_IND_PROD_DOUBLE | bitmask(8);", block)

    def test_multiple_flags_simultaneously(self) -> None:
        output = convert_source(production_source("{0x02: CB(0x182)}"))
        block = switch_block(output, "target")
        self.assertIn(
            "CB_RESULT_IND_PROD_DOUBLE | bitmask(7) | bitmask(8);", block
        )

    def test_other_documented_production_codes_with_flags(self) -> None:
        cases = {
            0x10F: "CB_RESULT_IND_PROD_SET_BY_0x100 | bitmask(8);",
            0x8D: "CB_RESULT_IND_PROD_DECREMENT_BY_1 | bitmask(7);",
            0x180: (
                "CB_RESULT_IND_PROD_NO_CHANGE | bitmask(7) | bitmask(8);"
            ),
            0x83: "CB_RESULT_IND_PROD_CLOSE | bitmask(7);",
        }
        for value, expected in cases.items():
            with self.subTest(value=value):
                output = convert_source(
                    production_source(f"{{0x02: CB(0x{value:03X})}}")
                )
                block = switch_block(output, "target")
                self.assertIn(f"return {expected}", block)

    def test_base_zero_with_bit_8_documented_exception(self) -> None:
        output = convert_source(production_source("{0x00: CB(0x100)}"))
        block = switch_block(output, "target")
        self.assertIn(
            "CB_RESULT_IND_PROD_NO_CHANGE | bitmask(8);", block
        )

    def test_default_value_with_flags(self) -> None:
        output = convert_source(
            production_source("{0x02: CB(0x02)}", default="CB(0x182)")
        )
        block = switch_block(output, "target")
        self.assertIn(
            "return CB_RESULT_IND_PROD_DOUBLE | bitmask(7) | bitmask(8);",
            block,
        )

    def test_preserves_unknown_low_bits(self) -> None:
        output = convert_source(production_source("{0x02: CB(0x112)}"))
        block = switch_block(output, "target")
        self.assertIn(
            "CB_RESULT_IND_PROD_DOUBLE | bitmask(8) | 0x10;", block
        )

    def test_preserves_unknown_high_bits(self) -> None:
        output = convert_source(production_source("{0x0A: CB(0x30A)}"))
        block = switch_block(output, "target")
        self.assertIn(
            "CB_RESULT_IND_PROD_MULTIPLY_BY_8 | bitmask(8) | 0x200;",
            block,
        )

    def test_preserves_multiple_unknown_bits(self) -> None:
        output = convert_source(production_source("{0x02: CB(0x1F2)}"))
        block = switch_block(output, "target")
        self.assertIn(
            "CB_RESULT_IND_PROD_DOUBLE | bitmask(7) | bitmask(8) | "
            "0x10 | 0x20 | 0x40;",
            block,
        )

    def test_unknown_bits_without_documented_flags_keep_numeric(self) -> None:
        for value in (0x10, 0x12, 0x1F):
            with self.subTest(value=value):
                output = convert_source(
                    production_source(f"{{0x02: CB(0x{value:02X})}}")
                )
                block = switch_block(output, "target")
                self.assertIn(f"return {value};", block)
                self.assertNotIn("bitmask(", block)

    def test_non_production_bit_7_not_interpreted(self) -> None:
        output = convert_source(
            production_source("{0x400: CB(0x480)}", callback_ids=(0x28,))
        )
        block = switch_block(output, "target")
        self.assertIn("return 1152;", block)
        self.assertNotIn("bitmask(7)", block)
        self.assertNotIn("CB_RESULT_LOCATION_ALLOW", block)

    def test_non_production_bit_8_not_interpreted(self) -> None:
        output = convert_source(
            production_source("{0x00: CB(0x500)}", callback_ids=(0x37,))
        )
        block = switch_block(output, "target")
        self.assertIn("return 1280;", block)
        self.assertNotIn("bitmask(8)", block)

    def test_build_prod_change_bit_7_not_interpreted(self) -> None:
        output = convert_source(
            production_source("{0x02: CB(0x80)}", callback_ids=(0x15F,))
        )
        block = switch_block(output, "target")
        self.assertIn("return 128;", block)
        self.assertNotIn("bitmask(7)", block)
        self.assertNotIn("CB_RESULT_IND_PROD_NO_CHANGE", block)

    def test_shared_production_and_non_production_keeps_numeric(self) -> None:
        output = convert_source(
            production_source(
                "{0x02: CB(0x102)}", callback_ids=(0x29, 0x37)
            )
        )
        block = switch_block(output, "target")
        self.assertIn("return 258;", block)
        self.assertNotIn("bitmask(8)", block)

    def test_identical_numeric_values_different_callback_contexts(self) -> None:
        source = "\n".join(
            [
                "prod_disp = Switch(feature=INDUSTRY, ref_id=7, "
                "related_scope=False, code='current_callback', "
                "ranges={0x29: prod_target}, default=CB(0))",
                "prod_target = Switch(feature=INDUSTRY, ref_id=8, "
                "related_scope=False, code='build_type', "
                "ranges={0x02: CB(0x102)}, default=CB(0))",
                "cargo_disp = Switch(feature=INDUSTRY, ref_id=9, "
                "related_scope=False, code='current_callback', "
                "ranges={0x37: cargo_target}, default=CB(0))",
                "cargo_target = Switch(feature=INDUSTRY, ref_id=10, "
                "related_scope=False, code='build_type', "
                "ranges={0x02: CB(0x102)}, default=CB(0))",
                "Action3(feature=INDUSTRY, ids=[7], default=prod_disp)",
                "Action3(feature=INDUSTRY, ids=[9], default=cargo_disp)",
            ]
        )
        output = convert_source(source)
        self.assertIn(
            "CB_RESULT_IND_PROD_DOUBLE | bitmask(8);",
            switch_block(output, "prod_target"),
        )
        self.assertIn("return 258;", switch_block(output, "cargo_target"))
        self.assertNotIn("bitmask(8)", switch_block(output, "cargo_target"))

    def test_identical_numeric_values_different_callbacks_get_different_constants(
        self,
    ) -> None:
        source = "\n".join(
            [
                "prod_disp = Switch(feature=INDUSTRY, ref_id=7, "
                "related_scope=False, code='current_callback', "
                "ranges={0x29: prod_target}, default=CB(0))",
                "prod_target = Switch(feature=INDUSTRY, ref_id=8, "
                "related_scope=False, code='build_type', "
                "ranges={0x01: CB(0x01)}, default=CB(0))",
                "found_disp = Switch(feature=INDUSTRY_TILE, ref_id=9, "
                "related_scope=False, code='current_callback', "
                "ranges={0x30: found_target}, default=CB(0))",
                "found_target = Switch(feature=INDUSTRY_TILE, ref_id=10, "
                "related_scope=False, code='build_type', "
                "ranges={0x01: CB(0x01)}, default=CB(0))",
                "Action3(feature=INDUSTRY, ids=[7], default=prod_disp)",
                "Action3(feature=INDUSTRY_TILE, ids=[9], default=found_disp)",
            ]
        )
        output = convert_source(source)
        prod_block = switch_block(output, "prod_target")
        found_block = switch_block(
            output, "found_target", feature="FEAT_INDUSTRYTILES"
        )
        self.assertIn("CB_RESULT_IND_PROD_HALF;", prod_block)
        self.assertIn("CB_RESULT_FOUNDATIONS;", found_block)
        self.assertNotIn("CB_RESULT_FOUNDATIONS", prod_block)
        self.assertIn("CB_RESULT_NO_FOUNDATIONS;", found_block)

    def test_no_callback_context_keeps_numeric(self) -> None:
        source = "\n".join(
            [
                "target = Switch(feature=INDUSTRY, ref_id=8, "
                "related_scope=False, code='build_type', "
                "ranges={0x02: CB(0x102)}, default=CB(0))",
            ]
        )
        output = convert_source(source)
        block = switch_block(output, "target")
        self.assertIn("return 258;", block)
        self.assertNotIn("bitmask(8)", block)

    def test_bitmask_expression_is_formatted(self) -> None:
        output = convert_source(
            production_source("{0x02: CB(0x02 | bitmask(8))}")
        )
        block = switch_block(output, "target")
        self.assertIn("CB_RESULT_IND_PROD_DOUBLE | bitmask(8);", block)

    def test_named_constant_expression_is_formatted(self) -> None:
        output = convert_source(
            production_source(
                "{0x02: CB(CB_RESULT_IND_PROD_DOUBLE | 0x100)}"
            )
        )
        block = switch_block(output, "target")
        self.assertIn("CB_RESULT_IND_PROD_DOUBLE | bitmask(8);", block)

    def test_additive_expression_is_formatted(self) -> None:
        output = convert_source(
            production_source("{0x02: CB(0x02 + 0x100)}")
        )
        block = switch_block(output, "target")
        self.assertIn("CB_RESULT_IND_PROD_DOUBLE | bitmask(8);", block)

    def test_multi_bit_bitmask_expression_is_formatted(self) -> None:
        output = convert_source(
            production_source("{0x00: CB(bitmask(7, 8))}")
        )
        block = switch_block(output, "target")
        self.assertIn(
            "CB_RESULT_IND_PROD_NO_CHANGE | bitmask(7) | bitmask(8);",
            block,
        )

    def test_random_switch_propagates_flags(self) -> None:
        source = "\n".join(
            [
                "rand = RandomSwitch(feature=INDUSTRY, ref_id=5, "
                "groups=[rand_target])",
                "rand_target = Switch(feature=INDUSTRY, ref_id=6, "
                "related_scope=False, code='build_type', "
                "ranges={0x02: CB(0x182)}, default=CB(0))",
                "disp = Switch(feature=INDUSTRY, ref_id=7, "
                "related_scope=False, code='current_callback', "
                "ranges={0x29: rand}, default=CB(0))",
                "Action3(feature=INDUSTRY, ids=[7], default=disp)",
            ]
        )
        output = convert_source(source)
        self.assertIn(
            "CB_RESULT_IND_PROD_DOUBLE | bitmask(7) | bitmask(8);",
            switch_block(output, "rand_target"),
        )

    def test_two_production_callbacks_share_switch(self) -> None:
        output = convert_source(
            production_source(
                "{0x02: CB(0x182)}", callback_ids=(0x29, 0x35)
            )
        )
        block = switch_block(output, "target")
        self.assertIn(
            "CB_RESULT_IND_PROD_DOUBLE | bitmask(7) | bitmask(8);", block
        )

    def test_multi_level_switch_propagates_flags(self) -> None:
        source = "\n".join(
            [
                "disp = Switch(feature=INDUSTRY, ref_id=7, "
                "related_scope=False, code='current_callback', "
                "ranges={0x29: mid}, default=CB(0))",
                "mid = Switch(feature=INDUSTRY, ref_id=8, "
                "related_scope=False, code='build_type', "
                "ranges={1: target}, default=CB(0))",
                "target = Switch(feature=INDUSTRY, ref_id=9, "
                "related_scope=False, code='build_type', "
                "ranges={0x02: CB(0x182)}, default=CB(0))",
                "Action3(feature=INDUSTRY, ids=[7], default=disp)",
            ]
        )
        output = convert_source(source)
        self.assertIn(
            "CB_RESULT_IND_PROD_DOUBLE | bitmask(7) | bitmask(8);",
            switch_block(output, "target"),
        )

    def test_cycle_propagates_flags(self) -> None:
        source = "\n".join(
            [
                "cycle_a = Switch(feature=INDUSTRY, ref_id=11, "
                "related_scope=False, code='build_type', "
                "ranges={0x02: cycle_b}, default=CB(0))",
                "cycle_b = Switch(feature=INDUSTRY, ref_id=12, "
                "related_scope=False, code='build_type', "
                "ranges={0x02: CB(0x182)}, default=CB(0))",
                "disp = Switch(feature=INDUSTRY, ref_id=7, "
                "related_scope=False, code='current_callback', "
                "ranges={0x29: cycle_a}, default=CB(0))",
                "Action3(feature=INDUSTRY, ids=[7], default=disp)",
            ]
        )
        output = convert_source(source)
        self.assertIn(
            "CB_RESULT_IND_PROD_DOUBLE | bitmask(7) | bitmask(8);",
            switch_block(output, "cycle_b"),
        )


if __name__ == "__main__":
    unittest.main()