import ast
import pathlib
import unittest

from grf2nml.generator.constants import GLOBAL_SPRITE_NAMES

DATA_PATH = (
    pathlib.Path(__file__).resolve().parent.parent
    / "generator" / "data" / "global_constants.py"
)


def _load_ground_sprite_ids() -> dict[int, set[str]]:
    """Parse the bundled global_constants data and return ground sprite IDs.

    Returns a mapping of sprite ID -> set of documented names for that ID.
    Multiple names can map to the same ID (aliases).
    """
    tree = ast.parse(DATA_PATH.read_text(encoding="utf-8"))

    ground_sprites: dict[int, set[str]] = {}

    for node in tree.body:
        if not isinstance(node, ast.Assign):
            continue
        for target in node.targets:
            if not isinstance(target, ast.Name) or target.id != "constant_numbers":
                continue
            if not isinstance(node.value, ast.Dict):
                continue
            for key_node, value_node in zip(node.value.keys, node.value.values):
                if (
                    isinstance(key_node, ast.Constant)
                    and isinstance(key_node.value, str)
                    and key_node.value.startswith("GROUNDSPRITE_")
                    and isinstance(value_node, ast.Constant)
                    and isinstance(value_node.value, int)
                ):
                    sprite_id = value_node.value
                    name = key_node.value
                    ground_sprites.setdefault(sprite_id, set()).add(name)

    return ground_sprites


class GroundSpriteIdCompletenessTests(unittest.TestCase):
    """Sprawdza kompletność mapowania GLOBAL_SPRITE_NAMES względem dokumentacji."""

    def test_all_documented_ground_sprite_ids_are_mapped(self) -> None:
        """Każdy udokumentowany ID ground sprite znajduje się w GLOBAL_SPRITE_NAMES."""
        documented = _load_ground_sprite_ids()
        missing = []
        for sprite_id in documented:
            if sprite_id not in GLOBAL_SPRITE_NAMES:
                missing.append(sprite_id)
        self.assertEqual(
            missing,
            [],
            f"Brakujące wpisy w GLOBAL_SPRITE_NAMES: {sorted(missing)}",
        )

    def test_no_extra_ids_in_mapping(self) -> None:
        """GLOBAL_SPRITE_NAMES nie zawiera ID spoza dokumentacji."""
        documented = _load_ground_sprite_ids()
        extra = []
        for sprite_id in GLOBAL_SPRITE_NAMES:
            if sprite_id not in documented:
                extra.append(sprite_id)
        self.assertEqual(
            extra,
            [],
            f"Niedokumentowane ID w GLOBAL_SPRITE_NAMES: {sorted(extra)}",
        )

    def test_all_names_match_documentation(self) -> None:
        """Każda nazwa w GLOBAL_SPRITE_NAMES pasuje do dokumentacji."""
        documented = _load_ground_sprite_ids()
        mismatches = []
        for sprite_id, name in GLOBAL_SPRITE_NAMES.items():
            if sprite_id not in documented:
                continue
            if name not in documented[sprite_id]:
                mismatches.append((sprite_id, name, sorted(documented[sprite_id])))
        self.assertEqual(
            mismatches,
            [],
            f"Niezgodne nazwy: {mismatches}",
        )

    def test_documentation_ground_sprite_count(self) -> None:
        """Dokumentacja zawiera oczekiwaną liczbę unikalnych ID ground sprite."""
        documented = _load_ground_sprite_ids()
        self.assertEqual(len(documented), 14)


if __name__ == "__main__":
    unittest.main()
