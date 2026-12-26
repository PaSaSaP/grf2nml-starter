"""Testy regresyjne dla ModifySprites + ExtendedSpriteLayout.

Testy przechodzą przez publiczny interfejs konwertera (convert) i
sprawdzają wygenerowane wyrażenia NML.
"""

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from grf2nml.converter import convert


def _convert(source: str) -> str:
    with TemporaryDirectory() as directory:
        input_path = Path(directory) / "sprites.py"
        output_path = Path(directory) / "output.nml"
        input_path.write_text(source, encoding="utf-8")
        convert(str(input_path), str(output_path))
        return output_path.read_text(encoding="utf-8")


def _layout_with_ground(buildings: str, feature: str = "INDUSTRY_TILE") -> str:
    return (
        f"ExtendedSpriteLayout(feature={feature}, ref_id=1, "
        f"ground={{'sprite': SpriteRef(id=3981, pal=0, is_global=True, "
        f"use_recolour=False, always_transparent=False, no_transparent=False)}}, "
        f"buildings=[{buildings}])"
    )


def _bbox_sprite(sprite_id: int, offset: str = "(3, 8, 0)", extent: str = "(6, 6, 12)", is_global: bool = True) -> str:
    global_str = "True" if is_global else "False"
    return (
        "{'sprite': SpriteRef(id=" + str(sprite_id) + ", pal=0, is_global=" + global_str + ", "
        "use_recolour=True, always_transparent=False, no_transparent=False), "
        "'offset': " + offset + ", 'extent': " + extent + "}"
    )


def _pixel_sprite(sprite_id: int, pixel_offset: str = "(0, 0)", is_global: bool = True) -> str:
    global_str = "True" if is_global else "False"
    return (
        "{'sprite': SpriteRef(id=" + str(sprite_id) + ", pal=0, is_global=" + global_str + ", "
        "use_recolour=False, always_transparent=False, no_transparent=True), "
        "'pixel_offset': " + pixel_offset + "}"
    )


class ModifySpritesExtendedLayoutOffsetTests(unittest.TestCase):
    """Obliczanie offsetów pól w ExtendedSpriteLayout."""

    def test_ground_sprite_offset_4(self) -> None:
        """Ground sprite zaczyna się na offset 4."""
        source = "\n".join(
            [
                "ModifySprites([{'num': 17, 'size': 4, 'offset': 4}])",
                _layout_with_ground(_bbox_sprite(1)),
            ]
        )
        output = _convert(source)
        self.assertIn("sprite: param[0x11];", output)
        self.assertIn("ground {", output)

    def test_first_building_offset_8(self) -> None:
        """Pierwszy building zaczyna się na offset 8; sprite na 8-11."""
        source = "\n".join(
            [
                "ModifySprites([{'num': 17, 'size': 4, 'offset': 8}])",
                _layout_with_ground(_bbox_sprite(1)),
            ]
        )
        output = _convert(source)
        self.assertIn("sprite: param[0x11];", output)
        self.assertIn("building {", output)

    def test_building_sprite_xoffset_yoffset_zoffset_offsets(self) -> None:
        """Offsety xoffset=12, yoffset=13, zoffset=14 dla buildingu wariantu A."""
        source = "\n".join(
            [
                "ModifySprites(",
                "    [{'num': 17, 'size': 1, 'offset': 12},",
                "     {'num': 18, 'size': 1, 'offset': 13},",
                "     {'num': 19, 'size': 1, 'offset': 14}]",
                ")",
                _layout_with_ground(_bbox_sprite(1)),
            ]
        )
        output = _convert(source)
        self.assertIn("xoffset: param[0x11];", output)
        self.assertIn("yoffset: param[0x12];", output)
        self.assertIn("zoffset: param[0x13];", output)

    def test_pixel_offset_building_7_bytes(self) -> None:
        """Building z pixel_offset ma 7 bajtów; pixel_offset na 12, 13."""
        source = "\n".join(
            [
                "ModifySprites(",
                "    [{'num': 17, 'size': 1, 'offset': 12},",
                "     {'num': 18, 'size': 1, 'offset': 13}]",
                ")",
                _layout_with_ground(_pixel_sprite(1)),
            ]
        )
        output = _convert(source)
        self.assertIn("childsprite {", output)
        self.assertIn("xoffset: param[0x11];", output)
        self.assertIn("yoffset: param[0x12];", output)

    def test_mixed_7_and_10_byte_buildings(self) -> None:
        """Mieszana sekwencja: pixel_offset (7B) + bounding box (10B)."""
        source = "\n".join(
            [
                # Building 1 (pixel_offset, 7B): sprite@8, xpix@12, ypix@13
                # Building 2 (bbox, 10B): sprite@15, xoff@19, yoff@20, zoff@21
                "ModifySprites(",
                "    [{'num': 17, 'size': 4, 'offset': 15},",
                "     {'num': 18, 'size': 1, 'offset': 12},",
                "     {'num': 19, 'size': 129, 'offset': 19}]",
                ")",
                _layout_with_ground(
                    _pixel_sprite(4) + ", " + _bbox_sprite(1)
                ),
            ]
        )
        output = _convert(source)
        self.assertIn("childsprite {", output)
        self.assertIn("xoffset: param[0x12];", output)
        self.assertIn("building {", output)
        self.assertIn("sprite: param[0x11];", output)
        self.assertIn("xoffset: (3) + param[0x13];", output)


