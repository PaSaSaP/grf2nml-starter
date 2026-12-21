"""Konwersja pliku wyjścia dekompresora GRF na NML."""

import ast
import logging
from collections.abc import Mapping
from pathlib import Path

from .cargotable import CargoTable, load_cargotable
from .project_logging import get_logger, Progress, setup_logging
from .parser import Node, _literal, parse_file, ParseError
from .generator import (
    _collect_object_callback_names,
    _collect_switch_callback_contexts,
    _collect_switch_callback_names,
    _build_object_new_names,
    build_label_sprite_map,
    build_sprite_index,
    generate_node,
    generate_stub,
    sorted_sprite_numbers,
)
from .generator.references import build_action2_maps
from .generator.sprites import generate_replace_old_sprites
from .generator.variable_sizes import resolve_size_override_set

logger = get_logger("converter")


def _modify_sprites_replace_pair(
    modify_node, replace_node, all_nodes: list
) -> str:
    """Obsługa pary ModifySprites + ReplaceOldSprites.

    Tylko przypadek offset == 3 jest obsługiwany: modyfikuje pierwszy
    parametr pierwszego zestawu ReplaceOldSprites na param[0x{num-1:X}].
    """

    # ModifySprites ma argument pozycyjny (listę słowników), nie keyword
    modify_args = []
    for arg in modify_node.call.args:
        value = _literal(arg)
        if value is None:
            value = ast.unparse(arg)
        modify_args.append(value)

    if not modify_args or not isinstance(modify_args[0], list):
        return generate_stub(
            modify_node,
            reason="ModifySprites has no decodable sprite modifications",
        )

    modifications = modify_args[0]
    offset3_entry = None
    for mod in modifications:
        if (
            isinstance(mod, dict)
            and mod.get("offset") == 3
            and isinstance(mod.get("num"), int)
            and not isinstance(mod.get("num"), bool)
        ):
            offset3_entry = mod
            break

    if offset3_entry is None:
        return generate_stub(
            modify_node,
            reason="ModifySprites has no offset==3 entry",
        )

    num = offset3_entry["num"]
    param_ref = f"param[0x{num - 1:X}]"

    return generate_replace_old_sprites(
        replace_node,
        all_nodes,
        first_sprite_override=param_ref,
    )

    return generate_replace_old_sprites(modified_replace_node, all_nodes)


def _resolve_cargo_table(
    cargotable: str | Path | CargoTable | Mapping[int, str] | None,
    cargo_labels: CargoTable | Mapping[int, str] | None,
) -> CargoTable | None:
    if cargo_labels is not None:
        if isinstance(cargo_labels, CargoTable):
            return cargo_labels
        if isinstance(cargo_labels, Mapping):
            return CargoTable(cargo_labels)
        raise TypeError(
            "cargo_labels must be a CargoTable, a mapping of cargo indices "
            "to labels, or None"
        )
    if cargotable is None:
        return None
    if isinstance(cargotable, CargoTable):
        return cargotable
    if isinstance(cargotable, Mapping):
        return CargoTable(cargotable)
    if isinstance(cargotable, (str, Path)):
        return load_cargotable(cargotable)
    raise TypeError(
        "cargotable must be a path, a CargoTable, a mapping of cargo indices "
        "to labels, or None"
    )


