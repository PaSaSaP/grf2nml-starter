import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from grf2nml.converter import convert



VAR_FORM_SOURCE = """ref_248_1 = Switch(
    feature=INDUSTRY,
    ref_id=248,
    related_scope=False,
    code='var(0x18, shift=0, and=0xff)',
    ranges={12: CB(12)},
    default=CB(0),
)

ref_255_2 = Switch(
    feature=INDUSTRY,
    ref_id=255,
    related_scope=False,
    code='current_callback',
    ranges={
        61: ref_248_1,
    },
    default=CB(0),
)

Action3(
    feature=INDUSTRY,
    wagon_override=False,
    ids=[1],
    maps={},
    default=ref_255_2,
)
"""

def convert_source(source: str, cargo_labels=None) -> str:
    with TemporaryDirectory() as tmp:
        inp = Path(tmp) / "input.py"
        outp = Path(tmp) / "output.nml"
        inp.write_text(source, encoding="utf-8")
        convert(str(inp), str(outp), cargo_labels=cargo_labels)
        return outp.read_text(encoding="utf-8")


# Real case: stop_accept_cargo switch with getbits(extra_callback_info2, 0, 8).
REAL_SOURCE_INDUSTRY = """stop_accept_switch = Switch(
    feature=INDUSTRY,
    related_scope=False,
    code='getbits(extra_callback_info2, 0, 8)',
    ranges={4: fish_switch, 12: pass_switch},
    default=fish_switch,
)

pass_switch = Switch(
    feature=INDUSTRY,
    related_scope=False,
    code='1',
    ranges={},
    default=CB(2),
)

fish_switch = Switch(
    feature=INDUSTRY,
    related_scope=False,
    code='1',
    ranges={},
    default=CB(3),
)

dispatcher = Switch(
    feature=INDUSTRY,
    related_scope=False,
    code='current_callback',
    ranges={61: stop_accept_switch},
    default=fish_switch,
)

Action3(
    feature=INDUSTRY,
    wagon_override=False,
    ids=[1],
    maps={},
    default=dispatcher,
)
"""

# Same real case but with the plural feature spelling "INDUSTRIES".
REAL_SOURCE_INDUSTRIES = """stop_accept_switch = Switch(
    feature=INDUSTRIES,
    related_scope=False,
    code='getbits(extra_callback_info2, 0, 8)',
    ranges={4: fish_switch, 12: pass_switch},
    default=fish_switch,
)

pass_switch = Switch(
    feature=INDUSTRIES,
    related_scope=False,
    code='1',
    ranges={},
    default=CB(2),
)

fish_switch = Switch(
    feature=INDUSTRIES,
    related_scope=False,
    code='1',
    ranges={},
    default=CB(3),
)

dispatcher = Switch(
    feature=INDUSTRIES,
    related_scope=False,
    code='current_callback',
    ranges={61: stop_accept_switch},
    default=fish_switch,
)

Action3(
    feature=INDUSTRIES,
    wagon_override=False,
    ids=[1],
    maps={},
    default=dispatcher,
)
"""

# stop_accept_cargo but with a different expression (LOAD_PERM).
LOAD_PERM_SOURCE = """stop_accept_switch = Switch(
    feature=INDUSTRY,
    related_scope=False,
    code='getbits(LOAD_PERM(0x0), 0, 1)',
    ranges={1: pass_switch},
    default=fish_switch,
)

pass_switch = Switch(
    feature=INDUSTRY,
    related_scope=False,
    code='1',
    ranges={},
    default=CB(2),
)

fish_switch = Switch(
    feature=INDUSTRY,
    related_scope=False,
    code='1',
    ranges={},
    default=CB(3),
)

dispatcher = Switch(
    feature=INDUSTRY,
    related_scope=False,
    code='current_callback',
    ranges={61: stop_accept_switch},
    default=fish_switch,
)

Action3(
    feature=INDUSTRY,
    wagon_override=False,
    ids=[1],
    maps={},
    default=dispatcher,
)
"""

# Different callback (construction_probability) with the same expression.
OTHER_CALLBACK_SOURCE = """stop_accept_switch = Switch(
    feature=INDUSTRY,
    related_scope=False,
    code='getbits(extra_callback_info2, 0, 8)',
    ranges={4: fish_switch, 12: pass_switch},
    default=fish_switch,
)

pass_switch = Switch(
    feature=INDUSTRY,
    related_scope=False,
    code='1',
    ranges={},
    default=CB(2),
)

fish_switch = Switch(
    feature=INDUSTRY,
    related_scope=False,
    code='1',
    ranges={},
    default=CB(3),
)

dispatcher = Switch(
    feature=INDUSTRY,
    related_scope=False,
    code='current_callback',
    ranges={34: stop_accept_switch},
    default=fish_switch,
)

Action3(
    feature=INDUSTRY,
    wagon_override=False,
    ids=[1],
    maps={},
    default=dispatcher,
)
"""

