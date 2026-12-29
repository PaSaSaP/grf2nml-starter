"""production_callback — extracted from defines.py."""

"""Generowanie bloków item/property dla konstrukcji Define (NML)."""

import ast
import json
import logging
from typing import Mapping

from ..cargotable import CargoTable, _coerce_cargo_table, resolve_cargo_label
from .ast_helpers import _integer_expression, _expression_value, _ast_integer, _format_register_address
from .bitmask import _format_bitmask, _decode_random_sounds
from .comments import _mark_generator_comments, _feature
from .constants import (
    BITMASK_PROPERTIES,
    CARGO_ACCEPTANCE_PROPERTIES,
    CARGO_CLASS_FLAGS,
    CARGO_PROPERTY_MAP,
    CARGO_TOWN_GROWTH_EFFECTS,
    CARGO_TOWN_PRODUCTION_EFFECTS,
    DEFINE_PROPERTY_MAP,
    HOUSE_CALLBACK_FLAGS,
    INDUSTRY_CALLBACK_FLAGS,
    INDUSTRY_CARGO_PROPERTIES,
    INDUSTRY_EXTRA_CALLBACK_FLAGS,
    INDUSTRY_PROPERTY_MAP,
    INDUSTRY_SPECIAL_FLAGS,
    INDUSTRY_TEXT_PROPERTIES,
    INDUSTRY_TILE_ANIMATION_TRIGGERS,
    INDUSTRY_TILE_CALLBACK_FLAGS,
    INDUSTRY_TILE_SPECIAL_FLAGS,
    LAND_SHAPE_FLAGS,
)
from .expressions import _format_contextual_constant, _global_constant_name
from .loader import GLOBAL_CONSTANT_NUMBERS, GLOBAL_CONSTANT_NUMERIC_NAMES
from ..project_logging import get_logger
from ..parser import Node, NodeArguments
from .node_args import IndustryProductionCallbackArgs

from .defines_compute import (
    _COMPUTE_PARAMETER_OPERATIONS,
    _GRM_FEATURES,
    _GRM_OP_NAMES,
    _PATCH_VAR_NAMES,
    _PATCH_VAR_NML,
    _format_cp_source_nml,
    _format_cp_value_int,
    _format_grfid,
    _generate_cp_grm,
    _generate_cp_other_grf,
    _generate_cp_patch_var,
    _generate_cp_special_access,
    _get_cp_data_bytes,
    generate_compute_parameters,
)

logger = get_logger("defines")


def _format_callback_amount(value: object) -> str:
    if isinstance(value, bool):
        return "1" if value else "0"
    if isinstance(value, int):
        return str(value)
    if isinstance(value, str):
        return value
    return "0"

def _format_callback_register_amount(register: object) -> str | None:
    if isinstance(register, bool):
        return None
    if isinstance(register, int):
        return f"LOAD_TEMP({_format_register_address(str(register))})"
    if isinstance(register, str):
        return register
    return None

def _format_callback_register_pair(
    prefix: str, index: int, register: object
) -> str | None:
    amount = _format_callback_register_amount(register)
    if amount is None:
        return None
    return f"{prefix}_{index}: {amount};"

def _format_produce_call(
    callback_name: str,
    consume_pairs: list[str],
    produce_pairs: list[str],
    run_again: str | None = None,
) -> str:
    lines = [f"produce({callback_name},"]
    lines.append(
        "    [" + " ".join(consume_pairs) + "],"
        if consume_pairs
        else "    [],"
    )
    if run_again is not None:
        lines.append("    [" + " ".join(produce_pairs) + "],")
        lines.append(f"    {run_again})")
    else:
        lines.append("    [" + " ".join(produce_pairs) + "]")
        lines.append(")")
    return _mark_generator_comments("\n".join(lines))

def _format_callback_path(path: object) -> str:
    if isinstance(path, (list, tuple)):
        return "[" + ", ".join(str(part) for part in path) + "]"
    return str(path)

