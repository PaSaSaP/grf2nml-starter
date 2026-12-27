import ast
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from grf2nml.parser import Node, parse_file

from grf2nml.converter import _explore_produce_256_ticks, convert
from grf2nml.generator import (
    generate_industry_production_callback,
    generate_node,
)
from grf2nml.generator.references import build_action2_maps


def make_define(source: str) -> Node:
    call = ast.parse(source).body[0].value
    return Node("Define", None, call, 1, source)

def make_node(source: str, line: int = 1) -> Node:
    statement = ast.parse(source).body[0]
    if isinstance(statement, ast.Assign):
        name = statement.targets[0].id
        call = statement.value
    else:
        name = None
        call = statement.value
    return Node(call.func.id, name, call, line, source)

class GenerateIndustryTileDefineTests(unittest.TestCase):

    def test_maps_zero_industry_production_callback(self) -> None:
        call = ast.parse(
            "IndustryProductionCallback(version=0, inputs=[0, 0, 0], "
            "outputs=[0, 0], do_again=0)"
        ).body[0].value
        node = Node(
            "IndustryProductionCallback",
            None,
            call,
            1402,
            "IndustryProductionCallback(...)",
        )

        output = generate_industry_production_callback(node)

        self.assertEqual(
            output.strip(),
            "produce(industry_production_callback_1402,\n    [],\n    []\n)",
        )
        self.assertNotIn("CARGO_INPUT_1", output)
        self.assertNotIn("CARGO_INPUT_2", output)
        self.assertNotIn("CARGO_INPUT_3", output)
        self.assertNotIn("CARGO_OUTPUT_1", output)
        self.assertNotIn("CARGO_OUTPUT_2", output)
        self.assertNotIn("    0)", output)
        self.assertTrue(output.startswith("produce("))
        self.assertNotIn('"CARGO_INPUT_1"', output)
        self.assertNotIn("IndustryProductionCallback version", output)
        self.assertNotIn("TODO", output)

    def test_maps_version_zero_fixed_cargo_with_placeholders(self) -> None:
        call = ast.parse(
            "IndustryProductionCallback(version=0, inputs=[64, 0, 0], "
            "outputs=[0, 0], do_again=2)"
        ).body[0].value
        node = Node(
            "IndustryProductionCallback",
            "industry_prod_cb",
            call,
            1405,
            "IndustryProductionCallback(...)",
        )

        output = generate_industry_production_callback(node)

        self.assertEqual(
            output.strip(),
            "produce(industry_prod_cb,\n"
            "    [CARGO_INPUT_1: 64;],\n"
            "    [],\n"
            "    2)",
        )
        self.assertNotIn("CARGO_INPUT_2", output)
        self.assertNotIn("CARGO_INPUT_3", output)
        self.assertNotIn("CARGO_OUTPUT_1", output)
        self.assertNotIn("CARGO_OUTPUT_2", output)
        self.assertTrue(output.startswith("produce("))
        self.assertNotIn('"CARGO_INPUT_1"', output)
        self.assertNotIn("IndustryProductionCallback version", output)
        self.assertNotIn("TODO", output)

    def test_maps_version_two_industry_production_callback(self) -> None:
        call = ast.parse(
            "IndustryProductionCallback(version=2, "
            "inputs=[(1, 3)], outputs=[(2, 4)], do_again=5)"
        ).body[0].value
        node = Node(
            "IndustryProductionCallback",
            "industry_prod_cb",
            call,
            1403,
            "IndustryProductionCallback(...)",
        )

        output = generate_industry_production_callback(node)

        self.assertNotIn("IndustryProductionCallback version", output)
        self.assertIn("produce(industry_prod_cb,", output)
        self.assertIn("CARGO_0x01: LOAD_TEMP(0x03);", output)
        self.assertIn("CARGO_0x02: LOAD_TEMP(0x04);", output)
        self.assertIn("LOAD_TEMP(0x05)", output)

    def test_maps_version_one_industry_production_callback_register_stubs(self) -> None:
        call = ast.parse(
            "IndustryProductionCallback(version=1, "
            "inputs=[0, 1, 2], outputs=[3, 4], do_again=5)"
        ).body[0].value
        node = Node(
            "IndustryProductionCallback",
            "industry_prod_cb",
            call,
            1404,
            "IndustryProductionCallback(...)",
        )

        output = generate_industry_production_callback(node)

        self.assertIn(
            "CARGO_INPUT_1: LOAD_TEMP(0x00);",
            output,
        )
        self.assertIn(
            "CARGO_INPUT_2: LOAD_TEMP(0x01);",
            output,
        )
        self.assertIn(
            "CARGO_INPUT_3: LOAD_TEMP(0x02);",
            output,
        )
        self.assertIn(
            "CARGO_OUTPUT_1: LOAD_TEMP(0x03);",
            output,
        )
        self.assertIn(
            "CARGO_OUTPUT_2: LOAD_TEMP(0x04);",
            output,
        )
        self.assertIn("LOAD_TEMP(0x05))", output)
        self.assertIn("CARGO_OUTPUT_2: LOAD_TEMP(0x04);],", output)
        self.assertTrue(output.startswith("produce("))
        self.assertNotIn(", LOAD_TEMP", output)
        self.assertNotIn('"CARGO_INPUT_1"', output)
        self.assertNotIn("IndustryProductionCallback version", output)
        self.assertNotIn("TODO", output)

    def test_version_zero_and_one_placeholders_are_not_replaced_by_cargo_table(
        self,
    ) -> None:
        v0 = make_node(
            "IndustryProductionCallback(version=0, inputs=[64, 0, 0], "
            "outputs=[0, 0], do_again=2)"
        )
        output0 = generate_industry_production_callback(
            v0, cargo_labels={64: "COAL", 0: "UNKNOWN"}
        )
        # Bez acceptance_cargo_ids nie można mapować pozycji na ładunki,
        # więc używamy placeholdera CARGO_INPUT_1.
        self.assertEqual(
            output0.strip(),
            "produce(industry_production_callback_1,\n"
            "    [CARGO_INPUT_1: 64;],\n"
            "    [],\n"
            "    2)",
        )
        self.assertNotIn("COAL", output0)
        self.assertNotIn("UNKNOWN", output0)

        v1 = make_node(
            "IndustryProductionCallback(version=1, inputs=[0, 1, 2], "
            "outputs=[3, 4], do_again=5)"
        )
        output1 = generate_industry_production_callback(
            v1,
            cargo_labels={
                0: "COAL",
                1: "WOOD",
                2: "IRON",
                3: "GOLD",
                4: "DIAMOND",
            },
        )
        self.assertIn("CARGO_INPUT_1: LOAD_TEMP(0x00);", output1)
        self.assertIn("CARGO_OUTPUT_2: LOAD_TEMP(0x04);", output1)
        self.assertNotIn("COAL", output1)
        self.assertNotIn("WOOD", output1)
        self.assertNotIn("IRON", output1)
        self.assertNotIn("GOLD", output1)
        self.assertNotIn("DIAMOND", output1)

    def test_version_zero_with_acceptance_cargo_ids(self) -> None:
        """Wersja 0 z acceptance_cargo_ids: pozycje mapowane na ładunki."""
        call = ast.parse(
            "IndustryProductionCallback(version=0, ref_id=0, "
            "inputs=[64, 32, 0], outputs=[16, 0], do_again=0)"
        ).body[0].value
        node = Node(
            "IndustryProductionCallback",
            "ref_0_6",
            call,
            1,
            "IndustryProductionCallback(...)",
        )
        output = generate_industry_production_callback(
            node,
            acceptance_cargo_ids=[12, 4],
            production_cargo_ids=[12],
            cargo_labels={0x0C: "PASS", 0x04: "FISH"},
        )
        # inputs=[64, 32, 0]: PASS: 64, FISH: 32, slot 3 pominięty (0)
        # outputs=[16, 0]: PASS: 16, slot 2 pominięty (0)
        # do_again=0: pominięty
        self.assertEqual(
            output.strip(),
            "produce(ref_0_6,\n"
            "    [PASS: 64; FISH: 32;],\n"
            "    [PASS: 16;]\n"
            ")",
        )
        self.assertNotIn("CARGO_INPUT_3", output)

    def test_version_zero_with_production_cargo_ids_only(self) -> None:
        """Wersja 0 z wyłącznie production_cargo_ids."""
        call = ast.parse(
            "IndustryProductionCallback(version=0, ref_id=0, "
            "inputs=[0, 0, 0], outputs=[100, 50], do_again=1)"
        ).body[0].value
        node = Node(
            "IndustryProductionCallback",
            "ref_0_6",
            call,
            1,
            "IndustryProductionCallback(...)",
        )
        output = generate_industry_production_callback(
            node,
            production_cargo_ids=[4, 12],
            cargo_labels={0x04: "FISH", 0x0C: "PASS"},
        )
        # inputs wszystkie 0 → pusta lista consume
        # outputs=[100, 50]: FISH: 100, PASS: 50
        # do_again=1 → uwzględniony
        self.assertEqual(
            output.strip(),
            "produce(ref_0_6,\n"
            "    [],\n"
            "    [FISH: 100; PASS: 50;],\n"
            "    1)",
        )

    def test_version_zero_negative_amount_increases_cargo(self) -> None:
        """Wersja 0 z ujemną wartością subtract-in (zwiększa oczekujący ładunek)."""
        call = ast.parse(
            "IndustryProductionCallback(version=0, ref_id=0, "
            "inputs=[-64, 0, 0], outputs=[0, 0], do_again=0)"
        ).body[0].value
        node = Node(
            "IndustryProductionCallback",
            "ref_0_6",
            call,
            1,
            "IndustryProductionCallback(...)",
        )
        output = generate_industry_production_callback(
            node,
            acceptance_cargo_ids=[12],
            cargo_labels={0x0C: "PASS"},
        )
        # Ujemna wartość -64 jest zachowywana (zwiększa oczekujący ładunek)
        self.assertEqual(
            output.strip(),
            "produce(ref_0_6,\n    [PASS: -64;],\n    []\n)",
        )

    def test_version_zero_do_again_omitted_when_zero(self) -> None:
        """Wersja 0: do_again=0 nie generuje trzeciego argumentu."""
        call = ast.parse(
            "IndustryProductionCallback(version=0, ref_id=0, "
            "inputs=[0], outputs=[0], do_again=0)"
        ).body[0].value
        node = Node(
            "IndustryProductionCallback",
            "ref_0_6",
            call,
            1,
            "IndustryProductionCallback(...)",
        )
        output = generate_industry_production_callback(node)
        self.assertEqual(
            output.strip(),
            "produce(ref_0_6,\n    [],\n    []\n)",
        )
        self.assertNotIn("1)", output)
        self.assertNotIn("2)", output)

    def test_version_zero_do_again_included_when_nonzero(self) -> None:
        """Wersja 0: do_again!=0 generuje trzeci argument jako wartość literałową."""
        call = ast.parse(
            "IndustryProductionCallback(version=0, ref_id=0, "
            "inputs=[0], outputs=[0], do_again=1)"
        ).body[0].value
        node = Node(
            "IndustryProductionCallback",
            "ref_0_6",
            call,
            1,
            "IndustryProductionCallback(...)",
        )
        output = generate_industry_production_callback(node)
        self.assertEqual(
            output.strip(),
            "produce(ref_0_6,\n    [],\n    [],\n    1)",
        )

    def test_version_one_regression_keeps_register_semantics(self) -> None:
        """Wersja 1 zachowuje dotychczasowe działanie (numery rejestrów)."""
        call = ast.parse(
            "IndustryProductionCallback(version=1, ref_id=1, "
            "inputs=[0], outputs=[3, 4], do_again=5)"
        ).body[0].value
        node = Node(
            "IndustryProductionCallback",
            "ref_1_1",
            call,
            1,
            "IndustryProductionCallback(...)",
        )
        output = generate_industry_production_callback(
            node,
            cargo_labels={0x04: "FISH", 0x0C: "PASS"},
            production_cargo_ids=[4, 12],
            acceptance_cargo_ids=[12],
        )
        self.assertEqual(
            output.strip(),
            "produce(ref_1_1,\n"
            "    [PASS: LOAD_TEMP(0x00);],\n"
            "    [FISH: LOAD_TEMP(0x03); PASS: LOAD_TEMP(0x04);],\n"
            "    LOAD_TEMP(0x05))",
        )
        self.assertNotIn("CARGO_INPUT_1", output)
        self.assertNotIn("CARGO_OUTPUT_1", output)


