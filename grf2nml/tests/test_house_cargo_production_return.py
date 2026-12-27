import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from grf2nml.converter import convert


def convert_source(source: str, cargo_labels=None) -> str:
    with TemporaryDirectory() as tmp:
        input_path = Path(tmp) / "input.py"
        output_path = Path(tmp) / "out.nml"
        input_path.write_text(source, encoding="utf-8")
        convert(str(input_path), str(output_path), cargo_labels=cargo_labels)
        return output_path.read_text(encoding="utf-8")


def cargo_production_source(return_value: int) -> str:
    """HOUSE switch used as the cargo_production callback target.

    Callback 0x2E (cargo_production) is wired through an Action3 dispatcher
    so that ref_161_7 receives the ``cargo_production`` callback context.
    """
    return "\n".join(
        [
            "ref_161_7 = Switch(feature=HOUSE, ref_id=161, related_scope=False, "
            "code='getbits(extra_callback_info1, 0, 4)', "
            f"ranges={{0: {return_value}}}, default={return_value})",
            "disp = Switch(feature=HOUSE, ref_id=159, related_scope=False, "
            "code='current_callback', ranges={0x2E: ref_161_7}, default=CB(0))",
            "Action3(feature=HOUSE, wagon_override=False, ids=[1], maps={}, default=disp)",
        ]
    )


def _switch_block(output: str, name: str = "cb_cargo_production_switch_obj_ref_161_7") -> str:
    marker = f"switch(FEAT_HOUSES, SELF, {name},"
    start = output.find(marker)
    if start == -1:
        raise ValueError(f"Switch {name} not found in output")
    end = output.find("\nswitch(", start)
    if end == -1:
        end = len(output)
    return output[start:end]


class HouseCargoProductionReturnTests(unittest.TestCase):

    def test_special_no_more_production_without_cargotable(self) -> None:
        output = convert_source(cargo_production_source(0x20FF))
        block = _switch_block(output)
        self.assertIn("return CB_RESULT_HOUSE_NO_MORE_PRODUCTION;", block)
        self.assertNotIn("return 8447;", block)

    def test_special_no_more_production_with_cargotable(self) -> None:
        output = convert_source(
            cargo_production_source(0x20FF), cargo_labels={0: "COAL"}
        )
        block = _switch_block(output)
        self.assertIn("return CB_RESULT_HOUSE_NO_MORE_PRODUCTION;", block)
        self.assertNotIn("(COAL << 8)", block)

    def test_cargo_value_mapped(self) -> None:
        # (COAL << 8) | 15 == 0x000F == 15
        output = convert_source(
            cargo_production_source(15), cargo_labels={0: "COAL"}
        )
        block = _switch_block(output)
        self.assertIn("return (COAL << 8) | 15;", block)
        self.assertNotIn("return 15;", block)

    def test_various_cargo_ids(self) -> None:
        labels = {0: "COAL", 1: "WATER", 2: "FOOD"}
        for cargo_id, label in labels.items():
            with self.subTest(cargo_id=cargo_id, label=label):
                # (cargo_id << 8) | 7
                value = (cargo_id << 8) | 7
                output = convert_source(
                    cargo_production_source(value), cargo_labels=labels
                )
                block = _switch_block(output)
                self.assertIn(f"return ({label} << 8) | 7;", block)

    def test_amounts_zero_one_fifteen_twofiftyfive(self) -> None:
        labels = {0: "COAL"}
        for amount in (0, 1, 15, 255):
            with self.subTest(amount=amount):
                value = (0 << 8) | amount
                output = convert_source(
                    cargo_production_source(value), cargo_labels=labels
                )
                block = _switch_block(output)
                self.assertIn(f"return (COAL << 8) | {amount};", block)

    def test_unknown_cargo_id_kept_raw(self) -> None:
        # cargo_type 99 is not present in the cargotable; keep the raw number.
        # cargo_type=99 (0x63), amount=15 -> 0x630F == 25359
        output = convert_source(
            cargo_production_source(25359), cargo_labels={0: "COAL"}
        )
        block = _switch_block(output)
        self.assertIn("return 25359;", block)
        self.assertNotIn("(COAL << 8)", block)
        self.assertNotIn("CB_RESULT_HOUSE_NO_MORE_PRODUCTION", block)

    def test_other_callback_context_unaffected(self) -> None:
        # construction_check (0x17) is not cargo_production, so a raw return
        # value stays unchanged even when it equals the special value.
        source = "\n".join(
            [
                "ref_161_7 = Switch(feature=HOUSE, ref_id=161, related_scope=False, "
                "code='getbits(extra_callback_info1, 0, 4)', ranges={0: 8447}, default=8447)",
                "disp = Switch(feature=HOUSE, ref_id=159, related_scope=False, "
                "code='current_callback', ranges={0x17: ref_161_7}, default=CB(0))",
                "Action3(feature=HOUSE, wagon_override=False, ids=[1], maps={}, default=disp)",
            ]
        )
        output = convert_source(source)
        # Find the block that returns 8447 and assert it is not rewritten.
        marker = "return 8447;"
        self.assertIn(marker, output)
        start = output.find(marker)
        block_start = output.rfind("\nswitch(", 0, start)
        if block_start == -1:
            block_start = 0
        block_end = output.find("\nswitch(", start)
        if block_end == -1:
            block_end = len(output)
        block = output[block_start:block_end]
        self.assertNotIn("CB_RESULT_HOUSE_NO_MORE_PRODUCTION", block)

    def test_plain_switch_without_callback_context_unaffected(self) -> None:
        output = convert_source(
            "ref_1 = Switch(feature=HOUSE, ref_id=1, related_scope=False, "
            "code='getbits(extra_callback_info1, 0, 4)', ranges={0: 8447}, default=8447)"
        )
        block = _switch_block(output, name="ref_1")
        self.assertIn("return 8447;", block)
        self.assertNotIn("CB_RESULT_HOUSE_NO_MORE_PRODUCTION", block)


if __name__ == "__main__":
    unittest.main()
