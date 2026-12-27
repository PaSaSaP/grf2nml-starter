"""Regresja rozdzielenia numeracji globalnych zmiennych (VarAction2 vs Action 7/9/D).

Globalne zmienne są dostępne w dwojnej numeracji:

* VarAction2: numer zmiennej podawany bezpośrednio (np. game_mode = 0x12).
* Action 7/9/D: numer powiększony o 0x80 (np. game_mode = 0x92).

Generator powinien rozpoznawać globalną zmienną tylko w przestrzeni
numeracji właściwej dla danego kontekstu akcji. W szczegolnosci numer
VarAction2 0x92 nie moze byc pomylony z game_mode (ktore w VarAction2 ma
numer 0x12, a 0x92 to w kontekscie FEAT_INDUSTRIES zmienna branzy).
"""

import io
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from grf2nml.converter import convert


def convert_source(source: str) -> str:
    with TemporaryDirectory() as tmp:
        input_path = Path(tmp) / "input.py"
        output_path = Path(tmp) / "output.nml"
        input_path.write_text(source, encoding="utf-8")
        captured = io.StringIO()
        old_stdout = sys.stdout
        sys.stdout = captured
        try:
            convert(str(input_path), str(output_path))
        finally:
            sys.stdout = old_stdout
        return output_path.read_text(encoding="utf-8")


def switch_source(code: str, feature: str = "FEAT_INDUSTRIES") -> str:
    return (
        f"ref_1 = Switch(feature={feature}, ref_id=1, related_scope=False, "
        f"code={code!r}, ranges={{0: 1}}, default=1)"
    )


class GlobalVariableNumberingTests(unittest.TestCase):

    def test_varaction2_0x92_is_not_game_mode(self) -> None:
        # VarAction2 z numerem 0x92 w kontekscie FEAT_INDUSTRIES to zmienna
        # branzy, a nie game_mode (game_mode w VarAction2 ma numer 0x12).
        output = convert_source(switch_source("var(0x92)", "FEAT_INDUSTRIES"))
        self.assertIn("var[0x92, 0, 0xFFFFFFFF]", output)
        self.assertNotIn("game_mode", output)

    def test_varaction2_0x12_is_game_mode(self) -> None:
        # VarAction2: numer 0x12 to game_mode.
        output = convert_source(switch_source("var(0x12)", "FEAT_INDUSTRIES"))
        self.assertIn("game_mode", output)

    def test_action79_0x92_is_game_mode(self) -> None:
        # Action 7/9/D: numer 0x92 (0x80 + 0x12) nadal rozpoznaje game_mode.
        output = convert_source(switch_source("var(0x92)", "FEAT_GLOBALVARS"))
        self.assertIn("game_mode", output)

    def test_action79_regular_grf_params_unchanged(self) -> None:
        # Zwykłe parametry GRF (0x7F) zachowują dotychczasowe zachowanie.
        output = convert_source(
            switch_source("var[0x7F, 0, 0xFF, 0]", "FEAT_INDUSTRIES")
        )
        self.assertIn("getbits(param[0x00], 0, 8)", output)

    def test_other_globals_both_numbering_spaces(self) -> None:
        # Pozostałe globalne zmienne mapują się poprawnie w obu przestrzeniach
        # numeracji tam, gdzie są dostępne.
        cases = (
            ("var(0x02)", "current_month"),
            ("var(0x82)", "current_month"),
            ("var(0x03)", "climate"),
            ("var(0x83)", "climate"),
            ("var(0x12)", "game_mode"),
            ("var(0x92)", "game_mode"),
            ("var(0x23)", "current_date"),
            ("var(0xA3)", "current_date"),
        )
        for code, expected_name in cases:
            with self.subTest(code=code):
                output = convert_source(switch_source(code, "FEAT_GLOBALVARS"))
                self.assertIn(expected_name, output)

    def test_same_number_different_context(self) -> None:
        # Identyczna wartość liczbowa nie jest automatycznie tym samym
        # globalnym parametrem w różnych kontekstach.
        industry_output = convert_source(
            switch_source("var(0x92)", "FEAT_INDUSTRIES")
        )
        self.assertIn("var[0x92, 0, 0xFFFFFFFF]", industry_output)
        self.assertNotIn("game_mode", industry_output)

        global_output = convert_source(
            switch_source("var(0x92)", "FEAT_GLOBALVARS")
        )
        self.assertIn("game_mode", global_output)

    def test_varaction2_0x82_is_not_current_month(self) -> None:
        # 0x82 to numer Action 7/9/D; w kontekscie VarAction2 (FEAT_INDUSTRIES)
        # nie powinien byc rozpozany jako current_month.
        output = convert_source(switch_source("var(0x82)", "FEAT_INDUSTRIES"))
        self.assertNotIn("current_month", output)
        self.assertIn("var[0x82, 0, 0xFFFFFFFF]", output)