class IndustryProductionCallbackCargoLabelTests(unittest.TestCase):
    """Cargo labeling for produce() from industry acceptance/production cargo."""

    def _make_callback_node(self, source: str, name: str = "ref_1_1") -> Node:
        call = ast.parse(source).body[0].value
        return Node("IndustryProductionCallback", name, call, 1, source)

    def test_version_one_cargo_table_labels_inputs_and_outputs(self) -> None:
        """Przykład z zadania: acceptance_cargo=4294967052 ([PASS]),
        production_cargo=3076 ([FISH, PASS])."""
        node = self._make_callback_node(
            "IndustryProductionCallback(version=1, inputs=[0], outputs=[3, 4], do_again=5)",
        )
        output = generate_industry_production_callback(
            node,
            cargo_labels={0x04: "FISH", 0x0C: "PASS"},
            production_cargo_ids=[4, 12],
            acceptance_cargo_ids=[12],
        )
        expected = (
            "produce(ref_1_1,\n"
            "    [PASS: LOAD_TEMP(0x00);],\n"
            "    [FISH: LOAD_TEMP(0x03); PASS: LOAD_TEMP(0x04);],\n"
            "    LOAD_TEMP(0x05))"
        )
        self.assertEqual(output.strip(), expected)
        self.assertNotIn("CARGO_INPUT_1", output)
        self.assertNotIn("CARGO_OUTPUT_1", output)
        self.assertNotIn("CARGO_OUTPUT_2", output)

    def test_version_one_numeric_fallback_without_cargo_table(self) -> None:
        """Bez tabeli cargo używane są numeryczne identyfikatory CARGO_0xXX."""
        node = self._make_callback_node(
            "IndustryProductionCallback(version=1, inputs=[0], outputs=[3, 4], do_again=5)",
        )
        output = generate_industry_production_callback(
            node,
            cargo_labels=None,
            production_cargo_ids=[4, 12],
            acceptance_cargo_ids=[12],
        )
        self.assertIn("CARGO_0x0C: LOAD_TEMP(0x00);", output)
        self.assertIn("CARGO_0x04: LOAD_TEMP(0x03);", output)
        self.assertIn("CARGO_0x0C: LOAD_TEMP(0x04);", output)
        self.assertNotIn("CARGO_INPUT_1", output)
        self.assertNotIn("CARGO_OUTPUT_1", output)

    def test_version_one_multiple_inputs_and_outputs(self) -> None:
        """Wiele ładunków wejściowych i wyjściowych z poprawną kolejnością."""
        node = self._make_callback_node(
            "IndustryProductionCallback(version=1, inputs=[0, 1, 2], outputs=[3, 4], do_again=5)",
        )
        output = generate_industry_production_callback(
            node,
            cargo_labels={0x01: "COAL", 0x02: "WOOD", 0x03: "IRON", 0x04: "GOLD", 0x05: "DIAMOND"},
            production_cargo_ids=[4, 5],
            acceptance_cargo_ids=[1, 2, 3],
        )
        self.assertIn("COAL: LOAD_TEMP(0x00);", output)
        self.assertIn("WOOD: LOAD_TEMP(0x01);", output)
        self.assertIn("IRON: LOAD_TEMP(0x02);", output)
        self.assertIn("GOLD: LOAD_TEMP(0x03);", output)
        self.assertIn("DIAMOND: LOAD_TEMP(0x04);", output)
        self.assertIn("LOAD_TEMP(0x05))", output)

    def test_version_one_partial_cargo_ids_skips_slots_without_cargo(self) -> None:
        """Gdy identyfikatorów cargo jest mniej niż slotów, sloty bez
        identyfikatora są pomijane (nie zostawiane jako anonimowe placeholders)."""
        node = self._make_callback_node(
            "IndustryProductionCallback(version=1, inputs=[0, 1, 2], outputs=[3, 4], do_again=5)",
        )
        output = generate_industry_production_callback(
            node,
            cargo_labels={0x01: "COAL"},
            production_cargo_ids=[4],
            acceptance_cargo_ids=[1],
        )
        self.assertIn("COAL: LOAD_TEMP(0x00);", output)
        self.assertNotIn("CARGO_INPUT_2", output)
        self.assertNotIn("CARGO_INPUT_3", output)
        self.assertIn("CARGO_0x04: LOAD_TEMP(0x03);", output)
        self.assertNotIn("CARGO_OUTPUT_2", output)

    def test_version_one_load_temp_register_order_preserved(self) -> None:
        """Rejestry LOAD_TEMP zachowują kolejność z inputs/outputs/do_again."""
        node = self._make_callback_node(
            "IndustryProductionCallback(version=1, inputs=[5, 6], outputs=[7, 8], do_again=9)",
        )
        output = generate_industry_production_callback(
            node,
            cargo_labels={0x01: "COAL", 0x02: "WOOD", 0x03: "IRON", 0x04: "GOLD"},
            production_cargo_ids=[3, 4],
            acceptance_cargo_ids=[1, 2],
        )
        self.assertIn("COAL: LOAD_TEMP(0x05);", output)
        self.assertIn("WOOD: LOAD_TEMP(0x06);", output)
        self.assertIn("IRON: LOAD_TEMP(0x07);", output)
        self.assertIn("GOLD: LOAD_TEMP(0x08);", output)
        self.assertIn("LOAD_TEMP(0x09))", output)

    def test_version_one_no_cargo_ids_uses_placeholders_when_no_industries(self) -> None:
        """Bez identyfikatorów cargo i bez branż — zachowanie wsteczne (CARGO_INPUT_1)."""
        node = self._make_callback_node(
            "IndustryProductionCallback(version=1, inputs=[0], outputs=[3, 4], do_again=5)",
        )
        output = generate_industry_production_callback(node)
        self.assertIn("CARGO_INPUT_1: LOAD_TEMP(0x00);", output)
        self.assertIn("CARGO_OUTPUT_1: LOAD_TEMP(0x03);", output)
        self.assertIn("CARGO_OUTPUT_2: LOAD_TEMP(0x04);", output)
        self.assertNotIn("TODO", output)

    def test_version_one_industry_present_but_unlinked_generates_todo(self) -> None:
        """Branże istnieją w pliku, ale powiązanie nie jest jednoznaczne → TODO."""
        node = self._make_callback_node(
            "IndustryProductionCallback(version=1, inputs=[0], outputs=[3, 4], do_again=5)",
        )
        output = generate_industry_production_callback(
            node,
            cargo_labels={0x04: "FISH", 0x0C: "PASS"},
            production_cargo_ids=None,
            acceptance_cargo_ids=None,
            industry_present=True,
        )
        self.assertIn("TODO", output)
        self.assertIn("Cannot determine", output)
        self.assertIn("CARGO_INPUT_1: LOAD_TEMP(0x00);", output)
        self.assertIn("CARGO_OUTPUT_1: LOAD_TEMP(0x03);", output)

    def test_unique_industry_missing_cargo_data_todo(self) -> None:
        """Jednoznaczne powiązanie bez danych cargo daje szczegółowy TODO."""
        node = self._make_callback_node(
            "IndustryProductionCallback(version=1, inputs=[0], outputs=[3], do_again=5)",
            "cb",
        )
        diagnostics = {
            "callbacks": {
                "cb": {
                    "industries": {30: ["switch", "cb"]},
                    "reason": "unique",
                }
            },
            "industry_to_callback_paths": {30: {"cb": ["switch", "cb"]}},
            "industry_unresolved": {},
        }
        output = generate_industry_production_callback(
            node,
            cargo_labels={0x04: "FISH", 0x0C: "PASS"},
            production_cargo_ids=None,
            acceptance_cargo_ids=None,
            industry_present=True,
            industry_id=30,
            production_callback_diagnostics=diagnostics,
        )
        self.assertIn("Industry 30 links uniquely to production callback 'cb'", output)
        self.assertIn("path [switch, cb]", output)
        self.assertIn("no acceptance_cargo data", output)
        self.assertIn("no production_cargo data", output)
        self.assertIn("cannot map its input cargo register", output)
        self.assertIn("cannot map its output cargo register", output)

    def test_unique_industry_partial_cargo_ids_todo_only_for_missing_side(
        self,
    ) -> None:
        """Brak tylko jednej strony cargo: input jest mapowany, output ma TODO."""
        node = self._make_callback_node(
            "IndustryProductionCallback(version=1, inputs=[0], outputs=[3, 4], do_again=5)",
            "cb",
        )
        diagnostics = {
            "callbacks": {
                "cb": {
                    "industries": {30: ["switch", "cb"]},
                    "reason": "unique",
                }
            },
            "industry_to_callback_paths": {30: {"cb": ["switch", "cb"]}},
            "industry_unresolved": {},
            "callback_ref_ids": {"cb": 1},
        }
        output = generate_industry_production_callback(
            node,
            cargo_labels={0x04: "FISH", 0x0C: "PASS"},
            production_cargo_ids=None,
            acceptance_cargo_ids=[12],
            industry_present=True,
            industry_id=30,
            production_callback_diagnostics=diagnostics,
        )
        self.assertIn("PASS: LOAD_TEMP(0x00);", output)
        self.assertNotIn("no acceptance_cargo data", output)
        self.assertIn("no production_cargo data", output)
        self.assertIn("cb (ref_id=0x1)", output)

    def test_version_two_cargo_table_labels_pairs(self) -> None:
        """Wersja 2 używa etykiet z tabeli cargo dla par (cargo_id, register)."""
        node = self._make_callback_node(
            "IndustryProductionCallback(version=2, inputs=[(12, 0)], outputs=[(4, 3), (12, 4)], do_again=5)",
        )
        output = generate_industry_production_callback(
            node,
            cargo_labels={0x04: "FISH", 0x0C: "PASS"},
        )
        self.assertIn("PASS: LOAD_TEMP(0x00);", output)
        self.assertIn("FISH: LOAD_TEMP(0x03);", output)
        self.assertIn("PASS: LOAD_TEMP(0x04);", output)
        self.assertNotIn("CARGO_0x", output)