def convert(
    input_path: str,
    output_path: str,
    log_file: str | None = None,
    log_level: str = "INFO",
    cargotable: str | Path | CargoTable | Mapping[int, str] | None = None,
    cargo_table: str | Path | CargoTable | Mapping[int, str] | None = None,
    cargo_labels: CargoTable | Mapping[int, str] | None = None,
    size_config=None,
) -> None:
    """Konwertuj plik źródłowy na NML.

    Args:
        input_path: Ścieżka do pliku wejściowego (wyjście dekompresora GRF).
        output_path: Ścieżka do pliku wyjściowego NML.
        log_file: Opcjonalna ścieżka do pliku logu diagnostycznego.
        log_level: Poziom szczegółowości dla pliku logu (DEBUG, INFO, WARNING).
        cargotable: Opcjonalna ścieżka do pliku cargotable lub gotowa tabela.
        cargo_table: Alias dla ``cargotable``.
        cargo_labels: Gotowa tabela cargo (CargoTable lub mapa indeks -> etykieta).
        size_config: Opcjonalna ścieżka do pliku lub mapa {nazwa: rozmiar},
            nadpisująca tylko pole ``size`` zmiennych NML.
    """
    setup_logging(log_file=log_file, log_level=log_level)

    size_overrides = resolve_size_override_set(size_config)

    if cargotable is None:
        cargotable = cargo_table
    cargo_table_obj = _resolve_cargo_table(cargotable, cargo_labels)
    if cargo_table_obj is not None:
        logger.debug(
            "Używam cargotable: %d pozycji z %s",
            len(cargo_table_obj),
            cargo_table_obj.source or "<memory>",
        )

    chunks = []
    counts = {}

    # Etap 1: parsowanie na węzły AST (postęp raportowany w parser.py)
    logger.info("Rozpoczynam parsowanie pliku: %s", input_path)
    try:
        tree_nodes = list(parse_file(input_path))
    except ParseError:
        logger.exception("Błąd podczas parsowania pliku %s", input_path)
        raise
    total = len(tree_nodes)
    logger.info("Znalezione %d węzłów AST", total)

    # Etap 2: zbieranie kontekstów callbacków Action3 (postęp w action3.py)
    logger.debug("Rozpoczynam zbieranie kontekstów callbacków Action3")
    switch_callback_contexts = _collect_switch_callback_contexts(tree_nodes)
    switch_callback_names = _collect_switch_callback_names(tree_nodes)
    object_callback_names = _collect_object_callback_names(tree_nodes)
    object_new_names = _build_object_new_names(tree_nodes, object_callback_names)
    logger.debug(
        "Rozwiązano %d kontekstów switch dla callbacków",
        len(switch_callback_contexts),
    )
    logger.debug(
        "Rozwiązano %d switchi z kontekstami callbacków",
        len(switch_callback_names),
    )
    logger.debug(
        "Przygotowano %d nowych nazw obiektów z kontekstem callbacku",
        len(object_new_names),
    )
    action2_nodes_by_name, action2_by_ref_id = build_action2_maps(tree_nodes)

    # Etap 3.5: budowa indeksów numerów sprite'ów dla Action 7/9/10.
    sprite_index = build_sprite_index(tree_nodes)
    sorted_sprites = sorted_sprite_numbers(tree_nodes)
    label_sprite_map = build_label_sprite_map(tree_nodes)

    # Etap 3: generowanie NML dla każdego węzła
    sprite_kinds = {
        "Action1",
        "BasicSpriteLayout",
        "ExtendedSpriteLayout",
        "SpriteLayout",
        "ReplaceOldSprites",
        "FileSprite",
        "ImageFile",
    }
    sprite_ok = 0
    sprite_fail = 0
    declared_items: set[tuple[str, str]] = set()

    logger.info("Rozpoczynam generowanie NML dla %d węzłów", total)
    progress = Progress(logger, "generating", total=total)
    consumed_node_indices: set[int] = set()
    consumed_sprites: set[int] = set()

    index = 1
    while index <= total:
        node = tree_nodes[index - 1]
        node_index = index - 1

        if node_index in consumed_node_indices:
            index += 1
            continue

        counts[node.kind] = counts.get(node.kind, 0) + 1

        # Obsługa pary ModifySprites + ReplaceOldSprites (offset == 3).
        if (
            node.kind == "ModifySprites"
            and index < total
            and tree_nodes[index].kind == "ReplaceOldSprites"
        ):
            consumed_node_indices.add(index)  # 0-based: skip the paired node
            chunk = _modify_sprites_replace_pair(
                node, tree_nodes[index], tree_nodes
            )
        else:
            chunk = generate_node(
                node,
                tree_nodes,
                switch_callback_contexts,
                declared_items,
                cargo_labels=cargo_table_obj,
                action2_nodes_by_name=action2_nodes_by_name,
                action2_by_ref_id=action2_by_ref_id,
                size_config=size_overrides,
                switch_callback_names=switch_callback_names,
                object_new_names=object_new_names,
                sprite_index=sprite_index,
                sorted_sprites=sorted_sprites,
                label_sprite_map=label_sprite_map,
                consumed_sprites=consumed_sprites,
                node_index=node_index,
                consumed_node_indices=consumed_node_indices,
            )
        if chunk:
            chunks.append(chunk)

        if node.kind in sprite_kinds:
            if chunk and "TODO" not in chunk:
                sprite_ok += 1
            else:
                sprite_fail += 1

        if index % 50 == 0 or index == total:
            progress.tick(
                index,
                f"{node.kind} (name={node.name}) "
                f"sprites: ok={sprite_ok} failed={sprite_fail}",
            )

        index += 1

    logger.info("Wygenerowano %d fragmentów NML", len(chunks))

    # Zapisz wyjście
    header = [
        "/// Generated by grf2nml-starter",
        "/// This is a partial conversion. Review every TODO before compiling.",
        "",
    ]
    output = "\n".join(header + chunks) + "\n"
    Path(output_path).write_bytes(output.encode("utf-8"))

    logger.info("Zapisano wynik do: %s", output_path)
    print(f"Saved: {output_path}")
    print("Recognized constructs:")
    for kind, count in sorted(counts.items()):
        print(f"  {kind}: {count}")
    print(f"Sprites: ok={sprite_ok} failed={sprite_fail}")
