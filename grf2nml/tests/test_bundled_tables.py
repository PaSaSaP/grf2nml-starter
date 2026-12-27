import unittest

from grf2nml.generator import action79, loader
from grf2nml.generator.data import global_constants as bundled_global_constants


class VendoredTableTests(unittest.TestCase):
    def test_all_vendored_tables_are_present(self) -> None:
        for name in (
            "global_constants.py",
            "action2_variables.py",
            "va2_variables.py",
            "action3_callbacks.py",
        ):
            self.assertTrue(
                (loader.DATA_DIR / name).is_file(),
                f"Brak vendored tabeli: {name}",
            )

    def test_action2_towns_table_is_loaded(self) -> None:
        towns = loader.ACTION2_VARIABLE_TABLES["FEAT_TOWNS"]
        self.assertEqual(
            towns["population"], {"var": 0x82, "start": 0, "size": 16}
        )

    def test_va2_towns_table_is_loaded(self) -> None:
        towns = loader.VA2_VARIABLE_TABLES["FEAT_TOWNS"]
        self.assertEqual(
            towns["num_houses"], {"var": 0xB6, "start": 0, "size": 16}
        )

    def test_global_constants_include_ground_sprites(self) -> None:
        self.assertIn("GROUNDSPRITE_NORMAL", loader.GLOBAL_CONSTANT_NUMERIC_NAMES)
        self.assertEqual(loader.GLOBAL_CONSTANT_NUMBERS["CLIMATE_TEMPERATE"], 0)

    def test_action79_uses_bundled_constants(self) -> None:
        self.assertIs(
            action79._ALL_CONSTANT_NUMBERS,
            bundled_global_constants.constant_numbers,
        )


if __name__ == "__main__":
    unittest.main()