class IndustryProductionCallbackMultiIndustryTests(unittest.TestCase):
    """Wiele branż — danej branży nie mogą dostać się dane callbacku innej."""

    def _make_callback_node(self, source: str, name: str) -> Node:
        call = ast.parse(source).body[0].value
        return Node("IndustryProductionCallback", name, call, 1, source)

    def test_multiple_industries_no_cross_contamination(self) -> None:
        """Dwa callbacky produkcji powiązane z dwiema różnymi branżami."""
        cb_30 = self._make_callback_node(
            "IndustryProductionCallback(version=1, inputs=[0], outputs=[3, 4], do_again=5)",
            "cb_30",
        )
        cb_31 = self._make_callback_node(
            "IndustryProductionCallback(version=1, inputs=[1], outputs=[5], do_again=6)",
            "cb_31",
        )
        industry_cargos = {
            30: {"production_cargo_ids": [4, 12], "acceptance_cargo_ids": [12]},
            31: {"production_cargo_ids": [1], "acceptance_cargo_ids": [2]},
        }
        name_to_industry = {"cb_30": 30, "cb_31": 31}
        table = {0x01: "COAL", 0x02: "WOOD", 0x04: "FISH", 0x0C: "PASS"}

        out_30 = generate_node(
            cb_30,
            [cb_30, cb_31],
            industry_cargos=industry_cargos,
            name_to_industry=name_to_industry,
            cargo_labels=table,
        )
        self.assertIn("PASS: LOAD_TEMP(0x00);", out_30)
        self.assertIn("FISH: LOAD_TEMP(0x03);", out_30)
        self.assertIn("PASS: LOAD_TEMP(0x04);", out_30)
        self.assertNotIn("COAL", out_30)
        self.assertNotIn("WOOD", out_30)

        out_31 = generate_node(
            cb_31,
            [cb_30, cb_31],
            industry_cargos=industry_cargos,
            name_to_industry=name_to_industry,
            cargo_labels=table,
        )
        self.assertIn("WOOD: LOAD_TEMP(0x01);", out_31)
        self.assertIn("COAL: LOAD_TEMP(0x05);", out_31)
        self.assertNotIn("FISH", out_31)
        self.assertNotIn("PASS", out_31)

    def test_unlinked_callback_with_industries_present_generates_todo(self) -> None:
        """Callback produkcji niepowiązany z żadną branżą przy obecności branż → TODO."""
        cb = self._make_callback_node(
            "IndustryProductionCallback(version=1, inputs=[0], outputs=[3, 4], do_again=5)",
            "cb_unknown",
        )
        industry_cargos = {
            30: {"production_cargo_ids": [4, 12], "acceptance_cargo_ids": [12]},
        }
        name_to_industry = {}  # cb_unknown nie jest powiązany z żadną branżą
        table = {0x04: "FISH", 0x0C: "PASS"}

        output = generate_node(
            cb,
            [cb],
            industry_cargos=industry_cargos,
            name_to_industry=name_to_industry,
            cargo_labels=table,
        )
        self.assertIn("TODO", output)
        self.assertIn("Cannot determine", output)