# refit callback (0x163) for general vehicles: var(0x18, shift=0, and=0xff)
REFIT_SOURCE_RV = """refit_switch = Switch(
    feature=RV,
    related_scope=False,
    code='var(0x18, shift=0, and=0xff)',
    ranges={1: pass_switch},
    default=fish_switch,
)

pass_switch = Switch(
    feature=RV,
    related_scope=False,
    code='1',
    ranges={},
    default=CB(2),
)

fish_switch = Switch(
    feature=RV,
    related_scope=False,
    code='1',
    ranges={},
    default=CB(3),
)

dispatcher = Switch(
    feature=RV,
    related_scope=False,
    code='current_callback',
    ranges={355: refit_switch},
    default=fish_switch,
)

Action3(
    feature=RV,
    wagon_override=False,
    ids=[1],
    maps={},
    default=dispatcher,
)
"""

# refit callback (0x163) for general vehicles: getbits(extra_callback_info2, 0, 8)
REFIT_GETBITS_SOURCE_RV = """refit_switch = Switch(
    feature=RV,
    related_scope=False,
    code='getbits(extra_callback_info2, 0, 8)',
    ranges={1: pass_switch},
    default=fish_switch,
)

pass_switch = Switch(
    feature=RV,
    related_scope=False,
    code='1',
    ranges={},
    default=CB(2),
)

fish_switch = Switch(
    feature=RV,
    related_scope=False,
    code='1',
    ranges={},
    default=CB(3),
)

dispatcher = Switch(
    feature=RV,
    related_scope=False,
    code='current_callback',
    ranges={355: refit_switch},
    default=fish_switch,
)

Action3(
    feature=RV,
    wagon_override=False,
    ids=[1],
    maps={},
    default=dispatcher,
)
"""

# refit_cost callback (0x15E) for general vehicles: var(0x10, shift=0, and=0xff)
REFIT_COST_SOURCE_RV = """refit_cost_switch = Switch(
    feature=RV,
    related_scope=False,
    code='var(0x10, shift=0, and=0xff)',
    ranges={1: pass_switch},
    default=fish_switch,
)

pass_switch = Switch(
    feature=RV,
    related_scope=False,
    code='1',
    ranges={},
    default=CB(2),
)

fish_switch = Switch(
    feature=RV,
    related_scope=False,
    code='1',
    ranges={},
    default=CB(3),
)

dispatcher = Switch(
    feature=RV,
    related_scope=False,
    code='current_callback',
    ranges={350: refit_cost_switch},
    default=fish_switch,
)

Action3(
    feature=RV,
    wagon_override=False,
    ids=[1],
    maps={},
    default=dispatcher,
)
"""

# refit_cost callback (0x15E) for general vehicles: getbits(extra_callback_info1, 0, 8)
REFIT_COST_GETBITS_SOURCE_RV = """refit_cost_switch = Switch(
    feature=RV,
    related_scope=False,
    code='getbits(extra_callback_info1, 0, 8)',
    ranges={1: pass_switch},
    default=fish_switch,
)

pass_switch = Switch(
    feature=RV,
    related_scope=False,
    code='1',
    ranges={},
    default=CB(2),
)

fish_switch = Switch(
    feature=RV,
    related_scope=False,
    code='1',
    ranges={},
    default=CB(3),
)

dispatcher = Switch(
    feature=RV,
    related_scope=False,
    code='current_callback',
    ranges={350: refit_cost_switch},
    default=fish_switch,
)

Action3(
    feature=RV,
    wagon_override=False,
    ids=[1],
    maps={},
    default=dispatcher,
)
"""

# Nieprawidłowe feature dla refit: nie powinien być rozpoznawany jako cargo callback.
REFIT_WRONG_FEATURE_SOURCE = """refit_switch = Switch(
    feature=INDUSTRY,
    related_scope=False,
    code='getbits(extra_callback_info2, 0, 8)',
    ranges={1: pass_switch},
    default=fish_switch,
)

pass_switch = Switch(
    feature=INDUSTRY,
    related_scope=False,
    code='1',
    ranges={},
    default=CB(2),
)

fish_switch = Switch(
    feature=INDUSTRY,
    related_scope=False,
    code='1',
    ranges={},
    default=CB(3),
)

dispatcher = Switch(
    feature=INDUSTRY,
    related_scope=False,
    code='current_callback',
    ranges={355: refit_switch},
    default=fish_switch,
)

Action3(
    feature=INDUSTRY,
    wagon_override=False,
    ids=[1],
    maps={},
    default=dispatcher,
)
"""