class ModifySpritesExtendedLayoutSpriteTests(unittest.TestCase):
    """Modyfikacje sprite ID."""

    def test_building_sprite_id_replace(self) -> None:
        """Modyfikacja sprite ID buildingu z użyciem parametru (replace, size=4)."""
        source = "\n".join(
            [
                "ModifySprites([{'num': 17, 'size': 4, 'offset': 8}])",
                _layout_with_ground(_bbox_sprite(1)),
            ]
        )
        output = _convert(source)
        self.assertIn("sprite: param[0x11];", output)

    def test_ground_sprite_modification(self) -> None:
        """Modyfikacja sprite ID ground sprite."""
        source = "\n".join(
            [
                "ModifySprites([{'num': 17, 'size': 4, 'offset': 4}])",
                _layout_with_ground(_bbox_sprite(1)),
            ]
        )
        output = _convert(source)
        self.assertIn("ground {", output)
        self.assertIn("sprite: param[0x11];", output)


class ModifySpritesExtendedLayoutOffsetFieldTests(unittest.TestCase):
    """Modyfikacje pól offset (X/Y/Z i pixel)."""

    def test_xoffset_modification_replace(self) -> None:
        """Modyfikacja X offsetu (replace)."""
        source = "\n".join(
            [
                "ModifySprites([{'num': 17, 'size': 1, 'offset': 12}])",
                _layout_with_ground(_bbox_sprite(1)),
            ]
        )
        output = _convert(source)
        self.assertIn("xoffset: param[0x11];", output)

    def test_yoffset_modification_replace(self) -> None:
        """Modyfikacja Y offsetu (replace)."""
        source = "\n".join(
            [
                "ModifySprites([{'num': 17, 'size': 1, 'offset': 13}])",
                _layout_with_ground(_bbox_sprite(1)),
            ]
        )
        output = _convert(source)
        self.assertIn("yoffset: param[0x11];", output)

    def test_zoffset_modification_replace(self) -> None:
        """Modyfikacja Z offsetu (replace)."""
        source = "\n".join(
            [
                "ModifySprites([{'num': 17, 'size': 1, 'offset': 14}])",
                _layout_with_ground(_bbox_sprite(1)),
            ]
        )
        output = _convert(source)
        self.assertIn("zoffset: param[0x11];", output)

    def test_pixel_offset_modification(self) -> None:
        """Modyfikacja pixel offsetów we wpisie współdzielącym bounding box."""
        source = "\n".join(
            [
                "ModifySprites(",
                "    [{'num': 17, 'size': 1, 'offset': 12},",
                "     {'num': 18, 'size': 1, 'offset': 13}]",
                ")",
                _layout_with_ground(_pixel_sprite(1)),
            ]
        )
        output = _convert(source)
        self.assertIn("childsprite {", output)
        self.assertIn("xoffset: param[0x11];", output)
        self.assertIn("yoffset: param[0x12];", output)