class IndustryProductionCallbackEndToEndTests(unittest.TestCase):
    """End-to-end testy konwertera dla powiązania callbacków produkcji z branżami."""

    def _convert(self, source: str, cargo_labels=None) -> str:
        with TemporaryDirectory() as tmp:
            inp = Path(tmp) / "input.py"
            outp = Path(tmp) / "output.nml"
            inp.write_text(source, encoding="utf-8")
            convert(str(inp), str(outp), cargo_labels=cargo_labels)
            return outp.read_text(encoding="utf-8")

    def test_reproduction_example_with_cargo_table(self) -> None:
        """Dokładny przykład reprodukcyjny z tabelą cargo."""
        source = """Define(
    feature=INDUSTRY,
    id=29,
    props={
        'production_cargo': 3076,
        'acceptance_cargo': 4294967052,
    },
)

ref_1_1 = IndustryProductionCallback(
    version=1,
    ref_id=1,
    inputs=[0, 1, 2],
    outputs=[3, 4],
    do_again=5,
)

ref_7_1 = Switch(
    feature=INDUSTRY,
    ref_id=7,
    related_scope=False,
    code='TEMP[0x05] = TEMP[0x02] = TEMP[0x01] = 0',
    ranges={
        0: ref_1_1,
        1: CB(0),
        2: CB(1),
    },
    default=ref_1_1,
)

ref_255_2 = Switch(
    feature=INDUSTRY,
    ref_id=255,
    related_scope=False,
    code='current_callback',
    ranges={
        40: CB(0),
        41: CB(1),
        53: CB(2),
    },
    default=ref_7_1,
)

Action3(
    feature=INDUSTRY,
    wagon_override=False,
    ids=[29],
    maps={},
    default=ref_255_2,
)
"""
        output = self._convert(source, cargo_labels={0x04: "FISH", 0x0C: "PASS"})
        self.assertIn(
            'produce(ref_1_1,\n'
            '    [PASS: LOAD_TEMP(0x00);],\n'
            '    [FISH: LOAD_TEMP(0x03); PASS: LOAD_TEMP(0x04);],\n'
            '    LOAD_TEMP(0x05))',
            output,
        )
        self.assertNotIn("CARGO_INPUT_1", output)
        self.assertNotIn("CARGO_INPUT_2", output)
        self.assertNotIn("CARGO_INPUT_3", output)
        self.assertNotIn("CARGO_OUTPUT_1", output)
        self.assertNotIn("CARGO_OUTPUT_2", output)

    def test_reproduction_example_without_cargo_table(self) -> None:
        """Bez tabeli cargo używane są numeryczne identyfikatory CARGO_0xXX."""
        source = """Define(
    feature=INDUSTRY,
    id=29,
    props={
        'production_cargo': 3076,
        'acceptance_cargo': 4294967052,
    },
)

ref_1_1 = IndustryProductionCallback(
    version=1,
    ref_id=1,
    inputs=[0, 1, 2],
    outputs=[3, 4],
    do_again=5,
)

ref_7_1 = Switch(
    feature=INDUSTRY,
    ref_id=7,
    related_scope=False,
    code='TEMP[0x05] = TEMP[0x02] = TEMP[0x01] = 0',
    ranges={
        0: ref_1_1,
        1: CB(0),
        2: CB(1),
    },
    default=ref_1_1,
)

ref_255_2 = Switch(
    feature=INDUSTRY,
    ref_id=255,
    related_scope=False,
    code='current_callback',
    ranges={
        40: CB(0),
        41: CB(1),
        53: CB(2),
    },
    default=ref_7_1,
)

Action3(
    feature=INDUSTRY,
    wagon_override=False,
    ids=[29],
    maps={},
    default=ref_255_2,
)
"""
        output = self._convert(source)
        self.assertIn(
            'produce(ref_1_1,\n'
            '    [CARGO_0x0C: LOAD_TEMP(0x00);],\n'
            '    [CARGO_0x04: LOAD_TEMP(0x03); CARGO_0x0C: LOAD_TEMP(0x04);],\n'
            '    LOAD_TEMP(0x05))',
            output,
        )
        self.assertNotIn("CARGO_INPUT_1", output)
        self.assertNotIn("CARGO_INPUT_2", output)
        self.assertNotIn("CARGO_INPUT_3", output)
        self.assertNotIn("CARGO_OUTPUT_1", output)
        self.assertNotIn("CARGO_OUTPUT_2", output)

    def test_traversal_through_default_and_ranges(self) -> None:
        """Przechodzenie przez default i ranges na różnych poziomach."""
        source = """Define(
    feature=INDUSTRY,
    id=31,
    props={
        'production_cargo': 3076,
        'acceptance_cargo': 4294967052,
    },
)

cb_deep = IndustryProductionCallback(
    version=1,
    ref_id=1,
    inputs=[0],
    outputs=[3],
    do_again=5,
)

switch_mid = Switch(
    feature=INDUSTRY,
    ref_id=7,
    related_scope=False,
    code='1',
    ranges={
        0: cb_deep,
    },
    default=cb_deep,
)

switch_top = Switch(
    feature=INDUSTRY,
    ref_id=255,
    related_scope=False,
    code='current_callback',
    ranges={},
    default=switch_mid,
)

Action3(
    feature=INDUSTRY,
    wagon_override=False,
    ids=[31],
    maps={},
    default=switch_top,
)
"""
        output = self._convert(source, cargo_labels={0x04: "FISH", 0x0C: "PASS"})
        self.assertIn("PASS: LOAD_TEMP(0x00);", output)
        self.assertIn("FISH: LOAD_TEMP(0x03);", output)

    def test_shared_callback_across_industries_is_ambiguous(self) -> None:
        """Dwie branże współdzielą jeden callback → niejednoznaczność → TODO."""
        source = """Define(
    feature=INDUSTRY,
    id=30,
    props={
        'production_cargo': 3076,
        'acceptance_cargo': 4294967052,
    },
)

Define(
    feature=INDUSTRY,
    id=31,
    props={
        'production_cargo': 3076,
        'acceptance_cargo': 4294967052,
    },
)

cb_shared = IndustryProductionCallback(
    version=1,
    ref_id=1,
    inputs=[0],
    outputs=[3],
    do_again=5,
)

switch_shared = Switch(
    feature=INDUSTRY,
    ref_id=7,
    related_scope=False,
    code='current_callback',
    ranges={},
    default=cb_shared,
)

Action3(
    feature=INDUSTRY,
    wagon_override=False,
    ids=[30],
    maps={},
    default=switch_shared,
)

Action3(
    feature=INDUSTRY,
    wagon_override=False,
    ids=[31],
    maps={},
    default=switch_shared,
)
"""
        output = self._convert(source, cargo_labels={0x04: "FISH", 0x0C: "PASS"})
        self.assertIn("TODO", output)
        self.assertIn("Cannot determine", output)

    def test_multiple_paths_same_callback_not_ambiguous(self) -> None:
        """Wiele ścieżek do tego samego callbacku w jednej branży nie jest niejednoznaczne."""
        source = """Define(
    feature=INDUSTRY,
    id=30,
    props={
        'production_cargo': 3076,
        'acceptance_cargo': 4294967052,
    },
)

cb = IndustryProductionCallback(
    version=1,
    ref_id=1,
    inputs=[0],
    outputs=[3],
    do_again=5,
)

switch_a = Switch(
    feature=INDUSTRY,
    ref_id=7,
    related_scope=False,
    code='1',
    ranges={
        0: cb,
    },
    default=cb,
)

switch_top = Switch(
    feature=INDUSTRY,
    ref_id=255,
    related_scope=False,
    code='current_callback',
    ranges={
        0: switch_a,
    },
    default=switch_a,
)

Action3(
    feature=INDUSTRY,
    wagon_override=False,
    ids=[30],
    maps={},
    default=switch_top,
)
"""
        output = self._convert(source, cargo_labels={0x04: "FISH", 0x0C: "PASS"})
        self.assertIn("PASS: LOAD_TEMP(0x00);", output)
        self.assertIn("FISH: LOAD_TEMP(0x03);", output)

    def test_traversal_via_range_zero(self) -> None:
        """Zakres 0 (callback 0x00) prowadzi bezpośrednio do callbacku produkcji."""
        source = """Define(
    feature=INDUSTRY,
    id=30,
    props={
        'production_cargo': 3076,
        'acceptance_cargo': 4294967052,
    },
)

cb = IndustryProductionCallback(
    version=1,
    ref_id=1,
    inputs=[0],
    outputs=[3],
    do_again=5,
)

switch_top = Switch(
    feature=INDUSTRY,
    ref_id=255,
    related_scope=False,
    code='current_callback',
    ranges={
        0: cb,
        1: CB(1),
    },
    default=CB(0),
)

Action3(
    feature=INDUSTRY,
    wagon_override=False,
    ids=[30],
    maps={},
    default=switch_top,
)
"""
        output = self._convert(source, cargo_labels={0x04: "FISH", 0x0C: "PASS"})
        self.assertIn("PASS: LOAD_TEMP(0x00);", output)
        self.assertIn("FISH: LOAD_TEMP(0x03);", output)

    def test_shared_callback_todo_lists_industries_and_paths(self) -> None:
        """Niejednoznaczne współdzielenie callbacku zawiera id i pełne ścieżki."""
        source = """Define(
    feature=INDUSTRY,
    id=30,
    props={
        'production_cargo': 3076,
        'acceptance_cargo': 4294967052,
    },
)

Define(
    feature=INDUSTRY,
    id=31,
    props={
        'production_cargo': 3076,
        'acceptance_cargo': 4294967052,
    },
)

cb_shared = IndustryProductionCallback(
    version=1,
    ref_id=1,
    inputs=[0],
    outputs=[3],
    do_again=5,
)

switch_shared = Switch(
    feature=INDUSTRY,
    ref_id=7,
    related_scope=False,
    code='current_callback',
    ranges={},
    default=cb_shared,
)

Action3(
    feature=INDUSTRY,
    wagon_override=False,
    ids=[30],
    maps={},
    default=switch_shared,
)

Action3(
    feature=INDUSTRY,
    wagon_override=False,
    ids=[31],
    maps={},
    default=switch_shared,
)
"""
        output = self._convert(source, cargo_labels={0x04: "FISH", 0x0C: "PASS"})
        self.assertIn("shared by multiple industries (30, 31)", output)
        self.assertIn("cb_shared (ref_id=0x1)", output)
        self.assertIn("industry 30 path [switch_shared, cb_shared]", output)
        self.assertIn("industry 31 path [switch_shared, cb_shared]", output)
        self.assertIn("acceptance_cargo applies to its input cargo", output)
        self.assertIn("production_cargo applies to its output cargo", output)
        self.assertIn("Resolve the industry linkage before compiling", output)

    def test_multiple_production_callbacks_per_industry_generates_two_produce_blocks(
        self,
    ) -> None:
        """Jedna branża → dwa niezależne callbacki: dwa bloki produce(),
        każdy z własnymi wejściami/wyjściami i rzeczywistym ładunkiem."""
        source = """Define(
    feature=INDUSTRY,
    id=29,
    props={
        'production_cargo': 3076,
        'acceptance_cargo': 4294902028,
    },
)

ref_0_6 = IndustryProductionCallback(
    version=1,
    ref_id=0,
    inputs=[0],
    outputs=[3],
    do_again=5,
)

ref_1_1 = IndustryProductionCallback(
    version=1,
    ref_id=1,
    inputs=[0, 1],
    outputs=[4, 5],
    do_again=6,
)

switch_mid = Switch(
    feature=INDUSTRY,
    ref_id=7,
    related_scope=False,
    code='1',
    ranges={
        0: ref_0_6,
        1: ref_1_1,
    },
    default=ref_0_6,
)

Action3(
    feature=INDUSTRY,
    wagon_override=False,
    ids=[29],
    maps={},
    default=switch_mid,
)
"""
        output = self._convert(
            source,
            cargo_labels={0x04: "FISH", 0x0C: "PASS", 0x01: "COAL"},
        )
        self.assertIn(
            'produce(ref_0_6,\n'
            '    [PASS: LOAD_TEMP(0x00);],\n'
            '    [FISH: LOAD_TEMP(0x03);],\n'
            '    LOAD_TEMP(0x05))',
            output,
        )
        self.assertIn(
            'produce(ref_1_1,\n'
            '    [PASS: LOAD_TEMP(0x00); COAL: LOAD_TEMP(0x01);],\n'
            '    [FISH: LOAD_TEMP(0x04); PASS: LOAD_TEMP(0x05);],\n'
            '    LOAD_TEMP(0x06))',
            output,
        )
        self.assertNotIn("CARGO_INPUT_1", output)
        self.assertNotIn("CARGO_OUTPUT_1", output)
        self.assertNotIn("CARGO_INPUT_2", output)
        self.assertNotIn("CARGO_OUTPUT_2", output)
        # Brak TODO tylko z powodu liczby callbacków w jednej branży.
        self.assertNotIn("dispatches to multiple production callbacks", output)
        self.assertNotIn("Cannot determine", output)
        self.assertEqual(output.count("produce("), 2)

    def test_industry_cargo_preserved_across_multiple_defines(
        self,
    ) -> None:
        """Kolejne Define tego samego industry uzupełniają właściwości;
        wcześniejszy Define z cargo nie jest nadpisywany przez późniejszy
        z wyłącznie layouts."""
        source = """Define(
    feature=INDUSTRY,
    id=29,
    props={
        'production_cargo': 3076,
        'acceptance_cargo': 4294902028,
    },
)

Define(
    feature=INDUSTRY,
    id=29,
    props={
        'layouts': [],
    },
)

ref_0_6 = IndustryProductionCallback(
    version=1,
    ref_id=0,
    inputs=[0],
    outputs=[3],
    do_again=5,
)

switch_mid = Switch(
    feature=INDUSTRY,
    ref_id=7,
    related_scope=False,
    code='1',
    ranges={
        0: ref_0_6,
    },
    default=ref_0_6,
)

Action3(
    feature=INDUSTRY,
    wagon_override=False,
    ids=[29],
    maps={},
    default=switch_mid,
)
"""
        output = self._convert(
            source,
            cargo_labels={0x04: "FISH", 0x0C: "PASS", 0x01: "COAL"},
        )
        self.assertIn(
            'produce(ref_0_6,\n'
            '    [PASS: LOAD_TEMP(0x00);],\n'
            '    [FISH: LOAD_TEMP(0x03);],\n'
            '    LOAD_TEMP(0x05))',
            output,
        )
        self.assertNotIn("no acceptance_cargo data", output)
        self.assertNotIn("no production_cargo data", output)
        self.assertNotIn("Cannot determine", output)
        self.assertIn("layouts: [];", output)
        self.assertEqual(output.count("produce("), 1)

    def test_industry_29_exact_repro_real_values(self) -> None:
        """Dokładny reprodukcja Industry 29 z realnymi wartościami GRF:
        pierwszy Define z cargo (4294967052 / 3076), drugi z layouts."""
        source = """Define(
    feature=INDUSTRY,
    id=29,
    props={
        'production_cargo': 3076,
        'acceptance_cargo': 4294967052,
    },
)

Define(
    feature=INDUSTRY,
    id=29,
    props={
        'layouts': [],
    },
)

ref_1_1 = IndustryProductionCallback(
    version=1,
    ref_id=1,
    inputs=[0],
    outputs=[3],
    do_again=5,
)

switch_mid = Switch(
    feature=INDUSTRY,
    ref_id=7,
    related_scope=False,
    code='1',
    ranges={
        0: ref_1_1,
    },
    default=ref_1_1,
)

Action3(
    feature=INDUSTRY,
    wagon_override=False,
    ids=[29],
    maps={},
    default=switch_mid,
)
"""
        output = self._convert(
            source,
            cargo_labels={0x04: "FISH", 0x0C: "PASS", 0x01: "COAL"},
        )
        self.assertIn(
            'produce(ref_1_1,\n'
            '    [PASS: LOAD_TEMP(0x00);],\n'
            '    [FISH: LOAD_TEMP(0x03);],\n'
            '    LOAD_TEMP(0x05))',
            output,
        )
        self.assertNotIn("no acceptance_cargo data", output)
        self.assertNotIn("no production_cargo data", output)
        self.assertNotIn("Cannot determine", output)
        self.assertIn("layouts: [];", output)
        self.assertEqual(output.count("produce("), 1)

    def test_industry_cargo_preserved_reversed_define_order(
        self,
    ) -> None:
        """Odwrotna kolejność: pierwszy Define ma layouts, drugi cargo —
        cargo nadal jest dostępne (kolejność definiowania jest zachowana)."""
        source = """Define(
    feature=INDUSTRY,
    id=29,
    props={
        'layouts': [],
    },
)

Define(
    feature=INDUSTRY,
    id=29,
    props={
        'production_cargo': 3076,
        'acceptance_cargo': 4294902028,
    },
)

ref_0_6 = IndustryProductionCallback(
    version=1,
    ref_id=0,
    inputs=[0],
    outputs=[3],
    do_again=5,
)

switch_mid = Switch(
    feature=INDUSTRY,
    ref_id=7,
    related_scope=False,
    code='1',
    ranges={
        0: ref_0_6,
    },
    default=ref_0_6,
)

Action3(
    feature=INDUSTRY,
    wagon_override=False,
    ids=[29],
    maps={},
    default=switch_mid,
)
"""
        output = self._convert(
            source,
            cargo_labels={0x04: "FISH", 0x0C: "PASS", 0x01: "COAL"},
        )
        self.assertIn(
            'produce(ref_0_6,\n'
            '    [PASS: LOAD_TEMP(0x00);],\n'
            '    [FISH: LOAD_TEMP(0x03);],\n'
            '    LOAD_TEMP(0x05))',
            output,
        )
        self.assertNotIn("no acceptance_cargo data", output)
        self.assertNotIn("no production_cargo data", output)

    def test_multiple_defines_same_industry_merge_properties(
        self,
    ) -> None:
        """Trzy kolejne Define tego samego industry — wszystkie właściwości
        są łączone, żadna nie jest tracona."""
        source = """Define(
    feature=INDUSTRY,
    id=29,
    props={
        'acceptance_cargo': 4294902028,
    },
)

Define(
    feature=INDUSTRY,
    id=29,
    props={
        'production_cargo': 3076,
    },
)

Define(
    feature=INDUSTRY,
    id=29,
    props={
        'layouts': [],
    },
)

ref_0_6 = IndustryProductionCallback(
    version=1,
    ref_id=0,
    inputs=[0],
    outputs=[3],
    do_again=5,
)

switch_mid = Switch(
    feature=INDUSTRY,
    ref_id=7,
    related_scope=False,
    code='1',
    ranges={
        0: ref_0_6,
    },
    default=ref_0_6,
)

Action3(
    feature=INDUSTRY,
    wagon_override=False,
    ids=[29],
    maps={},
    default=switch_mid,
)
"""
        output = self._convert(
            source,
            cargo_labels={0x04: "FISH", 0x0C: "PASS", 0x01: "COAL"},
        )
        self.assertIn(
            'produce(ref_0_6,\n'
            '    [PASS: LOAD_TEMP(0x00);],\n'
            '    [FISH: LOAD_TEMP(0x03);],\n'
            '    LOAD_TEMP(0x05))',
            output,
        )
        self.assertNotIn("no acceptance_cargo data", output)
        self.assertNotIn("no production_cargo data", output)
        self.assertEqual(output.count("produce("), 1)

    def test_industry_repeated_property_first_wins(
        self,
    ) -> None:
        """Ta sama właściwość zdefiniowana dwukrotnie — wartość z pierwszego
        Defini jest używana przy mapowaniu cargo w produce()."""
        source = """Define(
    feature=INDUSTRY,
    id=29,
    props={
        'production_cargo': 3076,
        'acceptance_cargo': 4294902028,
    },
)

Define(
    feature=INDUSTRY,
    id=29,
    props={
        'production_cargo': 4,
        'acceptance_cargo': 3076,
    },
)

ref_0_6 = IndustryProductionCallback(
    version=1,
    ref_id=0,
    inputs=[0, 1],
    outputs=[3, 4],
    do_again=5,
)

switch_mid = Switch(
    feature=INDUSTRY,
    ref_id=7,
    related_scope=False,
    code='1',
    ranges={
        0: ref_0_6,
    },
    default=ref_0_6,
)

Action3(
    feature=INDUSTRY,
    wagon_override=False,
    ids=[29],
    maps={},
    default=switch_mid,
)
"""
        output = self._convert(
            source,
            cargo_labels={0x04: "FISH", 0x0C: "PASS", 0x01: "COAL"},
        )
        # Pierwsze Define wygrywa: acceptance=[PASS, COAL], production=[FISH, PASS]
        self.assertIn(
            'produce(ref_0_6,\n'
            '    [PASS: LOAD_TEMP(0x00); COAL: LOAD_TEMP(0x01);],\n'
            '    [FISH: LOAD_TEMP(0x03); PASS: LOAD_TEMP(0x04);],\n'
            '    LOAD_TEMP(0x05))',
            output,
        )
        self.assertNotIn("no acceptance_cargo data", output)
        self.assertNotIn("no production_cargo data", output)

    def test_two_industries_properties_not_mixed(
        self,
    ) -> None:
        """Dwa różne industry — właściwości nie są mieszane między nimi."""
        source = """Define(
    feature=INDUSTRY,
    id=29,
    props={
        'production_cargo': 3076,
        'acceptance_cargo': 4294902028,
    },
)

Define(
    feature=INDUSTRY,
    id=30,
    props={
        'production_cargo': 4,
        'acceptance_cargo': 12,
    },
)

cb_29 = IndustryProductionCallback(
    version=1,
    ref_id=0,
    inputs=[0],
    outputs=[3],
    do_again=5,
)

cb_30 = IndustryProductionCallback(
    version=1,
    ref_id=1,
    inputs=[0],
    outputs=[3],
    do_again=5,
)

switch_29 = Switch(
    feature=INDUSTRY,
    ref_id=7,
    related_scope=False,
    code='1',
    ranges={
        0: cb_29,
    },
    default=cb_29,
)

switch_30 = Switch(
    feature=INDUSTRY,
    ref_id=8,
    related_scope=False,
    code='1',
    ranges={
        0: cb_30,
    },
    default=cb_30,
)

Action3(
    feature=INDUSTRY,
    wagon_override=False,
    ids=[29],
    maps={},
    default=switch_29,
)

Action3(
    feature=INDUSTRY,
    wagon_override=False,
    ids=[30],
    maps={},
    default=switch_30,
)
"""
        output = self._convert(
            source,
            cargo_labels={0x04: "FISH", 0x0C: "PASS", 0x01: "COAL"},
        )
        # Industry 29: acceptance [PASS, COAL], production [FISH, PASS]
        self.assertIn(
            'produce(cb_29,\n'
            '    [PASS: LOAD_TEMP(0x00);],\n'
            '    [FISH: LOAD_TEMP(0x03);],\n'
            '    LOAD_TEMP(0x05))',
            output,
        )
        # Industry 30: production_cargo=4 -> [FISH]; acceptance_cargo=12 -> [PASS]
        self.assertIn(
            'produce(cb_30,\n'
            '    [PASS: LOAD_TEMP(0x00);],\n'
            '    [FISH: LOAD_TEMP(0x03);],\n'
            '    LOAD_TEMP(0x05))',
            output,
        )
        self.assertEqual(output.count("produce("), 2)
        self.assertNotIn("no acceptance_cargo data", output)
        self.assertNotIn("no production_cargo data", output)

    def test_unlinked_callback_todo_does_not_affect_linked_callback(self) -> None:
        """Callback niepowiązany dostaje TODO, a powiązany nadal dostaje cargo."""
        source = """Define(
    feature=INDUSTRY,
    id=30,
    props={
        'production_cargo': 3076,
        'acceptance_cargo': 4294967052,
    },
)

cb_orphan = IndustryProductionCallback(
    version=1,
    ref_id=1,
    inputs=[0],
    outputs=[3],
    do_again=5,
)

cb_used = IndustryProductionCallback(
    version=1,
    ref_id=2,
    inputs=[1],
    outputs=[4],
    do_again=6,
)

switch_used = Switch(
    feature=INDUSTRY,
    ref_id=7,
    related_scope=False,
    code='current_callback',
    ranges={},
    default=cb_used,
)

Action3(
    feature=INDUSTRY,
    wagon_override=False,
    ids=[30],
    maps={},
    default=switch_used,
)
"""
        output = self._convert(source, cargo_labels={0x04: "FISH", 0x0C: "PASS"})
        self.assertIn(
            "'cb_orphan (ref_id=0x1)' is not linked to any industry",
            output,
        )
        self.assertIn(
            "Cannot determine the industry linkage for its input cargo "
            "(acceptance_cargo)",
            output,
        )
        self.assertIn(
            "Cannot determine the industry linkage for its output cargo "
            "(production_cargo)",
            output,
        )
        self.assertIn("produce(cb_used,", output)
        self.assertIn("PASS: LOAD_TEMP(0x01);", output)
        self.assertIn("FISH: LOAD_TEMP(0x04);", output)


