
#!/usr/bin/env python3

import ast
import re
import sys
import argparse
from pathlib import Path
from collections.abc import Iterable, Iterator


LANGUAGES = {
    0x00: "english",
    0x02: "german",
    0x03: "french",
    0x04: "spanish",
    0x05: "esperanto",
    0x07: "russian",
    0x10: "belarusian",
    0x15: "czech",
    0x16: "slovak",
    0x18: "bulgarian",
    0x1E: "greek",
    0x1F: "dutch",
    0x24: "hungarian",
    0x27: "italian",
    0x28: "romanian",
    0x2D: "danish",
    0x2E: "swedish",
    0x2F: "norwegian",
    0x30: "polish",
    0x33: "ukrainian",
    0x34: "estonian",
    0x35: "finnish",
    0x36: "portuguese",
    0x37: "brazilian",
    0x38: "croatian",
    0x39: "japanese",
    0x3A: "korean",
    0x3E: "turkish",
    0x42: "thai",
    0x54: "vietnamese",
    0x56: "chinese",
}


TAGS = {
    # Formatting instructions: 0x7B–0x87
    0x7B: "COMMA",
    0x7C: "SIGNED_WORD",
    0x7D: "SIGNED_BYTE",
    0x7E: "UNSIGNED_WORD",
    0x7F: "CURRENCY",
    0x80: "STRING",
    0x81: "STRING",  # Inline string ID follows in next 2 bytes
    0x82: "DATE1920_LONG",
    0x83: "DATE1920_SHORT",
    0x84: "VELOCITY",
    0x85: "POP_WORD",
    0x86: "ROTATE",
    0x87: "VOLUME",

    # Colour codes: 0x88–0x98
    0x88: "BLUE",
    0x89: "SILVER",
    0x8A: "GOLD",
    0x8B: "RED",
    0x8C: "PURPLE",
    0x8D: "LTBROWN",
    0x8E: "ORANGE",
    0x8F: "GREEN",
    0x90: "YELLOW",
    0x91: "DKGREEN",
    0x92: "CREAM",
    0x93: "BROWN",
    0x94: "WHITE",
    0x95: "LTBLUE",
    0x96: "GRAY",
    0x97: "DKBLUE",
    0x98: "BLACK",
}


EXT_TAGS = {
    0x00: "CURRENCY",
    0x01: "CURRENCY",
    0x06: "HEX",
    0x07: "HEX",
    0x08: "HEX",
    0x0B: "HEX",
    0x0D: "WEIGHT",
    0x18: "POWER",
    0x19: "VOLUME_SHORT",
    0x1A: "WEIGHT_SHORT",
    0x1B: "CARGO_LONG",
    0x1C: "CARGO_SHORT",
    0x1D: "CARGO_TINY",
    0x1E: "CARGO_NAME",
    0x1F: "PUSH_COLOUR",
    0x20: "POP_COLOUR",
}


TTD_CHARS = {
    0xAD: "í",
}


# Bytes that are control codes in Latin-1 (non-UTF-8) mode per StringCodes:
# 0x80..0x9D (formatting/colour/extended/reserved) plus the TTD symbols
# 0x9E, 0x9F, 0xA0, 0xAA, 0xAC, 0xAD, 0xAF, 0xB4..0xB9, 0xBC, 0xBD.
# Everything else in 0x80..0xFF is a Latin-1 text character.
_LATIN1_CONTROL = (
    set(range(0x80, 0x9E))
    | {0x9E, 0x9F, 0xA0, 0xAA, 0xAC, 0xAD, 0xAF}
    | set(range(0xB4, 0xBA))
    | {0xBC, 0xBD}
)


def get_control(code: int) -> str | None:
    if code == 0x0D:
        return "{}"
    if code == 0x0E:
        return "{TINYFONT}"
    if code == 0x0F:
        return "{BIGFONT}"
    if code in TAGS:
        return "{" + TAGS[code] + "}"
    return None


