"""HOUSE accepted_cargos/tile_acceptance properties."""

from __future__ import annotations

from typing import Mapping

from ...cargo_define import _format_cargo_id
from ....cargotable import CargoTable
from ...property_specs import (
    PropertyContext,
    PropertyResult,
    PropertySpec,
    SpecialConfig,
)


def _format_house_tile_acceptance(
    value: object,
    table: CargoTable | Mapping[int, str] | None,
    missing: list[int],
) -> tuple[list[str] | None, str | None]:
    if isinstance(value, bytes):
        if not value:
            pairs: list[tuple[object, object]] = []
        else:
            count = value[0]
            if len(value) != 1 + 2 * count:
                return None, "// TODO: tile_acceptance length mismatch"
            pairs = [
                (value[1 + 2 * index], value[2 + 2 * index])
                for index in range(count)
            ]
    elif isinstance(value, (list, tuple)):
        if value and all(
            isinstance(pair, (list, tuple)) and len(pair) == 2
            for pair in value
        ):
            pairs = [(pair[0], pair[1]) for pair in value]
        elif len(value) % 2 == 0:
            pairs = [
                (value[index], value[index + 1])
                for index in range(0, len(value), 2)
            ]
        else:
            return None, "// TODO: Cannot decode tile_acceptance"
    else:
        return None, f"// TODO: Cannot decode tile_acceptance: {value!r}"

    entries = []
    for cargo_id, amount in pairs:
        if (
            isinstance(amount, bool)
            or not isinstance(amount, int)
            or not 0 <= amount <= 0xFF
        ):
            return None, f"// TODO: Cannot decode tile_acceptance amount: {amount!r}"
        if (
            isinstance(cargo_id, bool)
            or not isinstance(cargo_id, (int, str))
        ):
            return None, f"// TODO: Cannot decode tile_acceptance cargo: {cargo_id!r}"
        if isinstance(cargo_id, int) and not 0 <= cargo_id <= 0xFF:
            return None, f"// TODO: tile_acceptance cargo out of range: 0x{cargo_id:04X}"
        fallback = (
            f"CARGO_0x{cargo_id:02X}"
            if isinstance(cargo_id, int)
            else "CARGO_0x00"
        )
        label = _format_cargo_id(
            cargo_id,
            table,
            quoted=False,
            fallback=fallback,
            missing=missing,
        )
        entries.append(f"[{label}, {amount}]")
    return entries, None


def _format_accepted_cargo_from_ids(
    ids: list[int],
    amounts: list[int],
    table: CargoTable | Mapping[int, str] | None,
    missing: list[int],
) -> str | None:

    entries: list[str] = []
    for cargo_id, amount_value in zip(ids, amounts):
        label = _format_cargo_id(
            cargo_id,
            table,
            quoted=False,
            fallback=f"CARGO_0x{cargo_id:02X}",
            missing=missing,
        )
        entries.append(f"[{label}, {amount_value}]")
    return "[" + ", ".join(entries) + "]"


