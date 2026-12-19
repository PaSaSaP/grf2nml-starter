import ast
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import mock

from grf2nml.converter import convert
from grf2nml.generator import (
    ACTION2_VARIABLE_TABLES,
    generate_switch,
)
from grf2nml.generator.variable_sizes import (
    SizeOverrideError,
    SizeOverrideSet,
    known_variable_names,
    load_size_overrides,
    parse_size_overrides,
    resolve_size_override_set,
)
from grf2nml.main import main
from grf2nml.parser import Node

SAMPLES = Path(__file__).parent / "samples"


def make_node(source: str) -> Node:
    statement = ast.parse(source).body[0]
    if isinstance(statement, ast.Assign):
        name = statement.targets[0].id
        call = statement.value
    else:
        name = None
        call = statement.value
    return Node(call.func.id, name, call, 1, source)


def house_switch(code: str, ref_id: int = 1) -> Node:
    source = (
        f"Switch(feature=FEAT_HOUSES, ref_id={ref_id}, related_scope=False, "
        f"code={code!r}, ranges={{0xFFFF: CB(0)}}, default=CB(1))"
    )
    return make_node(source)


def industry_switch(
    code: str,
    ranges: str = "{1: CB(0)}",
    default: str = "CB(9)",
    contexts: dict[str, str] | None = None,
) -> Node:
    source = (
        f"Switch(feature=FEAT_INDUSTRIES, ref_id=1, related_scope=False, "
        f"code={code!r}, ranges={ranges}, default={default})"
    )
    return make_node(source)


def train_switch(
    code: str,
    ranges: str = "{1: CB(0)}",
    default: str = "CB(9)",
    contexts: dict[str, str] | None = None,
) -> Node:
    source = (
        f"Switch(feature=FEAT_TRAINS, ref_id=1, related_scope=False, "
        f"code={code!r}, ranges={ranges}, default={default})"
    )
    return make_node(source)


class SizeOverrideParsingTests(unittest.TestCase):
    def test_parses_names_values_comments_blank_lines_and_whitespace(self) -> None:
        text = (
            "# variable size overrides\n"
            "\n"
            "other_house_count_town = 16\n"
            "   old_house_count_town   =   8   # trailing comment\n"
            "\n"
            "nearby_tile_slope=32\n"
        )
        self.assertEqual(
            parse_size_overrides(text, known_variable_names()),
            {
                "other_house_count_town": 16,
                "old_house_count_town": 8,
                "nearby_tile_slope": 32,
            },
        )

    def test_accepts_empty_config(self) -> None:
        self.assertEqual(parse_size_overrides("", known_variable_names()), {})

    def test_rejects_zero_negative_and_text_with_line_numbers(self) -> None:
        cases = (
            ("other_house_count_town = 0\n", 1),
            ("old_house_count_town = -1\n", 1),
            ("nearby_tile_slope = wide\n", 1),
            (
                "other_house_count_town = 16\n"
                "old_house_count_town = 0\n",
                2,
            ),
        )
        for text, line_number in cases:
            with self.subTest(text=text):
                with self.assertRaises(SizeOverrideError) as context:
                    parse_size_overrides(text, known_variable_names())
                self.assertIn(f"Line {line_number}", str(context.exception))
                self.assertIn("positive integer", str(context.exception))

    def test_rejects_malformed_entry(self) -> None:
        with self.assertRaises(SizeOverrideError) as context:
            parse_size_overrides(
                "other_house_count_town 16\n", known_variable_names()
            )
        self.assertIn("Line 1", str(context.exception))
        self.assertIn("expected 'name = size'", str(context.exception))

    def test_rejects_empty_name(self) -> None:
        with self.assertRaises(SizeOverrideError) as context:
            parse_size_overrides("= 8\n", known_variable_names())
        self.assertIn("Line 1", str(context.exception))
        self.assertIn("variable name is empty", str(context.exception))

    def test_rejects_unknown_variable_name(self) -> None:
        with self.assertRaises(SizeOverrideError) as context:
            parse_size_overrides(
                "definitely_not_a_variable = 8\n", known_variable_names()
            )
        self.assertIn("unknown NML variable", str(context.exception))
        self.assertIn("definitely_not_a_variable", str(context.exception))

    def test_load_missing_file_raises_clear_error(self) -> None:
        with TemporaryDirectory() as tmp:
            missing = Path(tmp) / "missing.txt"
            with self.assertRaises(SizeOverrideError) as context:
                load_size_overrides(missing)
            self.assertIn("Cannot read size override config", str(context.exception))
            self.assertIn(str(missing), str(context.exception))

    def test_load_valid_file(self) -> None:
        with TemporaryDirectory() as tmp:
            config = Path(tmp) / "sizes.txt"
            config.write_text(
                "# comment\nother_house_count_town = 16\n",
                encoding="utf-8",
            )
            self.assertEqual(
                load_size_overrides(config),
                {"other_house_count_town": 16},
            )

    def test_load_file_handles_bom_and_crlf(self) -> None:
        with TemporaryDirectory() as tmp:
            config = Path(tmp) / "sizes.txt"
            config.write_text(
                "other_house_count_town = 16\r\n"
                "nearby_tile_slope=8\r\n",
                encoding="utf-8-sig",
            )
            self.assertEqual(
                load_size_overrides(config),
                {"other_house_count_town": 16, "nearby_tile_slope": 8},
            )