def utf8_length(data: bytes | bytearray, i: int) -> int:
    """Return valid UTF-8 sequence length or zero."""

    b = data[i]
    remaining = len(data) - i

    if 0xC2 <= b <= 0xDF:
        length = 2
    elif 0xE0 <= b <= 0xEF:
        length = 3
    elif 0xF0 <= b <= 0xF4:
        length = 4
    else:
        return 0

    if remaining < length:
        return 0

    seq = data[i:i + length]

    if any(not 0x80 <= x <= 0xBF for x in seq[1:]):
        return 0

    if b == 0xE0 and seq[1] < 0xA0:
        return 0
    if b == 0xED and seq[1] > 0x9F:
        return 0
    if b == 0xF0 and seq[1] < 0x90:
        return 0
    if b == 0xF4 and seq[1] > 0x8F:
        return 0

    return length



def decode_grf(data: bytes | bytearray) -> tuple[str, list[str]]:
    out: list[str] = []
    chunk: list[int] = []
    warnings: list[str] = []
    utf8_mode: bool = False

    def flush() -> None:
        if chunk:
            out.append(bytes(chunk).decode("utf-8"))
            chunk.clear()

    def append_control(code: int) -> None:
        if code in TTD_CHARS:
            out.append(TTD_CHARS[code])
            return

        result = get_control(code)

        if result is not None:
            out.append(result)
        else:
            out.append(f"[CTRL:{code:02X}]")
            warnings.append(f"Unknown control code: 0x{code:02X}")

    def append_extended(ext: int, i: int) -> int:
        """Decode an extended 9A code. Returns the new input position."""

        if ext == 0x14:
            flush()
            out.append("[[CASE_BEGIN]]")

        elif ext == 0x10:
            if i >= len(data):
                warnings.append("Missing index after 9A 10")
                out.append("[[CASE_VALUE:?]]")
                return i

            index = data[i]
            i += 1

            flush()
            out.append(f"[[CASE_VALUE:{index:02X}]]")

        elif ext == 0x11:
            flush()
            out.append("[[CASE_DEFAULT]]")

        elif ext == 0x12:
            flush()
            out.append("[[CASE_END]]")

        elif ext in EXT_TAGS:
            flush()
            out.append("{" + EXT_TAGS[ext] + "}")

        else:
            flush()
            out.append(f"[GRF:9A {ext:02X}]")
            warnings.append(f"Unknown extended code: 0x9A{ext:02X}")

        return i

    i = 0

    while i < len(data):
        b = data[i]

        # UTF-8 mode marker: U+00DE (C3 9E)
        if data[i:i + 2] == b"\xC3\x9E":
            flush()
            utf8_mode = True
            i += 2
            continue

        # ASCII
        if b <= 0x7F:
            if b == 0:
                break

            if utf8_mode and b < 0x20:
                flush()
                append_control(b)
            elif not utf8_mode and b in (0x0D, 0x0E, 0x0F):
                flush()
                append_control(b)
            else:
                chunk.append(b)

            i += 1
            continue

        # In Latin-1 (non-UTF-8) mode, all bytes that are not control codes are
        # Latin-1 text characters (StringCodes). No UTF-8 decoding is attempted
        # in Latin-1 mode; UTF-8 is only active after the Thorn marker (C3 9E).
        if not utf8_mode and b not in _LATIN1_CONTROL:
            flush()
            out.append(chr(b))
            i += 1
            continue

        # Valid UTF-8 sequence
        length = utf8_length(data, i)

        if length:
            char = data[i:i + length].decode("utf-8")
            codepoint = ord(char)

            if utf8_mode and 0xE020 <= codepoint <= 0xE0FF:
                code = codepoint & 0xFF

                # Extended GRF code marker: U+E09A
                if code == 0x9A:
                    flush()

                    i += length

                    if i < len(data):
                        ext = data[i]
                        i += 1
                        i = append_extended(ext, i)
                    else:
                        warnings.append("Missing extended code after 9A")
                        out.append("[GRF:9A]")

                    continue

                # Other TTD control codes encoded through the PUA
                flush()
                result = get_control(code)

                if result is not None:
                    out.append(result)
                else:
                    # Preserve ordinary TTD glyphs
                    out.append(char)

            else:
                chunk.extend(data[i:i + length])

            i += length
            continue

        # Invalid UTF-8 sequence or standalone GRF control byte
        flush()
        append_control(b)
        i += 1

    flush()

    return "".join(out), warnings


def get_value(call: ast.Call, name: str) -> ast.AST:
    for kw in call.keywords:
        if kw.arg == name:
            return kw.value
    raise ValueError(f"Missing argument: {name}")