class ModifySpritesExtendedLayoutOperationTests(unittest.TestCase):
    """Operacje dodawania i zastępowania."""

    def test_replace_operation(self) -> None:
        """Modyfikacja zastępująca wartość (bit 7 wyzerowany)."""
        source = "\n".join(
            [
                "ModifySprites([{'num': 17, 'size': 1, 'offset': 12}])",
                _layout_with_ground(_bbox_sprite(1)),
            ]
        )
        output = _convert(source)
        self.assertIn("xoffset: param[0x11];", output)
        self.assertNotIn(" + ", output)

    def test_add_operation_bit7(self) -> None:
        """Modyfikacja dodająca wartość z ustawionym bitem 7."""
        source = "\n".join(
            [
                "ModifySprites([{'num': 17, 'size': 129, 'offset': 12}])",
                _layout_with_ground(_bbox_sprite(1)),
            ]
        )
        output = _convert(source)
        self.assertIn("xoffset: (3) + param[0x11];", output)

    def test_size_greater_than_one(self) -> None:
        """Modyfikacja z size większym niż 1 (ground sprite, 4 bajty)."""
        source = "\n".join(
            [
                "ModifySprites([{'num': 17, 'size': 4, 'offset': 4}])",
                _layout_with_ground(_bbox_sprite(1)),
            ]
        )
        output = _convert(source)
        self.assertIn("sprite: param[0x11];", output)


class ModifySpritesExtendedLayoutUnsupportedTests(unittest.TestCase):
    """Przypadki nieobsługiwane."""

    def test_extent_modification_unsupported(self) -> None:
        """Modyfikacja extent nie może być dynamicznie odwzorowana."""
        source = "\n".join(
            [
                "ModifySprites([{'num': 17, 'size': 1, 'offset': 15}])",
                _layout_with_ground(_bbox_sprite(1)),
            ]
        )
        output = _convert(source)
        self.assertIn("TODO", output)
        # xextent przy offset 15 nie jest na liście modyfikowalnych pól

    def test_sprite_single_byte_modification_unsupported(self) -> None:
        """Modyfikacja 1-bajtowa sprite nie jest obsługiwana."""
        source = "\n".join(
            [
                "ModifySprites([{'num': 17, 'size': 1, 'offset': 8}])",
                _layout_with_ground(_bbox_sprite(1)),
            ]
        )
        output = _convert(source)
        self.assertIn("unsupported sprite modification", output)

    def test_ground_sprite_id_two_byte_replace(self) -> None:
        """Ground sprite ID: modyfikacja 2-bajtowa (replace)."""
        source = "\n".join(
            [
                "ModifySprites([{'num': 17, 'size': 2, 'offset': 4}])",
                _layout_with_ground(_bbox_sprite(1)),
            ]
        )
        output = _convert(source)
        self.assertIn("ground {", output)
        self.assertIn("sprite: param[0x11];", output)

    def test_building_sprite_id_two_byte_replace(self) -> None:
        """Building sprite ID: modyfikacja 2-bajtowa (replace)."""
        source = "\n".join(
            [
                "ModifySprites([{'num': 17, 'size': 2, 'offset': 8}])",
                _layout_with_ground(_bbox_sprite(1)),
            ]
        )
        output = _convert(source)
        self.assertIn("building {", output)
        self.assertIn("sprite: param[0x11];", output)

    def test_building_sprite_id_two_byte_add(self) -> None:
        """Building sprite ID: modyfikacja 2-bajtowa (dodawanie, bit 7)."""
        source = "\n".join(
            [
                "ModifySprites([{'num': 17, 'size': 130, 'offset': 8}])",
                _layout_with_ground(_bbox_sprite(1)),
            ]
        )
        output = _convert(source)
        self.assertIn("building {", output)
        self.assertIn("sprite: 1 + param[0x11];", output)

    def test_size_130_two_byte_add(self) -> None:
        """Przypadek size=130 (2 bajty + ADD) z param[0x11]."""
        source = "\n".join(
            [
                "ModifySprites([{'num': 17, 'size': 130, 'offset': 8}])",
                _layout_with_ground(_bbox_sprite(1)),
            ]
        )
        output = _convert(source)
        self.assertIn("building {", output)
        self.assertIn("sprite: 1 + param[0x11];", output)
        self.assertNotIn("unsupported sprite modification", output)
        self.assertNotIn("& 0xFFFF", output)

    def test_offset_out_of_range(self) -> None:
        """Offset poza zakresem layoutu generuje TODO."""
        source = "\n".join(
            [
                "ModifySprites([{'num': 17, 'size': 1, 'offset': 999}])",
                _layout_with_ground(_bbox_sprite(1)),
            ]
        )
        output = _convert(source)
        self.assertIn("does not match any field", output)

    def test_add_operation_on_sprite_unsupported(self) -> None:
        """Dodawanie do sprite nie zachowuje semantyki - nieobsługiwane."""
        source = "\n".join(
            [
                "ModifySprites([{'num': 17, 'size': 132, 'offset': 4}])",
                _layout_with_ground(_bbox_sprite(1)),
            ]
        )
        output = _convert(source)
        self.assertIn("unsupported sprite modification", output)


