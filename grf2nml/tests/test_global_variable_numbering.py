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


if __name__ == "__main__":
    unittest.main()