def parse_define_strings(call: ast.Call) -> tuple[str, int, int, list[bytes] | tuple[bytes, ...]]:
    feature_node = get_value(call, "feature")
    lang_node = get_value(call, "lang")
    offset_node = get_value(call, "offset")
    strings_node = get_value(call, "strings")
    feature: str

    if isinstance(feature_node, ast.Name):
        feature = feature_node.id
    else:
        feature = ast.literal_eval(feature_node)

    lang: int = ast.literal_eval(lang_node)
    offset: int = ast.literal_eval(offset_node)
    strings: list[bytes] | tuple[bytes, ...] = ast.literal_eval(strings_node)

    if not isinstance(strings, (list, tuple)):
        raise ValueError("strings must be a list or tuple")

    if not all(isinstance(s, bytes) for s in strings):
        raise ValueError("Every string must be bytes")

    return feature, lang, offset, strings


def _le4_to_int(key: bytes) -> int:
    """Convert a 4-byte little-endian bytes key to an integer."""
    if len(key) != 4:
        raise ValueError(f"Expected 4-byte key, got {len(key)} bytes: {key!r}")
    return int.from_bytes(key, "little")


def find_set_properties(source: str) -> Iterator[ast.Call]:
    """
    Yield every ast.Call node whose function name is ``SetProperties``.
    Mirror of find_define_strings().
    """
    tree = ast.parse(source)

    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue

        func = node.func

        if isinstance(func, ast.Name) and func.id == "SetProperties":
            yield node


def _as_para(value: object) -> dict[bytes, object] | None:
    """Return *value* as a byte-keyed dict, or None if it is not a dict."""
    if not isinstance(value, dict):
        return None

    result: dict[bytes, object] = {}
    for key, item in value.items():
        result[bytes(key)] = item
    return result


def _find_para(props: dict[bytes, object]) -> dict[bytes, object]:
    """
    Return the b'PARA' dict from a SetProperties props structure.

    grftopy may place PARA either at the top level of props or nested inside
    another section such as b'INFO'.  Search one level deep so both layouts
    are handled without over-reaching into the parameter data itself.
    """
    # Top-level PARA (synthesised / test input)
    if b"PARA" in props:
        para = _as_para(props[b"PARA"])
        if para is not None:
            return para

    # One level deeper — real grftopy output puts PARA inside b'INFO'
    for value in props.values():
        if isinstance(value, dict) and b"PARA" in value:
            para = _as_para(value[b"PARA"])
            if para is not None:
                return para

    return {}


def parse_set_properties(call: ast.Call) -> list[tuple[int, str, str]]:
    """
    Extract parameter name/value strings from a SetProperties call.

    Returns a list of ``(lang_id, string_id, text)`` triples, one per
    language × string combination found in PARA → NAME and PARA → VALU.

    Only NAME and VALU entries are extracted; all other keys are ignored.
    """
    props_node = get_value(call, "props")
    props: dict[bytes, object] = ast.literal_eval(props_node)

    if not isinstance(props, dict):
        raise ValueError("SetProperties props must be a dict")

    para = _find_para(props)

    # Collect (lang_id, string_id, text) triples — list preserves order.
    results: list[tuple[int, str, str]] = []

    # Sort parameter keys by their integer value so output is deterministic.
    param_keys = sorted(para.keys(), key=_le4_to_int)

    for param_key in param_keys:
        param_id = _le4_to_int(param_key)
        param_data = _as_para(para[param_key])

        if param_data is None:
            continue

        # --- NAME ---------------------------------------------------------
        name_entries = param_data.get(b"NAME")

        if name_entries is not None and isinstance(name_entries, list):
            # name_entries is a list of (lang_id, bytes) pairs.
            for lid, raw in name_entries:
                decoded, _ = decode_grf(raw)
                string_id = f"STR_PARAM_{param_id}_NAME"
                results.append((lid, string_id, decoded))

        # --- VALU ---------------------------------------------------------
        valu = _as_para(param_data.get(b"VALU"))

        if valu is not None:
            value_keys = sorted(valu.keys(), key=_le4_to_int)

            for value_key in value_keys:
                value_id = _le4_to_int(value_key)
                value_entries = valu[value_key]

                if not isinstance(value_entries, list):
                    continue

                for lid, raw in value_entries:
                    decoded, _ = decode_grf(raw)
                    string_id = f"STR_PARAM_{param_id}_PNAME_{value_id}"
                    results.append((lid, string_id, decoded))

    return results