def _format_house_accepted_cargo_lines(
    accepted_cargo: object,
    tile_acceptance: object,
    passengers_acceptance: object,
    mail_acceptance: object,
    goods_acceptance: object,
    table: CargoTable | Mapping[int, str] | None,
) -> list[str]:
    missing: list[int] = []
    notes: list[str] = []

    def amount(value: object) -> tuple[int | None, str | None]:
        if value is None:
            return 0, None
        if (
            not isinstance(value, int)
            or isinstance(value, bool)
            or not 0 <= value <= 0xFF
        ):
            return None, "// TODO: Cannot decode house acceptance amount"
        return value, None

    def build(ids: list[int]) -> tuple[str | None, str | None]:
        amounts = []
        for value in (
            passengers_acceptance,
            mail_acceptance,
            goods_acceptance,
        ):
            amount_value, todo = amount(value)
            if amount_value is None:
                return None, todo
            amounts.append(amount_value)
        entries_text = _format_accepted_cargo_from_ids(
            ids, amounts, table, missing
        )
        return entries_text, None

    def lines_for(
        entries_text: str | None, todo: str | None
    ) -> list[str]:
        if entries_text is not None:
            if table is None:
                notes.append(
                    "// TODO: Replace CARGO_0xXX placeholders with cargo labels "
                    "from the cargo translation table."
                )
            elif missing:
                indices = ", ".join(
                    f"0x{cargo_id:02X}" for cargo_id in missing
                )
                notes.append(
                    f"// WARNING: cargo index/indices {indices} not found in "
                    "cargotable; kept CARGO_0xXX placeholder(s)."
                )
            result = [f"        {note}" for note in notes]
            result.append(f"        accepted_cargos: {entries_text};")
            return result
        return [
            f"        {todo}"
            if todo is not None
            else "        // TODO: Cannot decode house accepted cargos"
        ]

    if accepted_cargo is not None:
        if (
            isinstance(accepted_cargo, int)
            and not isinstance(accepted_cargo, bool)
            and 0 <= accepted_cargo <= 0xFFFFFFFF
        ):
            if accepted_cargo == 0xFFFFFFFF:
                ids = [0, 1, 2]
            else:
                ids = [
                    accepted_cargo & 0xFF,
                    (accepted_cargo >> 8) & 0xFF,
                    (accepted_cargo >> 16) & 0xFF,
                ]
            entries_text, todo = build(ids)
            return lines_for(entries_text, todo)
        if isinstance(accepted_cargo, bytes) and len(accepted_cargo) == 4:
            raw = int.from_bytes(accepted_cargo, "little")
            ids = (
                [0, 1, 2]
                if raw == 0xFFFFFFFF
                else [
                    raw & 0xFF,
                    (raw >> 8) & 0xFF,
                    (raw >> 16) & 0xFF,
                ]
            )
            entries_text, todo = build(ids)
            return lines_for(entries_text, todo)
        if (
            isinstance(accepted_cargo, (list, tuple))
            and len(accepted_cargo) in (3, 4)
            and all(
                isinstance(cargo_id, int)
                and not isinstance(cargo_id, bool)
                and 0 <= cargo_id <= 0xFF
                for cargo_id in accepted_cargo
            )
        ):
            entries_text, todo = build(
                [int(cargo_id) for cargo_id in accepted_cargo[:3]]
            )
            return lines_for(entries_text, todo)
        return [
            f"        // TODO: Cannot decode accepted_cargo: {accepted_cargo!r}"
        ]

    if tile_acceptance is not None:
        entries, todo = _format_house_tile_acceptance(
            tile_acceptance, table, missing
        )
        if entries is None:
            fallback = "        // TODO: Cannot decode tile_acceptance"
            return [f"        {todo}" if todo is not None else fallback]
        return lines_for("[" + ", ".join(entries) + "]", None)

    if all(
        value is None
        for value in (
            passengers_acceptance,
            mail_acceptance,
            goods_acceptance,
        )
    ):
        return []
    entries_text, todo = build([0, 1, 2])
    return lines_for(entries_text, todo)

def _adapt_house_accepted_cargos(
    value: object, spec: PropertySpec, context: PropertyContext
) -> PropertyResult:
    lines = _format_house_accepted_cargo_lines(
        context.values.get("accepted_cargo"),
        context.values.get("tile_acceptance"),
        context.values.get("passengers_acceptance"),
        context.values.get("mail_acceptance"),
        context.values.get("goods_acceptance"),
        context.cargo_table,
    )
    return PropertyResult(lines=tuple(lines))


ACCEPTED_CARGO_SPEC = PropertySpec(
    "accepted_cargos",
    "accepted_cargos",
    "special",
    SpecialConfig(formatter=_adapt_house_accepted_cargos),
)