class GlobalVariableLogicalMaskTests(unittest.TestCase):

    def test_climate_nibble_maps_in_house_switch(self) -> None:
        source = (
            "ref_8_1 = Switch(\n"
            "    feature=HOUSE,\n"
            "    ref_id=8,\n"
            "    related_scope=False,\n"
            "    code='var(0x03, shift=0, and=0xf)',\n"
            "    ranges={2: ref_6_1},\n"
            "    default=ref_3_9,\n"
            ")\n"
        )
        output = convert_source(source)
        self.assertIn(
            "switch(FEAT_HOUSES, SELF, ref_8_1, climate) {\n"
            "    CLIMATE_TROPIC: ref_6_1;\n"
            "    ref_3_9;\n"
            "}",
            output,
        )
        self.assertNotIn("var[0x3", output)

    def test_climate_partial_slice_stays_raw(self) -> None:
        output = convert_source(
            switch_source("var(0x03, 0, 0x7F)", "FEAT_HOUSES")
        )
        self.assertIn("var[0x3, 0, 0x7F]", output)
        self.assertNotIn("climate", output)

    def test_climate_shift_is_not_dropped(self) -> None:
        output = convert_source(
            switch_source("var(0x03, 4, 0xF)", "FEAT_HOUSES")
        )
        self.assertIn("var[0x3, 4, 0xF]", output)
        self.assertNotIn("climate", output)

    def test_climate_full_width_maps_in_both_numbering_spaces(self) -> None:
        cases = (
            ("FEAT_HOUSES", "var(0x03, 0, 0xFF)", "climate"),
            ("FEAT_HOUSES", "var(0x03, 0, 0xFFFFFFFF)", "climate"),
            ("FEAT_GLOBALVARS", "var(0x83, 0, 0xF)", "climate"),
        )
        for feature, code, expected in cases:
            with self.subTest(feature=feature, code=code):
                output = convert_source(switch_source(code, feature))
                self.assertIn(f", {expected})", output)
                self.assertNotIn("var[0x", output)

    def test_climate_numbering_spaces_distinguish_0x03_and_0x83(self) -> None:
        houses = convert_source(
            switch_source("var(0x83, 0, 0xF)", "FEAT_HOUSES")
        )
        self.assertIn("var[0x83, 0, 0xF]", houses)
        self.assertNotIn("climate", houses)

        global_vars = convert_source(
            switch_source("var(0x83, 0, 0xF)", "FEAT_GLOBALVARS")
        )
        self.assertIn(", climate)", global_vars)

    def test_existing_global_variable_mappings_still_work(self) -> None:
        code = (
            "var(0x02, 0, 0xFF) + var(0x02, 8, 0x1F) + "
            "var(0x02, 15, 1) + var(0x02, 16, 0x1FF) + "
            "var(0x82, 0, 0xFF) + var(0x82, 8, 0x1F) + "
            "var(0x06, 4, 1) + var(0x86, 4, 1) + "
            "var(0x0A, 0, 0xFFFF) + var(0x0B, 0, 0xFFFFFFFF)"
        )
        output = convert_source(switch_source(code, "FEAT_GLOBALVARS"))
        for name in (
            "current_month",
            "current_day_of_month",
            "is_leapyear",
            "current_day_of_year",
            "traffic_side",
            "animation_counter",
            "ttdpatch_version",
        ):
            self.assertIn(name, output)
        self.assertNotIn("var[0x", output)