def find_define_strings(source: str) -> Iterator[ast.Call]:
    tree = ast.parse(source)

    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue

        func = node.func

        if isinstance(func, ast.Name) and func.id == "DefineStrings":
            yield node


def update_lng(path: Path, lang: int, entries: dict[str, str]) -> None:
    newline = "\n"

    if path.exists():
        with path.open("r", encoding="utf-8", newline="") as f:
            content = f.read()

        if "\r\n" in content:
            newline = "\r\n"
    else:
        content = ""

    header = f"##grflangid 0x{lang:02X}"

    if not re.search(r"(?m)^##grflangid\b", content):
        content = header + newline + content
    elif not re.search(r"(?m)^" + re.escape(header) + r"\s*$", content):
        print(f"WARNING: Unexpected language header in {path}")

    lines = content.splitlines()
    index = {}

    for i, line in enumerate(lines):
        match = re.match(r"^(\s*)(STR_[A-Z0-9_]+):", line)
        if match:
            index[match.group(2)] = i

    added = 0
    replaced = 0

    for string_id, text in entries.items():
        new_line = f"{string_id}:{text}"

        if string_id in index:
            lines[index[string_id]] = new_line
            replaced += 1
        else:
            lines.append(new_line)
            added += 1

    with path.open("w", encoding="utf-8", newline="") as f:
        f.write(newline.join(lines) + newline)

    print(
        f"{path}: {added} added, "
        f"{replaced} replaced"
    )



def postprocess_string_parameters(paths: Iterable[Path]) -> None:
    english_path = Path("english.lng")

    if not english_path.exists():
        print("WARNING: english.lng not found, skipping parameter check")
        return

    def read_entries(path: Path) -> dict[str, str]:
        entries: dict[str, str] = {}

        for line in path.read_text(encoding="utf-8").splitlines():
            match = re.match(r"^(STR_[A-Z0-9_]+):(.*)$", line)
            if match:
                entries[match.group(1)] = match.group(2)

        return entries

    def convert_cases(line: str, case_names: list[str]) -> list[str]:
        match = re.match(r"^(STR_[A-Z0-9_]+):(.*)$", line)

        if not match or "[[CASE_BEGIN]]" not in match.group(2):
            return [line]

        string_id, value = match.groups()

        markers = list(re.finditer(
            r"\[\[(CASE_BEGIN|CASE_DEFAULT|CASE_END|CASE_VALUE:([0-9A-Fa-f]{2}))\]\]",
            value
        ))

        if not markers or markers[0].group(1) != "CASE_BEGIN":
            return [line]

        forms = {}
        current_type = None
        position = markers[0].end()

        for marker in markers[1:]:
            text = value[position:marker.start()]
            kind = marker.group(1)

            if current_type is not None:
                forms[current_type] = text

            if kind == "CASE_END":
                current_type = None
                break

            if kind == "CASE_DEFAULT":
                current_type = "default"
            elif kind.startswith("CASE_VALUE:"):
                index = int(marker.group(2), 16)

                if index == 0 or index > len(case_names):
                    print(
                        f"WARNING {string_id}: unknown case index "
                        f"{index:02X}"
                    )
                    return [line]

                current_type = case_names[index - 1]

            position = marker.end()

        if "default" not in forms:
            print(f"WARNING {string_id}: missing default grammatical form")
            return [line]

        result = [f"{string_id}:{forms['default']}"]

        for case_name in case_names:
            if case_name in forms:
                result.append(f"{string_id}.{case_name}:{forms[case_name]}")

        return result

    english = read_entries(english_path)

    required = {
        string_id
        for string_id, text in english.items()
        if "{STRING}" in text
    }

    for path in paths:
        if path == english_path or not path.exists():
            continue

        lines = path.read_text(encoding="utf-8").splitlines()
        modified = False

        # Grammatical cases: Hungarian only.
        lang_match = next(
            (re.match(r"^##grflangid\s+0x([0-9A-Fa-f]+)", line)
             for line in lines
             if line.startswith("##grflangid")),
            None
        )

        if lang_match and int(lang_match.group(1), 16) == 0x24:
            case_match = next(
                (re.match(r"^##case\s+(.+)$", line)
                 for line in lines
                 if line.startswith("##case")),
                None
            )

            if case_match:
                case_names = case_match.group(1).split()
                converted: list[str] = []

                for line in lines:
                    new_lines = convert_cases(line, case_names)
                    converted.extend(new_lines)

                    if new_lines != [line]:
                        modified = True

                lines = converted

        # Synchronize STRING parameters with English.
        for i, line in enumerate(lines):
            match = re.match(r"^(STR_[A-Z0-9_]+):(.*)$", line)

            if not match:
                continue

            string_id, text = match.groups()

            if string_id not in required:
                continue

            if "{STRING}" not in text and not text.startswith("{SKIP}"):
                lines[i] = f"{string_id}:{{SKIP}}{text}"
                modified = True

        if modified:
            path.write_text(
                "\n".join(lines) + "\n",
                encoding="utf-8"
            )
            print(f"{path}: post-processing completed")