class SizeOverrideSetTests(unittest.TestCase):
    def test_override_changes_only_size_and_preserves_other_fields(self) -> None:
        original = ACTION2_VARIABLE_TABLES["FEAT_HOUSES"]["nearby_tile_slope"]
        overrides = resolve_size_override_set({"nearby_tile_slope": 8})
        self.assertIsInstance(overrides, SizeOverrideSet)
        updated = overrides.action2_tables["FEAT_HOUSES"]["nearby_tile_slope"]

        self.assertEqual(updated["var"], original["var"])
        self.assertEqual(updated["start"], original["start"])
        self.assertEqual(
            updated["param_function"], original["param_function"]
        )
        self.assertEqual(updated["size"], 8)
        self.assertIsNot(updated, original)
        self.assertEqual(original["size"], 5)

        untouched = overrides.action2_tables["FEAT_HOUSES"][
            "other_house_count_map"
        ]
        self.assertIs(
            untouched,
            ACTION2_VARIABLE_TABLES["FEAT_HOUSES"]["other_house_count_map"],
        )

    def test_original_table_is_not_mutated(self) -> None:
        resolve_size_override_set(
            {"other_house_count_town": 16, "nearby_tile_slope": 8}
        )
        entry = ACTION2_VARIABLE_TABLES["FEAT_HOUSES"]["other_house_count_town"]
        self.assertEqual(entry["size"], 8)
        slope = ACTION2_VARIABLE_TABLES["FEAT_HOUSES"]["nearby_tile_slope"]
        self.assertEqual(slope["size"], 5)

    def test_mapping_and_file_produce_same_tables(self) -> None:
        overrides = {"other_house_count_town": 16, "nearby_tile_slope": 8}
        from_mapping = resolve_size_override_set(overrides)
        with TemporaryDirectory() as tmp:
            config = Path(tmp) / "sizes.txt"
            config.write_text(
                "other_house_count_town=16\n"
                "nearby_tile_slope = 8\n",
                encoding="utf-8",
            )
            from_file = resolve_size_override_set(config)
        self.assertEqual(
            from_mapping.action2_tables, from_file.action2_tables
        )
        self.assertEqual(
            from_mapping.variable_index, from_file.variable_index
        )

    def test_rejects_invalid_mapping_values(self) -> None:
        for value in (0, -1, "16", True):
            with self.subTest(value=value):
                with self.assertRaises(SizeOverrideError):
                    resolve_size_override_set({"other_house_count_town": value})

    def test_rejects_unknown_mapping_name(self) -> None:
        with self.assertRaises(SizeOverrideError) as context:
            resolve_size_override_set({"not_a_variable": 8})
        self.assertIn("unknown NML variable", str(context.exception))


