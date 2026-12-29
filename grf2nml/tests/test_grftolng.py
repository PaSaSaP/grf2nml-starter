import sys
from pathlib import Path
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent / "scripts"))

from grftolng import decode_grf, utf8_length  # noqa: E402


class DecodeGrfLatin1Tests(unittest.TestCase):
    """Latin-1 mode (default) decoding tests."""

    def test_latin1_e4_gives_ae(self):
        result, warnings = decode_grf(b"Allm \xe4 n")
        self.assertEqual(result, "Allm [CTRL:E4] n")
        self.assertEqual(warnings, ["Unknown control code: 0xE4"])

    def test_latin1_f6_gives_ouml(self):
        result, warnings = decode_grf(b"\xf6")
        self.assertEqual(result, "\u00f6")
        self.assertEqual(warnings, [])

    def test_latin1_fc_gives_uuml(self):
        result, warnings = decode_grf(b"\xfc")
        self.assertEqual(result, "\u00fc")
        self.assertEqual(warnings, [])

    def test_latin1_bytes_80_9f_e4_ff(self):
        result, warnings = decode_grf(bytes([0x80, 0x9F, 0xE4, 0xFF]))
        self.assertEqual(result, "{STRING}[CTRL:9F][CTRL:E4]\u00ff")
        self.assertEqual(warnings, ["Unknown control code: 0x9F", "Unknown control code: 0xE4"])

    def test_latin1_utf8_bytes_stay_latin1(self):
        """Valid UTF-8 sequence bytes in Latin-1 mode must not be decoded as UTF-8."""
        result, warnings = decode_grf(b"\xc3\xa4\xc3\xb6\xc3\xbc")
        self.assertEqual(result, "\u00e4\u00f6\u00fc")
        self.assertEqual(warnings, [])

    def test_latin1_m_f6_kki(self):
        """b'M\\xf6kki' decodes as Latin-1 text 'Mökki', not a control code."""
        result, warnings = decode_grf(b"M\xf6kki")
        self.assertEqual(result, "M\u00f6kki")
        self.assertEqual(warnings, [])
        result, warnings = decode_grf(b"")
        self.assertEqual(result, "")
        self.assertEqual(warnings, [])

    def test_latin1_ascii_control_0d(self):
        result, warnings = decode_grf(b"Hello\rWorld")
        self.assertEqual(result, "Hello{}World")
        self.assertEqual(warnings, [])

    def test_latin1_ascii_control_0e(self):
        result, warnings = decode_grf(b"\x0e")
        self.assertEqual(result, "{TINYFONT}")
        self.assertEqual(warnings, [])

    def test_latin1_ascii_control_0f(self):
        result, warnings = decode_grf(b"\x0f")
        self.assertEqual(result, "{BIGFONT}")
        self.assertEqual(warnings, [])

    def test_latin1_ascii_0x7b_is_brace(self):
        """0x7B is ASCII '{', not a TAGS entry, in Latin-1 mode."""
        result, warnings = decode_grf(b"Hello\x7bWorld")
        self.assertEqual(result, "Hello{World")
        self.assertEqual(warnings, [])

    def test_latin1_0x9a_is_latin1_char(self):
        """0x9A is a Latin-1 character, not an extended code marker, in Latin-1 mode."""
        result, warnings = decode_grf(b"\x9a")
        self.assertEqual(result, "[CTRL:9A]")
        self.assertEqual(warnings, ["Unknown control code: 0x9A"])

    def test_latin1_unknown_byte_0x01_is_text(self):
        """0x01 is not a recognized control code in Latin-1 mode; it is plain text."""
        result, warnings = decode_grf(b"\x01")
        self.assertEqual(result, "\u0001")
        self.assertEqual(warnings, [])

    def test_latin1_grammatical_marker_9a_14(self):
        """0x9A 0x14 in Latin-1 mode are two Latin-1 characters, not CASE_BEGIN."""
        result, warnings = decode_grf(b"\x9a\x14")
        self.assertEqual(result, "[CTRL:9A]\x14")
        self.assertEqual(warnings, ["Unknown control code: 0x9A"])