class VehicleCargoIdSwitchTests(unittest.TestCase):

    def test_convert_maps_refit_var_form(self) -> None:
        output = convert_source(
            REFIT_SOURCE_RV, cargo_labels={1: "PASS", 2: "FISH"}
        )
        self.assertIn(
            "switch(FEAT_ROADVEHS, SELF, cb_refit_switch_veh_refit_switch, getbits(extra_callback_info2, 0, 8))",
            output,
        )
        self.assertIn("PASS:", output)
        self.assertNotIn("    1:", output)

    def test_convert_maps_refit_getbits_form(self) -> None:
        output = convert_source(
            REFIT_GETBITS_SOURCE_RV, cargo_labels={1: "PASS", 2: "FISH"}
        )
        self.assertIn(
            "switch(FEAT_ROADVEHS, SELF, cb_refit_switch_veh_refit_switch, getbits(extra_callback_info2, 0, 8))",
            output,
        )
        self.assertIn("PASS:", output)
        self.assertNotIn("    1:", output)

    def test_convert_maps_refit_cost_var_form(self) -> None:
        output = convert_source(
            REFIT_COST_SOURCE_RV, cargo_labels={1: "PASS", 2: "FISH"}
        )
        self.assertIn(
            "switch(FEAT_ROADVEHS, SELF, cb_refit_cost_switch_veh_refit_cost_switch, getbits(extra_callback_info1, 0, 8))",
            output,
        )
        self.assertIn("PASS:", output)
        self.assertNotIn("    1:", output)

    def test_convert_maps_refit_cost_getbits_form(self) -> None:
        output = convert_source(
            REFIT_COST_GETBITS_SOURCE_RV, cargo_labels={1: "PASS", 2: "FISH"}
        )
        self.assertIn(
            "switch(FEAT_ROADVEHS, SELF, cb_refit_cost_switch_veh_refit_cost_switch, getbits(extra_callback_info1, 0, 8))",
            output,
        )
        self.assertIn("PASS:", output)
        self.assertNotIn("    1:", output)

    def test_convert_without_cargo_table_keeps_numeric_refit_keys(self) -> None:
        output = convert_source(REFIT_SOURCE_RV)
        self.assertIn("    1: cb_refit_switch_veh_pass_switch;", output)
        self.assertNotIn("PASS:", output)

    def test_convert_wrong_feature_keeps_numeric_keys(self) -> None:
        output = convert_source(
            REFIT_WRONG_FEATURE_SOURCE, cargo_labels={1: "PASS"}
        )
        self.assertIn("    1: pass_switch;", output)
        self.assertNotIn("PASS:", output)

    def test_convert_refit_missing_label_keeps_numeric_fallback(self) -> None:
        output = convert_source(
            REFIT_SOURCE_RV, cargo_labels={2: "FISH"}
        )
        self.assertIn("    1: cb_refit_switch_veh_pass_switch;", output)
        self.assertNotIn("FISH:", output)


class StopAcceptCargoSwitchEndToEndTests(unittest.TestCase):

    def test_convert_maps_stop_accept_cargo_range_keys(self) -> None:
        output = convert_source(
            REAL_SOURCE_INDUSTRY, cargo_labels={0x04: "FISH", 0x0C: "PASS"}
        )
        self.assertIn(
            "switch(FEAT_INDUSTRIES, SELF, cb_stop_accept_cargo_switch_ind_stop_accept_switch, getbits(extra_callback_info2, 0, 8))",
            output,
        )
        self.assertIn("FISH:", output)
        self.assertIn("PASS:", output)
        self.assertNotIn("0xC:", output)

    def test_convert_maps_stop_accept_cargo_industries_plural(self) -> None:
        output = convert_source(
            REAL_SOURCE_INDUSTRIES, cargo_labels={0x04: "FISH", 0x0C: "PASS"}
        )
        self.assertIn(
            "switch(FEAT_INDUSTRIES, SELF, cb_stop_accept_cargo_switch_ind_stop_accept_switch, getbits(extra_callback_info2, 0, 8))",
            output,
        )
        self.assertIn("FISH:", output)
        self.assertIn("PASS:", output)
        self.assertNotIn("0xC:", output)

    def test_convert_without_cargo_table_keeps_numeric_keys(self) -> None:
        output = convert_source(REAL_SOURCE_INDUSTRY)
        self.assertIn("    4:", output)
        self.assertIn("    0xC:", output)
        self.assertNotIn("FISH:", output)
        self.assertNotIn("PASS:", output)

    def test_convert_load_perm_keeps_numeric_key(self) -> None:
        output = convert_source(
            LOAD_PERM_SOURCE, cargo_labels={1: "CERE", 0x04: "FISH", 0x0C: "PASS"}
        )
        self.assertIn("    1: cb_stop_accept_cargo_switch_ind_pass_switch;", output)
        self.assertNotIn("CERE:", output)

    def test_convert_other_callback_keeps_numeric_keys(self) -> None:
        output = convert_source(
            OTHER_CALLBACK_SOURCE, cargo_labels={0x04: "FISH", 0x0C: "PASS"}
        )
        self.assertIn("    4: fish_switch;", output)
        self.assertIn("    0xC: cb_construction_probability_switch_ind_pass_switch;", output)
        self.assertNotIn("FISH:", output)
        self.assertNotIn("PASS:", output)

    def test_convert_missing_cargo_entry_keeps_numeric_fallback(self) -> None:
        output = convert_source(
            REAL_SOURCE_INDUSTRY, cargo_labels={0x04: "FISH"}
        )
        self.assertIn("FISH:", output)
        self.assertIn("    0xC:", output)

    def test_convert_var_form_maps_cargo_labels(self) -> None:
        output = convert_source(
            VAR_FORM_SOURCE, cargo_labels={0x0C: "PASS"}
        )
        self.assertIn("PASS:", output)
        self.assertNotIn("0xC:", output)


if __name__ == "__main__":
    unittest.main()