def _format_callback_ref(
    callback_name: str,
    diagnostics: Mapping[str, object] | None,
) -> str:
    if isinstance(diagnostics, Mapping):
        ref_ids = diagnostics.get("callback_ref_ids")
        if isinstance(ref_ids, Mapping) and callback_name in ref_ids:
            ref_id = ref_ids[callback_name]
            if isinstance(ref_id, int) and not isinstance(ref_id, bool):
                return f"{callback_name} (ref_id=0x{ref_id:X})"
    return callback_name

def _format_callback_linkage_todo(
    callback_name: str,
    diagnostics: Mapping[str, object] | None,
    industry_id: int | None,
    cargo_prop: str,
    slot: str,
) -> str | None:
    """Return a detailed TODO when the callback's industry linkage is unknown.

    ``None`` means the caller has no industries to blame and should fall back to
    anonymous register placeholders.
    """
    if not isinstance(diagnostics, Mapping):
        if industry_id is None:
            return None
        return (
            f"// TODO: Industry {industry_id} links uniquely to production "
            f"callback {callback_name!r}, but the industry has no {cargo_prop} "
            f"data; cannot map the {slot} cargo register."
        )

    callbacks = diagnostics.get("callbacks")
    callback_diag = (
        callbacks.get(callback_name)
        if isinstance(callbacks, Mapping)
        else None
    )
    reason = (
        callback_diag.get("reason")
        if isinstance(callback_diag, Mapping)
        else None
    )
    industries = (
        callback_diag.get("industries")
        if isinstance(callback_diag, Mapping)
        else None
    )

    if (
        reason == "shared_callback"
        and isinstance(industries, Mapping)
        and industries
    ):
        ids = ", ".join(str(ind) for ind in industries)
        callback_label = _format_callback_ref(callback_name, diagnostics)
        details = "; ".join(
            f"industry {ind} path {_format_callback_path(path)}"
            for ind, path in industries.items()
        )
        return (
            f"// TODO: Production callback {callback_label!r} is shared by "
            f"multiple industries ({ids}); Cannot determine which industry's "
            f"{cargo_prop} applies to its {slot} cargo. {details}. Resolve the "
            "industry linkage before compiling."
        )

    if reason == "unique" and isinstance(industries, Mapping) and industries:
        ind = next(iter(industries))
        path = _format_callback_path(industries[ind])
        return (
            f"// TODO: Industry {ind} links uniquely to production callback "
            f"{_format_callback_ref(callback_name, diagnostics)!r} (path {path}), "
            f"but the industry has no {cargo_prop} data; cannot map its "
            f"{slot} cargo register."
        )

    unresolved = diagnostics.get("industry_unresolved")
    if isinstance(unresolved, Mapping) and unresolved:
        details = []
        for ind, info in unresolved.items():
            if isinstance(info, (list, tuple)) and len(info) >= 2:
                path, why = info[0], info[1]
                details.append(
                    f"industry {ind} path {_format_callback_path(path)} ({why})"
                )
            else:
                details.append(f"industry {ind}")
        return (
            f"// TODO: Production callback "
            f"{_format_callback_ref(callback_name, diagnostics)!r} is not "
            f"linked to any industry; Cannot determine the industry linkage "
            f"for its {slot} cargo ({cargo_prop}). Unresolved industries: "
            + "; ".join(details)
            + ". Resolve the industry linkage before compiling."
        )

    return (
        f"// TODO: Production callback "
        f"{_format_callback_ref(callback_name, diagnostics)!r} is not linked "
        f"to any industry; Cannot determine the industry linkage for its "
        f"{slot} cargo ({cargo_prop}). Resolve the industry linkage before "
        f"compiling."
    )