class DecodeGrfUtf8Tests(unittest.TestCase):
    """UTF-8 mode (activated by C3 9E marker) decoding tests."""

    def test_utf8_marker_removed(self):
        result, warnings = decode_grf(b"\xc3\x9e")
        self.assertEqual(result, "")
        self.assertEqual(warnings, [])

    def test_utf8_marker_plus_valid_text(self):
        result, warnings = decode_grf(b"\xc3\x9e\xc3\xa4")
        self.assertEqual(result, "\u00e4")
        self.assertEqual(warnings, [])

    def test_utf8_ee_80_80_gives_ctrl_00(self):
        """U+E000 (EE 80 80) maps to control code 0x00."""
        result, warnings = decode_grf(b"\xc3\x9e\xee\x80\x80")
        self.assertEqual(result, "\ue000")
        self.assertEqual(warnings, [])

    def test_utf8_ee_82_a4_gives_ctrl_a4(self):
        """U+E0A4 (EE 82 A4) maps to control code 0xA4."""
        result, warnings = decode_grf(b"\xc3\x9e\xee\x82\xa4")
        self.assertEqual(result, "\ue0a4")
        self.assertEqual(warnings, [])

    def test_utf8_pua_e000_gives_ctrl_00(self):
        """U+E000 is at the start of the PUA range, maps to control code 0x00."""
        result, warnings = decode_grf(b"\xc3\x9e\xee\x80\x80")
        self.assertEqual(result, "\ue000")

    def test_utf8_pua_e0ff_gives_ctrl_ff(self):
        """U+E0FF (EE 83 BF) maps to control code 0xFF."""
        result, warnings = decode_grf(b"\xc3\x9e\xee\x83\xbf")
        self.assertEqual(result, "\ue0ff")
        self.assertEqual(warnings, [])

    def test_utf8_invalid_sequence_is_control(self):
        result, warnings = decode_grf(b"\xc3\x9e\xc0")
        self.assertEqual(result, "[CTRL:C0]")
        self.assertEqual(warnings, ["Unknown control code: 0xC0"])

    def test_utf8_incomplete_sequence_at_end(self):
        result, warnings = decode_grf(b"\xc3\x9e\xc3")
        self.assertEqual(result, "[CTRL:C3]")
        self.assertEqual(warnings, ["Unknown control code: 0xC3"])

    def test_utf8_continuation_byte_without_lead(self):
        """0x80 standalone in UTF-8 mode is a TAGS entry (STRING)."""
        result, warnings = decode_grf(b"\xc3\x9e\x80")
        self.assertEqual(result, "{STRING}")
        self.assertEqual(warnings, [])

    def test_utf8_ascii_control_below_0x20(self):
        result, warnings = decode_grf(b"\xc3\x9e\x0d")
        self.assertEqual(result, "{}")
        self.assertEqual(warnings, [])

    def test_utf8_ttd_char_0xad(self):
        """U+E0AD (EE 82 AD) maps to code 0xAD which is in TTD_CHARS."""
        result, warnings = decode_grf(b"\xc3\x9e\xee\x82\xad")
        self.assertEqual(result, "\ue0ad")
        self.assertEqual(warnings, [])

    def test_utf8_extended_9a_10_case_value(self):
        """U+E09A (EE 82 9A) followed by ext 0x10 and index 0x05."""
        result, warnings = decode_grf(b"\xc3\x9e\xee\x82\x9a\x10\x05")
        self.assertEqual(result, "[[CASE_VALUE:05]]")
        self.assertEqual(warnings, [])

    def test_utf8_pua_0x18_is_unknown_ctrl(self):
        """U+E018 (EE 80 98) maps to code 0x18 which is not in TAGS; it is unknown ctrl."""
        result, warnings = decode_grf(b"\xc3\x9e\xee\x80\x98")
        self.assertEqual(result, "\ue018")
        self.assertEqual(warnings, [])

    def test_utf8_multibyte_character(self):
        """Multi-byte UTF-8 character outside PUA range is preserved."""
        result, warnings = decode_grf(b"\xc3\x9e\xe2\x82\xac")
        self.assertEqual(result, "\u20ac")
        self.assertEqual(warnings, [])

    def test_utf8_tag_0x82_date1920_long(self):
        """0x82 standalone in UTF-8 mode is TAGS DATE1920_LONG."""
        result, warnings = decode_grf(b"\xc3\x9e\x82")
        self.assertEqual(result, "{DATE1920_LONG}")
        self.assertEqual(warnings, [])


class DecodeGrfBoundaryTests(unittest.TestCase):
    """Boundary and edge case tests."""

    def test_empty_string(self):
        result, warnings = decode_grf(b"")
        self.assertEqual(result, "")
        self.assertEqual(warnings, [])

    def test_utf8_marker_only(self):
        result, warnings = decode_grf(b"\xc3\x9e")
        self.assertEqual(result, "")
        self.assertEqual(warnings, [])

    def test_latin1_0x80(self):
        result, warnings = decode_grf(b"\x80")
        self.assertEqual(result, "{STRING}")
        self.assertEqual(warnings, [])

    def test_latin1_0x9f(self):
        result, warnings = decode_grf(b"\x9f")
        self.assertEqual(result, "[CTRL:9F]")
        self.assertEqual(warnings, ["Unknown control code: 0x9F"])

    def test_latin1_0xe4(self):
        result, warnings = decode_grf(b"\xe4")
        self.assertEqual(result, "[CTRL:E4]")
        self.assertEqual(warnings, ["Unknown control code: 0xE4"])

    def test_latin1_0xff(self):
        result, warnings = decode_grf(b"\xff")
        self.assertEqual(result, "\u00ff")
        self.assertEqual(warnings, [])

    def test_incomplete_utf8_two_byte_at_end(self):
        result, warnings = decode_grf(b"\xc3\x9e\xc3")
        self.assertEqual(result, "[CTRL:C3]")
        self.assertEqual(warnings, ["Unknown control code: 0xC3"])

    def test_incomplete_utf8_three_byte_at_end(self):
        result, warnings = decode_grf(b"\xc3\x9e\xe2\x82")
        self.assertEqual(result, "[CTRL:E2]{DATE1920_LONG}")
        self.assertEqual(warnings, ["Unknown control code: 0xE2"])

    def test_utf8_null_byte_terminates(self):
        result, warnings = decode_grf(b"\xc3\x9eHello\x00World")
        self.assertEqual(result, "Hello")
        self.assertEqual(warnings, [])