class ModifySpritesExtendedLayoutMultipleTests(unittest.TestCase):
    """Wiele modyfikacji dotyczących różnych buildingów."""

    def test_multiple_modifications_different_buildings(self) -> None:
        """Kilka modyfikacji na różnych buildingach w jednym layoutcie."""
        source = "\n".join(
            [
                # Building 1 (bbox): sprite@8, xoff@12, yoff@13, zoff@14
                # Building 2 (bbox): sprite@18, xoff@22, yoff@23, zoff@24
                "ModifySprites(",
                "    [{'num': 17, 'size': 4, 'offset': 8},",
                "     {'num': 18, 'size': 1, 'offset': 12},",
                "     {'num': 19, 'size': 4, 'offset': 18},",
                "     {'num': 20, 'size': 129, 'offset': 22}]",
                ")",
                _layout_with_ground(
                    _bbox_sprite(1) + ", " + _bbox_sprite(2)
                ),
            ]
        )
        output = _convert(source)
        # Pierwszy building: sprite vervangen
        self.assertIn("sprite: param[0x11];", output)
        # Pierwszy building: xoffset vervangen
        self.assertIn("xoffset: param[0x12];", output)
        # Drugi building: sprite vervangen
        # Drugi building: xoffset zmieniany przez dodawanie
        self.assertIn("sprite: param[0x13];", output)
        self.assertIn("xoffset: (3) + param[0x14];", output)


class ModifySpritesExtendedLayoutRegressionTests(unittest.TestCase):
    """Test regresyjny z rzeczywistych danych (reproduktor z zadania)."""

    def test_real_data_reproducer(self) -> None:
        """Offsety 15, 25, 35, 45 przypisane do sprite ID buildingów 2-5."""
        source = "\n".join(
            [
                "ModifySprites(",
                "    [{'num': 17, 'size': 130, 'offset': 15},",
                "     {'num': 17, 'size': 130, 'offset': 25},",
                "     {'num': 17, 'size': 130, 'offset': 35},",
                "     {'num': 17, 'size': 130, 'offset': 45}]",
                ")",
                "ExtendedSpriteLayout(",
                "    feature=INDUSTRY_TILE,",
                "    ref_id=2,",
                "    ground={'sprite': SpriteRef(id=3981, pal=0, is_global=True, "
                "use_recolour=False, always_transparent=False, no_transparent=False)},",
                "    buildings=[",
                "        {'sprite': SpriteRef(id=4, pal=0, is_global=True, "
                "use_recolour=False, always_transparent=False, no_transparent=True), "
                "'pixel_offset': (0, 0)},",
                "        {'sprite': SpriteRef(id=1, pal=0, is_global=True, "
                "use_recolour=True, always_transparent=False, no_transparent=False), "
                "'offset': (3, 8, 0), 'extent': (6, 6, 12)},",
                "        {'sprite': SpriteRef(id=3, pal=0, is_global=True, "
                "use_recolour=True, always_transparent=False, no_transparent=False), "
                "'offset': (3, 3, 0), 'extent': (5, 3, 12)},",
                "        {'sprite': SpriteRef(id=3, pal=0, is_global=True, "
                "use_recolour=True, always_transparent=False, no_transparent=False), "
                "'offset': (2, 253, 0), 'extent': (5, 3, 12)},",
                "        {'sprite': SpriteRef(id=2, pal=0, is_global=True, "
                "use_recolour=True, always_transparent=False, no_transparent=False), "
                "'offset': (10, 253, 0), 'extent': (3, 5, 12)},",
                "        {'sprite': SpriteRef(id=9, pal=0, is_global=True, "
                "use_recolour=True, always_transparent=False, no_transparent=False), "
                "'offset': (0, 0, 0), 'extent': (1, 16, 4)},",
                "        {'sprite': SpriteRef(id=10, pal=0, is_global=True, "
                "use_recolour=True, always_transparent=False, no_transparent=False), "
                "'offset': (0, 15, 0), 'extent': (16, 1, 4)},",
                "    ],",
                ")",
            ]
        )
        output = _convert(source)
        # Layout jest generowany
        self.assertIn("spritelayout sprite_layout_2 {", output)
        self.assertIn("ground {", output)
        # Wszystkie 4 offsety (15, 25, 35, 45) pasują do pól sprite buildingów
        # (nie ma ostrzeżenia "does not match any field")
        self.assertNotIn("does not match any field", output)
        # 2-bajtowe modyfikacje sprite (size=130 = ADD) są obsługiwane
        self.assertNotIn("unsupported sprite modification", output)
        # Każdy offset generuje wyrażenie dodawania bez masek
        self.assertEqual(output.count("param[0x11]"), 4)
        self.assertNotIn("& 0xFFFF", output)
        # Buildingi z globalnymi sprite'ami są obecne
        self.assertIn("building {", output)