class Produce256TicksExplorationTests(unittest.TestCase):
    """Testy eksploracji ścieżek produce_256_ticks i raportowania problemów."""

    def _explore(self, source: str):
        with TemporaryDirectory() as tmp:
            inp = Path(tmp) / "input.py"
            inp.write_text(source, encoding="utf-8")
            nodes = list(parse_file(str(inp)))
        action2_nodes_by_name, action2_by_ref_id = build_action2_maps(nodes)
        action3 = next(node for node in nodes if node.kind == "Action3")
        default = next(
            keyword.value
            for keyword in action3.call.keywords
            if keyword.arg == "default"
        )
        return _explore_produce_256_ticks(
            default, action2_nodes_by_name, action2_by_ref_id
        )

    def test_cycle_is_reported_as_problem(self) -> None:
        source = """cb = IndustryProductionCallback(
    version=1,
    ref_id=1,
    inputs=[0],
    outputs=[3],
    do_again=5,
)

switch_a = Switch(
    feature=INDUSTRY,
    ref_id=7,
    related_scope=False,
    code='1',
    ranges={
        0: switch_b,
        1: cb,
    },
    default=switch_b,
)

switch_b = Switch(
    feature=INDUSTRY,
    ref_id=8,
    related_scope=False,
    code='1',
    ranges={
        0: switch_a,
    },
    default=switch_a,
)

Action3(
    feature=INDUSTRY,
    wagon_override=False,
    ids=[30],
    maps={},
    default=switch_a,
)
"""
        reachable, problems = self._explore(source)
        self.assertIn(("cb", ["switch_a", "cb"]), reachable)
        self.assertTrue(
            any(reason == "cycle detected" for _, reason in problems)
        )

    def test_unresolved_reference_is_reported_as_problem(self) -> None:
        source = """cb = IndustryProductionCallback(
    version=1,
    ref_id=1,
    inputs=[0],
    outputs=[3],
    do_again=5,
)

switch = Switch(
    feature=INDUSTRY,
    ref_id=7,
    related_scope=False,
    code='1',
    ranges={
        0: missing_cb,
        1: cb,
    },
    default=cb,
)

Action3(
    feature=INDUSTRY,
    wagon_override=False,
    ids=[30],
    maps={},
    default=switch,
)
"""
        reachable, problems = self._explore(source)
        self.assertIn(("cb", ["switch", "cb"]), reachable)
        self.assertTrue(
            any(reason == "unresolved reference" for _, reason in problems)
        )