class SizeOverrideGenerationTests(unittest.TestCase):
    def test_single_override_recognizes_previous_nonmatching_range(self) -> None:
        node = house_switch("var(0x61, 0, 0xFFFF)")
        baseline = generate_switch(node)
        self.assertIn("var[0x61, 0, 0xFFFF]", baseline)
        self.assertNotIn("other_house_count_town", baseline)

        overridden = generate_switch(
            node, size_config={"other_house_count_town": 16}
        )
        self.assertIn("other_house_count_town", overridden)
        self.assertNotIn("var[0x61, 0, 0xFFFF]", overridden)

    def test_multiple_overrides_apply_per_variable(self) -> None:
        config = {
            "other_house_count_town": 16,
            "old_house_count_town": 16,
        }
        other = generate_switch(
            house_switch("var(0x61, 0, 0xFFFF)"), size_config=config
        )
        old = generate_switch(
            house_switch("var(0x60, 0, 0xFFFF)"), size_config=config
        )
        self.assertIn("other_house_count_town", other)
        self.assertNotIn("old_house_count_town", other)
        self.assertIn("old_house_count_town", old)
        self.assertNotIn("other_house_count_town", old)

        only_other = generate_switch(
            house_switch("var(0x60, 0, 0xFFFF)"),
            size_config={"other_house_count_town": 16},
        )
        self.assertIn("var[0x60, 0, 0xFFFF]", only_other)
        self.assertNotIn("old_house_count_town", only_other)

    def test_var_start_and_param_function_are_preserved(self) -> None:
        original = ACTION2_VARIABLE_TABLES["FEAT_HOUSES"]["nearby_tile_slope"]
        overridden = generate_switch(
            house_switch("var(0x62, 0, 0xFF, 0)"),
            size_config={"nearby_tile_slope": 8},
        )
        self.assertIn("nearby_tile_slope(0, 0)", overridden)
        self.assertNotIn("var[0x62, 0, 0xFF, 0]", overridden)

        # Overriding another variable must not change this entry's var/start.
        unaffected = generate_switch(
            house_switch("var(0x62, 0, 0x1F, 0)"),
            size_config={"other_house_count_town": 16},
        )
        self.assertIn("nearby_tile_slope(0, 0)", unaffected)
        self.assertNotIn("var[0x62, 0, 0x1F, 0]", unaffected)
        self.assertEqual(original["var"], 0x62)
        self.assertEqual(original["start"], 0)
        self.assertEqual(original["param_function"], "signed_tile_offset")

    def test_no_config_and_empty_config_match_baseline(self) -> None:
        node = house_switch("var(0x61, 0, 0xFFFF)")
        baseline = generate_switch(node)
        self.assertEqual(baseline, generate_switch(node, size_config=""))
        self.assertEqual(
            baseline,
            generate_switch(node, size_config=SizeOverrideSet.from_mapping({})),
        )

    def test_override_is_non_destructive_across_runs(self) -> None:
        node = house_switch("var(0x61, 0, 0xFFFF)")
        first = generate_switch(node)
        generate_switch(node, size_config={"other_house_count_town": 16})
        second = generate_switch(node)
        self.assertEqual(first, second)
        self.assertEqual(
            ACTION2_VARIABLE_TABLES["FEAT_HOUSES"][
                "other_house_count_town"
            ]["size"],
            8,
        )

    def test_convert_with_config_file(self) -> None:
        input_source = (
            "ref_1 = Switch(feature=HOUSE, ref_id=1, related_scope=False, "
            "code='var(0x61, 0, 0xFFFF)', ranges={0xFFFF: CB(0)}, "
            "default=CB(1))\n"
            "ref_2 = Switch(feature=HOUSE, ref_id=2, related_scope=False, "
            "code='var(0x60, 0, 0xFFFF)', ranges={0xFFFF: CB(0)}, "
            "default=CB(1))\n"
            "ref_3 = Switch(feature=HOUSE, ref_id=3, related_scope=False, "
            "code='var(0x62, 0, 0xFF, 0)', ranges={0xFF: CB(0)}, "
            "default=CB(1))\n"
        )
        with TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            input_path = tmp_path / "input.py"
            input_path.write_text(input_source, encoding="utf-8")
            config = tmp_path / "sizes.txt"
            config.write_text(
                "# overrides\n"
                "other_house_count_town=16\n"
                "old_house_count_town = 16\n"
                "nearby_tile_slope   =   8  # width\n",
                encoding="utf-8",
            )
            output = tmp_path / "out.nml"
            convert(
                str(input_path),
                str(output),
                size_config=str(config),
            )
            text = output.read_text(encoding="utf-8")
            self.assertIn("other_house_count_town", text)
            self.assertIn("old_house_count_town", text)
            self.assertIn("nearby_tile_slope(0, 0)", text)
            self.assertNotIn("var[0x61, 0, 0xFFFF]", text)
            self.assertNotIn("var[0x60, 0, 0xFFFF]", text)
            self.assertNotIn("var[0x62, 0, 0xFF, 0]", text)

    def test_convert_without_config_stays_raw(self) -> None:
        input_source = (
            "ref_1 = Switch(feature=HOUSE, ref_id=1, related_scope=False, "
            "code='var(0x61, 0, 0xFFFF)', ranges={0xFFFF: CB(0)}, "
            "default=CB(1))\n"
        )
        with TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            input_path = tmp_path / "input.py"
            input_path.write_text(input_source, encoding="utf-8")
            output = tmp_path / "out.nml"
            convert(str(input_path), str(output))
            text = output.read_text(encoding="utf-8")
            self.assertIn("var[0x61, 0, 0xFFFF]", text)
            self.assertNotIn("other_house_count_town", text)

    def test_empty_config_file_does_not_change_output(self) -> None:
        input_source = (
            "ref_1 = Switch(feature=HOUSE, ref_id=1, related_scope=False, "
            "code='var(0x61, 0, 0xFFFF)', ranges={0xFFFF: CB(0)}, "
            "default=CB(1))\n"
        )
        with TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            input_path = tmp_path / "input.py"
            input_path.write_text(input_source, encoding="utf-8")
            config = tmp_path / "empty.txt"
            config.write_text("# no overrides\n\n", encoding="utf-8")
            with_config = tmp_path / "with.nml"
            without_config = tmp_path / "without.nml"
            convert(str(input_path), str(with_config), size_config=str(config))
            convert(str(input_path), str(without_config))
            self.assertEqual(
                with_config.read_text(encoding="utf-8"),
                without_config.read_text(encoding="utf-8"),
            )

    def test_convert_accepts_mapping_size_config(self) -> None:
        input_source = (
            "ref_1 = Switch(feature=HOUSE, ref_id=1, related_scope=False, "
            "code='var(0x61, 0, 0xFFFF)', ranges={0xFFFF: CB(0)}, "
            "default=CB(1))\n"
        )
        with TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            input_path = tmp_path / "input.py"
            input_path.write_text(input_source, encoding="utf-8")
            output = tmp_path / "out.nml"
            convert(
                str(input_path),
                str(output),
                size_config={"other_house_count_town": 16},
            )
            text = output.read_text(encoding="utf-8")
            self.assertIn("other_house_count_town", text)
            self.assertNotIn("var[0x61, 0, 0xFFFF]", text)

    def test_convert_accepts_size_override_set(self) -> None:
        input_source = (
            "ref_1 = Switch(feature=HOUSE, ref_id=1, related_scope=False, "
            "code='var(0x61, 0, 0xFFFF)', ranges={0xFFFF: CB(0)}, "
            "default=CB(1))\n"
        )
        with TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            input_path = tmp_path / "input.py"
            input_path.write_text(input_source, encoding="utf-8")
            output = tmp_path / "out.nml"
            convert(
                str(input_path),
                str(output),
                size_config=SizeOverrideSet.from_mapping(
                    {"other_house_count_town": 16}
                ),
            )
            text = output.read_text(encoding="utf-8")
            self.assertIn("other_house_count_town", text)
            self.assertNotIn("var[0x61, 0, 0xFFFF]", text)

    def test_cli_with_size_config(self) -> None:
        input_source = (
            "ref_1 = Switch(feature=HOUSE, ref_id=1, related_scope=False, "
            "code='var(0x61, 0, 0xFFFF)', ranges={0xFFFF: CB(0)}, "
            "default=CB(1))\n"
        )
        with TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            input_path = tmp_path / "input.py"
            input_path.write_text(input_source, encoding="utf-8")
            config = tmp_path / "sizes.txt"
            config.write_text(
                "other_house_count_town = 16\n", encoding="utf-8"
            )
            output = tmp_path / "out.nml"
            argv = [
                "grf2nml",
                str(input_path),
                "-o",
                str(output),
                "--size-config",
                str(config),
            ]
            with mock.patch.object(sys, "argv", argv):
                main()
            text = output.read_text(encoding="utf-8")
            self.assertIn("other_house_count_town", text)
            self.assertNotIn("var[0x61, 0, 0xFFFF]", text)

    def test_cli_without_size_config_matches_convert(self) -> None:
        input_source = (
            "ref_1 = Switch(feature=HOUSE, ref_id=1, related_scope=False, "
            "code='var(0x61, 0, 0xFFFF)', ranges={0xFFFF: CB(0)}, "
            "default=CB(1))\n"
        )
        with TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            input_path = tmp_path / "input.py"
            input_path.write_text(input_source, encoding="utf-8")
            cli_output = tmp_path / "cli.nml"
            api_output = tmp_path / "api.nml"
            argv = [
                "grf2nml",
                str(input_path),
                "-o",
                str(cli_output),
            ]
            with mock.patch.object(sys, "argv", argv):
                main()
            convert(str(input_path), str(api_output))
            self.assertEqual(
                cli_output.read_text(encoding="utf-8"),
                api_output.read_text(encoding="utf-8"),
            )
            self.assertIn(
                "var[0x61, 0, 0xFFFF]",
                cli_output.read_text(encoding="utf-8"),
            )

    def test_cli_invalid_size_config_exits_nonzero_without_output(self) -> None:
        input_source = (
            "ref_1 = Switch(feature=HOUSE, ref_id=1, related_scope=False, "
            "code='var(0x61, 0, 0xFFFF)', ranges={0xFFFF: CB(0)}, "
            "default=CB(1))\n"
        )
        for bad_config in (
            "other_house_count_town = 0\n",
            "definitely_not_a_variable = 8\n",
            "other_house_count_town 16\n",
        ):
            with self.subTest(bad_config=bad_config):
                with TemporaryDirectory() as tmp:
                    tmp_path = Path(tmp)
                    input_path = tmp_path / "input.py"
                    input_path.write_text(input_source, encoding="utf-8")
                    config = tmp_path / "bad.txt"
                    config.write_text(bad_config, encoding="utf-8")
                    output = tmp_path / "out.nml"
                    argv = [
                        "grf2nml",
                        str(input_path),
                        "-o",
                        str(output),
                        "--size-config",
                        str(config),
                    ]
                    with mock.patch.object(sys, "argv", argv):
                        with self.assertRaises(SystemExit) as context:
                            main()
                    self.assertNotEqual(context.exception.code, 0)
                    self.assertFalse(output.exists())

    def test_cli_missing_size_config_exits_nonzero_without_output(self) -> None:
        input_source = (
            "ref_1 = Switch(feature=HOUSE, ref_id=1, related_scope=False, "
            "code='var(0x61, 0, 0xFFFF)', ranges={0xFFFF: CB(0)}, "
            "default=CB(1))\n"
        )
        with TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            input_path = tmp_path / "input.py"
            input_path.write_text(input_source, encoding="utf-8")
            output = tmp_path / "out.nml"
            argv = [
                "grf2nml",
                str(input_path),
                "-o",
                str(output),
                "--size-config",
                str(tmp_path / "missing.txt"),
            ]
            with mock.patch.object(sys, "argv", argv):
                with self.assertRaises(SystemExit) as context:
                    main()
            self.assertNotEqual(context.exception.code, 0)
            self.assertFalse(output.exists())