class GlobalVariableClimateAndYearTests(unittest.TestCase):

    def test_current_year_offset_basic(self) -> None:
        output = convert_source(
            switch_source("var(0x01, 0, 0xFF)", "FEAT_HOUSES")
        )
        self.assertIn("((current_year - 1920) & 0xFF)", output)
        self.assertNotIn("var[0x1", output)

    def test_current_year_offset_shift(self) -> None:
        output = convert_source(
            switch_source("var(0x01, 8, 0xFF)", "FEAT_HOUSES")
        )
        self.assertIn("(((current_year - 1920) >> 8) & 0xFF)", output)
        self.assertNotIn("var[0x1", output)

    def test_current_year_offset_mask(self) -> None:
        output = convert_source(
            switch_source("var(0x01, 0, 0x0F)", "FEAT_HOUSES")
        )
        self.assertIn("((current_year - 1920) & 0xF)", output)
        self.assertNotIn("var[0x1", output)

    def test_current_year_offset_full_mask(self) -> None:
        output = convert_source(
            switch_source("var(0x01, 0, 0xFFFFFFFF)", "FEAT_HOUSES")
        )
        self.assertIn("(current_year - 1920)", output)
        self.assertNotIn("var[0x1", output)

    def test_current_year_offset_bare(self) -> None:
        output = convert_source(
            switch_source("var(0x01)", "FEAT_HOUSES")
        )
        self.assertIn("(current_year - 1920)", output)
        self.assertNotIn("var[0x1", output)

    def test_current_year_offset_numbering_spaces(self) -> None:
        houses = convert_source(
            switch_source("var(0x81, 0, 0xFF)", "FEAT_HOUSES")
        )
        self.assertIn("var[0x81, 0, 0xFF]", houses)
        self.assertNotIn("current_year", houses)

        global_vars = convert_source(
            switch_source("var(0x81, 0, 0xFF)", "FEAT_GLOBALVARS")
        )
        self.assertIn("((current_year - 1920) & 0xFF)", global_vars)

    def test_current_year_native_still_maps(self) -> None:
        output = convert_source(
            switch_source("var(0x24, 0, 0xFFFFFFFF)", "FEAT_GLOBALVARS")
        )
        self.assertIn("current_year", output)
        self.assertNotIn("var[0x24", output)

    def test_climate_constants_in_ranges(self) -> None:
        source = (
            "ref_9 = Switch(\n"
            "    feature=HOUSE,\n"
            "    ref_id=9,\n"
            "    related_scope=False,\n"
            "    code='var(0x03, shift=0, and=0xf)',\n"
            "    ranges={0: ref_0, 1: ref_1, 2: ref_2, 3: ref_3},\n"
            "    default=ref_default,\n"
            ")\n"
        )
        output = convert_source(source)
        self.assertIn("CLIMATE_TEMPERATE: ref_0;", output)
        self.assertIn("CLIMATE_ARCTIC: ref_1;", output)
        self.assertIn("CLIMATE_TROPIC: ref_2;", output)
        self.assertIn("CLIMATE_TOYLAND: ref_3;", output)
        self.assertIn("ref_default;", output)
        self.assertNotIn("    0: ref_0;", output)
        self.assertNotIn("    1: ref_1;", output)
        self.assertNotIn("    2: ref_2;", output)
        self.assertNotIn("    3: ref_3;", output)

    def test_climate_constants_not_applied_to_other_switches(self) -> None:
        output = convert_source(
            switch_source("1", "FEAT_GLOBALVARS")
        )
        # Use a non-optimizable switch to verify numeric keys survive.
        source = (
            "ref_1 = Switch(\n"
            "    feature=FEAT_GLOBALVARS, ref_id=1, related_scope=False,\n"
            "    code='1', ranges={0: 10, 1: 20}, default=30)\n"
        )
        output = convert_source(source)
        self.assertIn("    0: return 10;", output)
        self.assertIn("    1: return 20;", output)
        self.assertNotIn("CLIMATE_", output)


if __name__ == "__main__":
    unittest.main()