def postprocess_string_parameters_1(paths: Iterable[Path]) -> None:
    english_path = Path("english.lng")

    if not english_path.exists():
        print("WARNING: english.lng not found, skipping parameter check")
        return

    def read_entries(path: Path) -> dict[str, str]:
        entries: dict[str, str] = {}

        for line in path.read_text(encoding="utf-8").splitlines():
            match = re.match(r"^(STR_[A-Z0-9_]+):(.*)$", line)
            if match:
                entries[match.group(1)] = match.group(2)

        return entries

    english = read_entries(english_path)

    # String IDs requiring a STRING parameter in English.
    required = {
        string_id
        for string_id, text in english.items()
        if "{STRING}" in text
    }

    for path in paths:
        if path == english_path or not path.exists():
            continue

        modified = False
        lines = path.read_text(encoding="utf-8").splitlines()

        for i, line in enumerate(lines):
            match = re.match(r"^(STR_[A-Z0-9_]+):(.*)$", line)

            if not match:
                continue

            string_id, text = match.groups()

            if string_id not in required:
                continue

            if "{STRING}" not in text and not text.startswith("{SKIP}"):
                lines[i] = f"{string_id}:{{SKIP}}{text}"
                modified = True

        if modified:
            path.write_text(
                "\n".join(lines) + "\n",
                encoding="utf-8"
            )
            print(f"{path}: added {{SKIP}} markers")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Convert grf-py DefineStrings to NML .lng files"
    )

    parser.add_argument(
        "input",
        nargs="?",
        help="Input file (default: stdin)"
    )

    args = parser.parse_args()

    if args.input:
        source = Path(args.input).read_text(encoding="utf-8")
    else:
        source = sys.stdin.read()

    all_entries: dict[tuple[int, Path], dict[str, str]] = {}

    try:
        for call in find_define_strings(source):
            feature, lang, offset, strings = parse_define_strings(call)
            if (lang == 0x7F): lang = 0x00  # Treat 0x7F as English for compatibility

            filename = LANGUAGES.get(lang, f"lang_{lang:02X}")
            path = Path(f"{filename}.lng")

            entries = all_entries.setdefault(
                (lang, path), {}
            )

            for i, raw in enumerate(strings):
                string_id = f"STR_{feature}_{offset + i:04X}"

                decoded, warnings = decode_grf(raw)
                if "[[CASE_BEGIN]]" in decoded:
                    print(
                        f"WARNING {string_id}: grammatical cases detected; "
                        "case conversion is not yet implemented.",
                        file=sys.stderr
                    )

                entries[string_id] = decoded

                for warning in warnings:
                    print(
                        f"WARNING {string_id}: {warning}",
                        file=sys.stderr
                    )

        for call in find_set_properties(source):
            for lid, string_id, text in parse_set_properties(call):
                lang = 0x00 if lid == 0x7F else lid
                filename = LANGUAGES.get(lang, f"lang_{lang:02X}")
                path = Path(f"{filename}.lng")
                entries = all_entries.setdefault((lang, path), {})
                entries[string_id] = text

        if not all_entries:
            print("No DefineStrings or SetProperties found.")
            return

        for (lang, path), entries in all_entries.items():
            update_lng(path, lang, entries)

        # Final cross-language parameter synchronization.
        modified_paths = {key[1] for key in all_entries}
        postprocess_string_parameters(modified_paths)

    except Exception as e:
        print(f"ERROR: {e}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