class FullPipelineGlobalTests(unittest.TestCase):
    SOURCE = "\n".join(
        [
            "ref_loc_child = Switch(feature=INDUSTRY, ref_id=20, "
            "related_scope=False, code='extra_callback_info2', "
            "ranges={0: CB(42), 1: ref_rand, 2: ref_fund, 3: ref_prosp}, "
            "default=CB(0))",
            "ref_loc = Switch(feature=INDUSTRY, ref_id=21, "
            "related_scope=False, code='build_type', "
            "ranges={1: ref_loc_child}, default=CB(0))",
            "ref_cb = Switch(feature=INDUSTRY, ref_id=22, "
            "related_scope=False, code='current_callback', "
            "ranges={0x28: ref_loc}, default=CB(0))",
            "Action3(feature=INDUSTRY, ids=[1], default=ref_cb)",
            "climate = Switch(feature=FEAT_GLOBALVARS, ref_id=300, "
            "related_scope=False, code='var(0x03, 0, 0xFF)', "
            "ranges={1: CB(1024)}, default=CB(0))",
            "house = Switch(feature=HOUSE, ref_id=400, related_scope=False, "
            "code='var(0x61, 0, 0xFFFF)', ranges={0xFFFF: CB(0)}, "
            "default=CB(1))",
        ]
    )

    def _convert(self, tmp: Path, size_config=None) -> str:
        input_path = tmp / "input.py"
        output_path = tmp / "out.nml"
        input_path.write_text(self.SOURCE, encoding="utf-8")
        convert(
            str(input_path),
            str(output_path),
            size_config=size_config,
        )
        return output_path.read_text(encoding="utf-8")

    def test_full_nml_with_size_override_uses_global_contexts(self) -> None:
        with TemporaryDirectory() as tmp:
            output = self._convert(
                Path(tmp), {"other_house_count_town": 16}
            )
        self.assertIn("IND_CREATION_RANDOM: ref_rand;", output)
        self.assertIn("CLIMATE_ARCTIC: return 1024;", output)
        self.assertIn("other_house_count_town", output)
        self.assertNotIn("var[0x61, 0, 0xFFFF]", output)
        self.assertNotIn("var[0x18", output)

    def test_full_nml_without_size_config_keeps_raw_variable(self) -> None:
        with TemporaryDirectory() as tmp:
            output = self._convert(Path(tmp))
        self.assertIn("IND_CREATION_RANDOM: ref_rand;", output)
        self.assertIn("CLIMATE_ARCTIC: return 1024;", output)
        self.assertIn("var[0x61, 0, 0xFFFF]", output)