def _format_callback_cargo_note(
    callback_name: str,
    diagnostics: Mapping[str, object] | None,
    industry_id: int | None,
    industry_present: bool,
    cargo_prop: str,
    slot: str,
) -> str | None:
    todo = _format_callback_linkage_todo(
        callback_name, diagnostics, industry_id, cargo_prop, slot
    )
    if todo is not None:
        return todo
    if industry_present:
        return (
            f"// TODO: Cannot determine {slot} cargo for production callback "
            f"{callback_name!r}; industry linkage is ambiguous."
        )
    return None

def _format_produce_call_with_notes(
    callback_name: str,
    consume_pairs: list[str],
    produce_pairs: list[str],
    run_again: str,
    notes: list[str],
) -> str:
    lines = [
        note if note.startswith("//") else f"// {note}"
        for note in notes
    ]
    lines.append(f"produce({callback_name},")
    lines.append(
        "    [" + " ".join(consume_pairs) + "],"
        if consume_pairs
        else "    [],"
    )
    lines.append("    [" + " ".join(produce_pairs) + "],")
    lines.append(f"    {run_again})")
    return _mark_generator_comments("\n".join(lines))

def _build_version0_pairs(
    inputs: object,
    outputs: object,
    do_again: object,
    acceptance_cargo_ids: list[int] | None,
    production_cargo_ids: list[int] | None,
    table: CargoTable | None,
    missing: list[int],
) -> tuple[list[str], list[str], str | None]:
    """Buduje pary consume/produce dla wersji 0 callbacku.

    Wersja 0 używa wartości literałowych (kwot), nie numerów rejestrów.
    Cargo types są niejawne — odpowiadają accepted/produced cargoes
    w kolejności zdefiniowanej przez acceptance_cargo/production_cargo.
    Kwota 0 oznacza brak konsumpcji/produkcji dla danego slota.
    """
    from .cargo_define import _format_cargo_id
    consume_pairs: list[str] = []
    if isinstance(inputs, (tuple, list)):
        for index, amount in enumerate(inputs[:3], start=1):
            if amount == 0:
                continue
            if (
                acceptance_cargo_ids
                and index - 1 < len(acceptance_cargo_ids)
            ):
                cargo_id = acceptance_cargo_ids[index - 1]
                label = _format_cargo_id(
                    cargo_id,
                    table,
                    quoted=False,
                    fallback=f"CARGO_0x{cargo_id:02X}",
                    missing=missing,
                )
            else:
                label = f"CARGO_INPUT_{index}"
            consume_pairs.append(
                f"{label}: {_format_callback_amount(amount)};"
            )

    produce_pairs: list[str] = []
    if isinstance(outputs, (tuple, list)):
        for index, amount in enumerate(outputs[:2], start=1):
            if amount == 0:
                continue
            if (
                production_cargo_ids
                and index - 1 < len(production_cargo_ids)
            ):
                cargo_id = production_cargo_ids[index - 1]
                label = _format_cargo_id(
                    cargo_id,
                    table,
                    quoted=False,
                    fallback=f"CARGO_0x{cargo_id:02X}",
                    missing=missing,
                )
            else:
                label = f"CARGO_OUTPUT_{index}"
            produce_pairs.append(
                f"{label}: {_format_callback_amount(amount)};"
            )

    run_again: str | None = None
    if (
        isinstance(do_again, int)
        and not isinstance(do_again, bool)
        and do_again != 0
    ):
        run_again = str(do_again)

    return consume_pairs, produce_pairs, run_again