class DecodeGrfExtendedEdgeTests(unittest.TestCase):
    """Additional edge cases: missing/unknown extended codes and boundaries."""

    def test_missing_extended_code_after_9a(self):
        result, warnings = decode_grf(b"\xc3\x9e\xee\x82\x9a")
        self.assertEqual(result, "[GRF:9A]")
        self.assertEqual(warnings, ["Missing extended code after 9A"])

    def test_missing_index_after_9a_10(self):
        result, warnings = decode_grf(b"\xc3\x9e\xee\x82\x9a\x10")
        self.assertEqual(result, "[[CASE_VALUE:?]]")
        self.assertEqual(warnings, ["Missing index after 9A 10"])

    def test_unknown_extended_code(self):
        result, warnings = decode_grf(b"\xc3\x9e\xee\x82\x9a\x13")
        self.assertEqual(result, "[GRF:9A 13]")
        self.assertEqual(warnings, ["Unknown extended code: 0x9A13"])

    def test_case_default_and_end(self):
        result, warnings = decode_grf(
            b"\xc3\x9e\xee\x82\x9a\x14"
            b"\xc3\x9e\xee\x82\x9a\x11"
            b"\xc3\x9e\xee\x82\x9a\x12"
        )
        self.assertEqual(result, "[[CASE_BEGIN]][[CASE_DEFAULT]][[CASE_END]]")
        self.assertEqual(warnings, [])

    def test_utf8_four_byte_character(self):
        result, warnings = decode_grf(b"\xc3\x9e\xf0\x9f\x98\x80")
        self.assertEqual(result, "\U0001F600")
        self.assertEqual(warnings, [])

    def test_utf8_invalid_lead_is_control(self):
        result, warnings = decode_grf(b"\xc3\x9e\xf5")
        self.assertEqual(result, "[CTRL:F5]")
        self.assertEqual(warnings, ["Unknown control code: 0xF5"])

    def test_pua_just_outside_range_preserved(self):
        result, warnings = decode_grf(b"\xc3\x9e\xee\x84\x80")
        self.assertEqual(result, "\ue100")
        self.assertEqual(warnings, [])

    def test_utf8_invalid_lead_is_control(self):
        result, warnings = decode_grf(b"\xc3\x9e\xf5")
        self.assertEqual(result, "[CTRL:F5]")
        self.assertEqual(warnings, ["Unknown control code: 0xF5"])

    def test_utf8_control_between_text(self):
        result, warnings = decode_grf(b"\xc3\x9eHello\x0dWorld")
        self.assertEqual(result, "Hello{}World")
        self.assertEqual(warnings, [])


class TestUtf8Length(unittest.TestCase):
    """Boundary and invalid-sequence checks for utf8_length()."""

    def test_valid_two_byte(self):
        self.assertEqual(utf8_length(bytearray(b"\xc3\xa4"), 0), 2)

    def test_valid_three_byte(self):
        self.assertEqual(utf8_length(bytearray(b"\xe2\x82\xac"), 0), 3)

    def test_valid_four_byte(self):
        self.assertEqual(utf8_length(bytearray(b"\xf0\x9f\x98\x80"), 0), 4)

    def test_truncated_returns_zero(self):
        self.assertEqual(utf8_length(bytearray(b"\xe2\x82"), 0), 0)

    def test_bad_continuation_returns_zero(self):
        self.assertEqual(utf8_length(bytearray(b"\xe2\x28\xa1"), 0), 0)

    def test_overlong_three_byte_returns_zero(self):
        self.assertEqual(utf8_length(bytearray(b"\xe0\x9f\xbf"), 0), 0)

    def test_surrogate_returns_zero(self):
        self.assertEqual(utf8_length(bytearray(b"\xed\xa0\x80"), 0), 0)

    def test_overlong_four_byte_returns_zero(self):
        self.assertEqual(utf8_length(bytearray(b"\xf0\x8f\xbf\xbf"), 0), 0)

    def test_above_unicode_max_returns_zero(self):
        self.assertEqual(utf8_length(bytearray(b"\xf4\x90\x80\x80"), 0), 0)

    def test_invalid_lead_returns_zero(self):
        self.assertEqual(utf8_length(bytearray(b"\xc0\xaf"), 0), 0)
        self.assertEqual(utf8_length(bytearray(b"\xf5\x80\x80\x80"), 0), 0)


if __name__ == "__main__":
    unittest.main()