class VariableConstantContextRegressionTests(unittest.TestCase):
    def test_climate_full_width_maps_to_constant(self) -> None:
        output = generate_switch(
            industry_switch("var(0x03, 0, 0xFF)", "{1: CB(1024)}")
        )
        self.assertIn("CLIMATE_ARCTIC: return 1024;", output)
        self.assertNotIn("var[0x3", output)

    def test_climate_bracket_full_width_maps_to_constant(self) -> None:
        output = generate_switch(
            industry_switch("var[0x03, 0, 0xFF]", "{1: CB(1024)}")
        )
        self.assertIn("CLIMATE_ARCTIC: return 1024;", output)
        self.assertNotIn("var[0x3", output)

    def test_climate_partial_slice_stays_raw(self) -> None:
        output = generate_switch(
            industry_switch("var(0x03, 0, 0x7F)", "{1: CB(1024)}")
        )
        self.assertIn("var[0x3, 0, 0x7F]", output)
        self.assertNotIn("CLIMATE_ARCTIC", output)

    def test_extra_callback_info2_ind_creation_full_width(self) -> None:
        contexts = {"extra_callback_info2": "ind_creation"}
        for code in (
            "var(0x18, 0, 0xFFFFFFFF)",
            "var[0x18, 0, 0xFFFFFFFF]",
        ):
            with self.subTest(code=code):
                output = generate_switch(
                    industry_switch(code, "{1: CB(0)}", contexts=contexts),
                    contexts,
                )
                self.assertIn("IND_CREATION_RANDOM: return 0;", output)
                self.assertNotIn("var[0x18", output)

    def test_extra_callback_info1_sound_event_full_width(self) -> None:
        contexts = {"extra_callback_info1": "sound_event"}
        for code in (
            "var(0x10, 0, 0xFFFFFFFF)",
            "var[0x10, 0, 0xFFFFFFFF]",
        ):
            with self.subTest(code=code):
                output = generate_switch(
                    train_switch(code, "{1: CB(0)}", contexts=contexts),
                    contexts,
                )
                self.assertIn("SOUND_EVENT_START: return 0;", output)
                self.assertNotIn("var[0x10", output)


if __name__ == "__main__":
    unittest.main()