def _build_version1_pairs(
    inputs: object,
    outputs: object,
    do_again: object,
    acceptance_cargo_ids: list[int] | None,
    production_cargo_ids: list[int] | None,
    table: CargoTable | None,
    missing: list[int],
    callback_name: str,
    production_callback_diagnostics: Mapping[str, object] | None,
    industry_id: int | None,
    industry_present: bool,
) -> tuple[list[str], list[str], str, list[str]]:
    """Buduje pary consume/produce dla wersji 1 callbacku.

    Wersja 1 używa numerów rejestrów z mapowaniem na cargo IDs po pozycji.
    Gdy brak cargo IDs, generuje notatki diagnostyczne i używa etykiet
    CARGO_INPUT_N / CARGO_OUTPUT_N bez cargo ID.
    """
    notes: list[str] = []
    consume_pairs: list[str] = []

    if isinstance(inputs, (tuple, list)):
        if acceptance_cargo_ids:
            for index, register in enumerate(inputs[:3], start=1):
                if index - 1 >= len(acceptance_cargo_ids):
                    continue
                cargo_id = acceptance_cargo_ids[index - 1]
                pair = _register_pair_v1(
                    "CARGO_INPUT", index, cargo_id, register,
                    table, missing,
                )
                if pair is not None:
                    consume_pairs.append(pair)
        else:
            note = _format_callback_cargo_note(
                callback_name,
                production_callback_diagnostics,
                industry_id,
                industry_present,
                "acceptance_cargo",
                "input",
            )
            if note is not None:
                notes.append(note)
            for index, register in enumerate(inputs[:3], start=1):
                pair = _register_pair_v1(
                    "CARGO_INPUT", index, None, register,
                    table, missing,
                )
                if pair is not None:
                    consume_pairs.append(pair)

    produce_pairs: list[str] = []
    if isinstance(outputs, (tuple, list)):
        if production_cargo_ids:
            for index, register in enumerate(outputs[:2], start=1):
                if index - 1 >= len(production_cargo_ids):
                    continue
                cargo_id = production_cargo_ids[index - 1]
                pair = _register_pair_v1(
                    "CARGO_OUTPUT", index, cargo_id, register,
                    table, missing,
                )
                if pair is not None:
                    produce_pairs.append(pair)
        else:
            note = _format_callback_cargo_note(
                callback_name,
                production_callback_diagnostics,
                industry_id,
                industry_present,
                "production_cargo",
                "output",
            )
            if note is not None:
                notes.append(note)
            for index, register in enumerate(outputs[:2], start=1):
                pair = _register_pair_v1(
                    "CARGO_OUTPUT", index, None, register,
                    table, missing,
                )
                if pair is not None:
                    produce_pairs.append(pair)

    if isinstance(do_again, int) and not isinstance(do_again, bool):
        run_again = f"LOAD_TEMP({_format_register_address(str(do_again))})"
    else:
        run_again = _format_callback_amount(do_again)

    return consume_pairs, produce_pairs, run_again, notes

def _register_pair_v1(
    prefix: str,
    index: int,
    cargo_id: int | None,
    register: object,
    table: CargoTable | None,
    missing: list[int],
) -> str | None:
    """Buduje pojedynczą parę dla wersji 1 (cargo_id + rejestr)."""
    from .cargo_define import _format_cargo_id
    amount = _format_callback_register_amount(register)
    if amount is None:
        return None
    if cargo_id is not None and isinstance(cargo_id, int) and not isinstance(cargo_id, bool):
        label = _format_cargo_id(
            cargo_id, table, quoted=False,
            fallback=f"CARGO_0x{cargo_id:02X}", missing=missing,
        )
    else:
        label = f"{prefix}_{index}"
    return f"{label}: {amount};"