class ModifySpritesExtendedLayoutNoModifyTests(unittest.TestCase):
    """Layout bez ModifySprites generuje identyczny wynik jak wcześniej."""

    def test_layout_without_modify_sprites_unchanged(self) -> None:
        """ExtendedSpriteLayout bez ModifySprites działa jak dotychczas."""
        source = _layout_with_ground(_bbox_sprite(1))
        output = _convert(source)
        self.assertIn("spritelayout sprite_layout_1 {", output)
        self.assertIn("sprite: 1;", output)
        self.assertIn("xoffset: 3;", output)
        self.assertIn("yoffset: 8;", output)
        self.assertIn("zoffset: 0;", output)
        self.assertNotIn("param[", output)


class ParamHexIndexFormattingTests(unittest.TestCase):
    """Indeksy param[] zawsze szesnastkowe z prefiksem 0x i min. 2 cyframi."""

    def _replace_sprite(self, num: int) -> str:
        return _convert(
            "ModifySprites([{'num': %d, 'size': 4, 'offset': 8}])"
            % num
            + "\n"
            + _layout_with_ground(_bbox_sprite(1))
        )

    def test_param_index_zero(self) -> None:
        output = self._replace_sprite(0)
        self.assertIn("sprite: param[0x00];", output)

    def test_param_small_indices(self) -> None:
        for num, expected in [(1, "0x01"), (5, "0x05"), (9, "0x09")]:
            with self.subTest(num=num):
                output = self._replace_sprite(num)
                self.assertIn(f"sprite: param[{expected}];", output)

    def test_param_indices_above_nine(self) -> None:
        for num, expected in [(10, "0x0A"), (17, "0x11"), (20, "0x14")]:
            with self.subTest(num=num):
                output = self._replace_sprite(num)
                self.assertIn(f"sprite: param[{expected}];", output)

    def test_param_index_255(self) -> None:
        output = self._replace_sprite(255)
        self.assertIn("sprite: param[0xFF];", output)

    def test_param_index_above_255(self) -> None:
        output = self._replace_sprite(256)
        self.assertIn("sprite: param[0x100];", output)

    def test_param_index_in_add_expression(self) -> None:
        output = _convert(
            "ModifySprites([{'num': 256, 'size': 130, 'offset': 8}])"
            + "\n"
            + _layout_with_ground(_bbox_sprite(1))
        )
        self.assertIn("sprite: 1 + param[0x100];", output)

    def test_no_decimal_param_indices(self) -> None:
        for num in [0, 1, 9, 10, 17, 20, 255, 256, 1000]:
            with self.subTest(num=num):
                output = self._replace_sprite(num)
                self.assertNotIn(f"param[{num}];", output)


if __name__ == "__main__":
    unittest.main()