def _build_version2_lines(
    inputs: object,
    outputs: object,
    do_again: object,
    callback_name: str,
    table: CargoTable | None,
    missing: list[int],
) -> list[str]:
    """Buduje linie NML dla wersji 2 callbacku.

    Wersja 2 używa par (cargo_id, register) dla inputs i outputs.
    """
    from .cargo_define import _format_cargo_id
    lines: list[str] = []

    consume_pairs: list[str] = []
    if isinstance(inputs, (tuple, list)):
        for item in inputs:
            if isinstance(item, (tuple, list)) and len(item) == 2:
                cargo_id, register = item
                if isinstance(cargo_id, int) and isinstance(register, int):
                    label = _format_cargo_id(
                        cargo_id,
                        table,
                        quoted=False,
                        fallback=f"CARGO_0x{cargo_id:02X}",
                        missing=missing,
                    )
                    consume_pairs.append(
                        f"{label}: LOAD_TEMP({_format_register_address(str(register))});"
                    )

    produce_pairs: list[str] = []
    if isinstance(outputs, (tuple, list)):
        for item in outputs:
            if isinstance(item, (tuple, list)) and len(item) == 2:
                cargo_id, register = item
                if isinstance(cargo_id, int) and isinstance(register, int):
                    label = _format_cargo_id(
                        cargo_id,
                        table,
                        quoted=False,
                        fallback=f"CARGO_0x{cargo_id:02X}",
                        missing=missing,
                    )
                    produce_pairs.append(
                        f"{label}: LOAD_TEMP({_format_register_address(str(register))});"
                    )

    if consume_pairs or produce_pairs:
        if table is None:
            lines.append(
                "// TODO: Replace CARGO_0xXX placeholders with cargo labels."
            )
        elif missing:
            indices = ", ".join(f"0x{cargo_id:02X}" for cargo_id in missing)
            lines.append(
                f"// WARNING: cargo index/indices {indices} not found in "
                "cargotable; kept CARGO_0xXX placeholder(s)."
            )
        lines.append(f"produce({callback_name},")
        lines.append("    [" + " ".join(consume_pairs) + "],")
        lines.append("    [" + " ".join(produce_pairs) + "]")
        if isinstance(do_again, int):
            lines.append(f"    , LOAD_TEMP({_format_register_address(str(do_again))}))")
        else:
            lines.append(")")
    else:
        lines.append(
            "// TODO: Cannot decode version 2 cargo/register pairs "
            f"inputs={inputs!r}, outputs={outputs!r}"
        )
    return lines

def generate_industry_production_callback(
    node: Node,
    cargo_labels: CargoTable | Mapping[int, str] | None = None,
    production_cargo_ids: list[int] | None = None,
    acceptance_cargo_ids: list[int] | None = None,
    industry_present: bool = False,
    industry_id: int | None = None,
    production_callback_diagnostics: Mapping[str, object] | None = None,
) -> str:
    args: IndustryProductionCallbackArgs = NodeArguments(node).normalized
    version = args.get("version")
    callback_name = node.name or f"industry_production_callback_{node.line}"
    inputs = args.get("inputs", [])
    outputs = args.get("outputs", [])
    do_again = args.get("do_again", 0)
    table = _coerce_cargo_table(cargo_labels)
    missing: list[int] = []

    if version == 0:
        consume_pairs, produce_pairs, run_again = _build_version0_pairs(
            inputs, outputs, do_again,
            acceptance_cargo_ids, production_cargo_ids,
            table, missing,
        )
        if run_again is not None:
            return _format_produce_call(
                callback_name, consume_pairs, produce_pairs, run_again
            )
        return _format_produce_call(
            callback_name, consume_pairs, produce_pairs
        )

    if version == 1:
        consume_pairs, produce_pairs, run_again, notes = _build_version1_pairs(
            inputs, outputs, do_again,
            acceptance_cargo_ids, production_cargo_ids,
            table, missing,
            callback_name,
            production_callback_diagnostics,
            industry_id, industry_present,
        )
        if notes:
            return _format_produce_call_with_notes(
                callback_name,
                consume_pairs,
                produce_pairs,
                run_again,
                notes,
            )
        return _format_produce_call(
            callback_name,
            consume_pairs,
            produce_pairs,
            run_again,
        )

    if version == 2:
        lines = _build_version2_lines(
            inputs, outputs, do_again,
            callback_name, table, missing,
        )
        return _mark_generator_comments("\n".join(lines))

    lines: list[str] = []
    lines.append(f"// TODO: Unsupported production callback version {version!r}")
    return _mark_generator_comments("\n".join(lines))

