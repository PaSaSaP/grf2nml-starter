# TYPEDDICT_MIGRATION.md

Plan migracji słowników argumentów węzłów `Node.args` na `TypedDict`.

Ten dokument jest przygotowany wyłącznie jako plan refaktoryzacji. Żaden kod źródłowy nie został zmieniony.

---

## 1. Podsumowanie modelu danych

### Node

`Node` jest zdefiniowany w `grf2nml/parser.py:15` jako dataclass:

```python
@dataclass
class Node:
    kind: str
    name: str | None
    call: ast.Call
    line: int
    source: str
    sprite_number: int | None = None
```

### Node.args

Argumenty węzła nie są polami `Node`. Są wyciągane dynamicznie z `node.call.keywords` przez funkcję `get_arguments()` w `grf2nml/parser.py:233`:

```python
def get_arguments(node: Node) -> dict[str, Any]:
    result = {}
    for keyword in node.call.keywords:
        if keyword.arg is None:
            continue
        value = _literal(keyword.value)
        if value is None:
            value = ast.unparse(keyword.value)
        result[keyword.arg] = value
    return result
```

Zwraca `dict[str, Any]`. Każda wartość to albo literał Pythona (int, str, bytes, list, dict, bool, None), albo tekst źródłowy (wynik `ast.unparse`) gdy wartość nie jest literałem.

### Rodzaje węzłów (SUPPORTED_KINDS, parser.py:25)

```python
{
    "Comment", "ComputeParameters", "Define", "DefineMultiple",
    "SetDescription", "Action1", "Action3",
    "BasicSpriteLayout", "ExtendedSpriteLayout", "SpriteLayout",
    "Switch", "RandomSwitch",
    "IndustryProductionCallback", "ReplaceOldSprites",
    "ModifySprites", "FileSprite", "ImageFile",
}
```

Dodatkowo w kodzie pojawiają się kindy: `"GLOBAL_VAR"`, `"DefineStrings"`, `"ErrorMessage"`, `"If"`, `"Label"`, `"SpriteSet"`, `"GenericSpriteLayout"` (obsługiwane w `core.py` jako fallthrough/stub).

### Kluczowe obserwacje

1. **Każdy rodzaj węzła ma własny zestaw argumentów.** Nie istnieje jeden wspólny słownik argumentów dla wszystkich węzłów.
2. **`get_arguments` zawsze zwraca `dict[str, Any]`** — bez względu na typ węzła.
3. **Wiele modułów wywołuje `get_arguments(node)` i odczytuje pola przez `.get()`** z wartościami domyślnymi.
4. **`props` w `Define` jest specjalne** — jest to zagnieżdżony słownik `dict[str, object]` (wyciągany z `node.call.keywords` przez `_define_properties`, nie przez `get_arguments` bezpośrednio).
5. **Niektóre moduły czytają argumenty bezpośrednio z `node.call.keywords`** (np. `switches.py`, `action3_analysis.py::_action3_dispatcher`, `cargo_define.py`), nie używając `get_arguments`.
6. **Niektóre moduły używają `get_positional()`** dla argumentów pozycyjnych (np. `action79.py`, `switches.py`).
7. **`DefineMultiple` rozwija się na pojedyncze `Define`** — `args` z `DefineMultiple` są używane do konstruowania nowych węzłów `Define` (core.py:517-529).

---

## 2. Proponowane TypedDict

Poniższe TypedDict opisują istniejące słowniki argumentów. Żaden z nich nie jest ogromnym typem z setkami opcjonalnych pól — każdy obejmuje tylko pola rzeczywiście odczytywane w kodzie.

### 2.1 BaseArgs (wspólne pola dla wszystkich węzłów)

| Pole | Typ | Obowiązkowe | Uwagi |
|------|-----|-------------|-------|
| `feature` | `str` | Nie | Często odczytywane jako `args.get("feature", "UNKNOWN")` |

### 2.2 DefineArgs (węzeł `Define`)

Pola odczytywane w kodzie:

| Pole | Typ | Obowiązkowe | Miejsca odczytu |
|------|-----|-------------|-----------------|
| `feature` | `str` | Nie | `define_core.py:158`, `converter.py:273` |
| `id` | `object` | Nie | `define_core.py:159`, `converter.py:275-277` |
| `props` | `dict[str, object]` | Nie | `define_core.py:160`, `house_define.py:620` |

Dodatkowo `props` jest wyciągany bezpośrednio z `node.call.keywords` przez `_define_properties` (nie przez `get_arguments`).

### 2.3 DefineMultipleArgs (węzeł `DefineMultiple`)

Pola odczytywane w kodzie:

| Pole | Typ | Obowiązkowe | Miejsca odczytu |
|------|-----|-------------|-----------------|
| `feature` | `str` | Nie | `define_core.py:486`, `split_engine.py:115` |
| `first_id` | `int` | Nie | `define_core.py:488`, `split_engine.py:117` |
| `count` | `int` | Nie | `define_core.py:489`, `split_engine.py:118` |
| `props` | `dict[str, list]` | Nie | `define_core.py:490`, `split_engine.py:120` |

Uwaga: wartości w `props` to listy o długości `count`.

### 2.4 Action3Args (węzeł `Action3`)

Pola odczytywane w kodzie:

| Pole | Typ | Obowiązkowe | Miejsca odczytu |
|------|-----|-------------|-----------------|
| `feature` | `str` | Nie | `action3.py:724`, `action3_analysis.py:407`, `split_engine.py:131` |
| `ids` | `list` | Nie | `action3.py:796`, `split_engine.py:132` |
| `wagon_override` | `bool` | Nie | `action3.py:227`, `action3.py:830` |
| `maps` | `dict` | Nie | `action3.py:234`, `action3.py:832` |
| `default` | `ast.AST` / `str` | Nie | odczytywane bezpośrednio z `node.call.keywords` w `action3.py:242-249` |

Uwaga: `default` jest odczytywane bezpośrednio z `node.call.keywords`, nie przez `get_arguments`, ponieważ wartość to węzeł AST (nie literał).

### 2.5 SwitchArgs (węzeł `Switch`)

Pola odczytywane w kodzie:

| Pole | Typ | Obowiązkowe | Miejsca odczytu |
|------|-----|-------------|-----------------|
| `feature` | `str` | Nie | `switches.py:497`, `switches.py:507` |
| `related_scope` | `bool` | Nie | `switches.py:498` |
| `code` | `str` | Nie | `switches.py:516` |
| `ranges` | `ast.Dict` / `str` | Nie | odczytywane bezpośrednio z `node.call.keywords` w `switches.py:490-495` |
| `default` | `ast.AST` / `str` | Nie | odczytywane bezpośrednio z `node.call.keywords` w `switches.py:490-495` |

Uwaga: `switches.py` nie używa `get_arguments` — buduje własny `args` z `node.call.keywords`, zachowując węzły AST dla `ranges` i `default`.

### 2.6 RandomSwitchArgs (węzeł `RandomSwitch`)

Pola odczytywane w kodzie:

| Pole | Typ | Obowiązkowe | Miejsca odczytu |
|------|-----|-------------|-----------------|
| `feature` | `str` | Nie | `random_switches.py:114` |
| `scope` | `str` | Nie | `random_switches.py:116` |
| `triggers` | `int` | Nie | `random_switches.py:129` |
| `cmp_all` | `bool` | Nie | `random_switches.py:130` |
| `groups` | `ast.List` | Nie | odczytywane bezpośrednio z `node.call.keywords` w `random_switches.py:139` |

### 2.7 IfArgs (węzeł `If` / Action 7/9)

Pola odczytywane w kodzie:

| Pole | Typ | Obowiązkowe | Miejsca odczytu |
|------|-----|-------------|-----------------|
| `variable` | `int` | Nie | `action79.py:609` |
| `varsize` | `int` | Nie | `action79.py:610` |
| `condition` | `int` | Nie | `action79.py:611` |
| `value` | `int` | Nie | `action79.py:612` |
| `skip` | `int` | Nie | `action79.py:613` |
| `is_static` | `bool | None` | Nie | `action79.py:614` |

### 2.8 IndustryProductionCallbackArgs (węzeł `IndustryProductionCallback`)

Pola odczytywane w kodzie:

| Pole | Typ | Obowiązkowe | Miejsca odczytu |
|------|-----|-------------|-----------------|
| `version` | `int` | Nie | `production_callback.py:528` |
| `inputs` | `list` | Nie | `production_callback.py:530` |
| `outputs` | `list` | Nie | `production_callback.py:531` |
| `do_again` | `int` | Nie | `production_callback.py:532` |

### 2.9 SetDescriptionArgs (węzeł `SetDescription`)

Pola odczytywane w kodzie:

| Pole | Typ | Obowiązkowe | Miejsca odczytu |
|------|-----|-------------|-----------------|
| `grfid` | `bytes \| str` | Nie | `define_core.py:615` |
| `name` | `str \| bytes` | Nie | `define_core.py:616` |
| `description` | `str \| bytes` | Nie | `define_core.py:617` |

### 2.10 ErrorMessageArgs (węzeł `ErrorMessage`)

Pola odczytywane w kodzie:

| Pole | Typ | Obowiązkowe | Miejsca odczytu |
|------|-----|-------------|-----------------|
| `severity` | `int` | Nie | `error_messages.py:58` |
| `lang` | `int` | Nie | `error_messages.py:59` |
| `message` | `int \| bytes` | Nie | `error_messages.py:60` |
| `text_param` | `object` | Nie | `error_messages.py:61` |
| `params` | `list` | Nie | `error_messages.py:69` |

### 2.11 Action1Args (węzeł `Action1`)

Pola odczytywane w kodzie:

| Pole | Typ | Obowiązkowe | Miejsca odczytu |
|------|-----|-------------|-----------------|
| `set_count` | `int` | Nie | `sprite_action1.py:39` |
| `sprite_count` | `int` | Nie | `sprite_action1.py:40` |
| `feature` | `object` | Nie | `sprite_action1.py:83` (przez `_keyword_values`, nie `get_arguments`) |

Uwaga: `sprite_action1.py` używa `_keyword_values(node.call)` zamiast `get_arguments(node)` — bezpośrednie odczytanie z `node.call.keywords`.

### 2.12 ReplaceOldSpritesArgs (węzeł `ReplaceOldSprites`)

Pola odczytywane w kodzie:

| Pole | Typ | Obowiązkowe | Miejsca odczytu |
|------|-----|-------------|-----------------|
| `sets` | `list` | Nie | `sprite_files.py:228` |

### 2.13 LabelArgs (węzeł `Label`)

Pola odczytywane w kodzie:

| Pole | Typ | Obowiązkowe | Miejsca odczytu |
|------|-----|-------------|-----------------|
| `label` | `int` | Nie | `action79.py:508` |
| `comment` | `str \| bytes` | Nie | `action79.py:526` |
| `text` | `str \| bytes` | Nie | `action79.py:526` |
| `label_text` | `str \| bytes` | Nie | `action79.py:526` |

### 2.14 SpriteSetArgs (węzeł `SpriteSet`)

Pola odczytywane w kodzie:

| Pole | Typ | Obowiązkowe | Miejsca odczytu |
|------|-----|-------------|-----------------|
| `feature` | `object` | Nie | `sprite_layout.py:643` |
| `count` | `int` | Nie | `sprite_layout.py:645` |

### 2.15 SpriteLayoutArgs (węzeł `BasicSpriteLayout` / `ExtendedSpriteLayout` / `SpriteLayout`)

Pola odczytywane w kodzie:

| Pole | Typ | Obowiązkowe | Miejsca odczytu |
|------|-----|-------------|-----------------|
| `feature` | `object` | Nie | `sprite_layout.py:666` |
| `ref_id` | `int` | Nie | `sprite_layout.py:668` |

---

## 3. Mapa przepływu danych

### Producent: `get_arguments()` w `parser.py:233`

Pojedyncze miejsce tworzenia wszystkich słowników argumentów. Przyjmuje `Node`, zwraca `dict[str, Any]`.

### Konsumentów i pośredników

| Moduł | Funkcja | Linia | Klucze odczytywane | Uwagi |
|-------|---------|-------|-------------------|-------|
| `parser.py` | `get_arguments` | 233 | wszystkie keyword | Producent |
| `converter.py` | `_convert_impl` | 272 | `feature`, `id` | Tylko dla `Define` (industry) |
| `converter.py` | `_modify_sprites_replace_pair` | 52-56 | pozycjonalne z `call.args` | Nie używa `get_arguments` |
| `callback_graph.py` | (różne) | 97, 456, 542 | `feature`, `ranges`, `default`, `groups`, `code` | Analiza callbacków |
| `action3_analysis.py` | `_action3_dispatcher` | 80 | `feature`, `code`, `ranges`, `default` | Często bezpośrednio z `node.call.keywords` |
| `action3_analysis.py` | `_reference_targets_in_ast` | 175 | `ranges`, `default`, `groups` | |
| `action3_analysis.py` | `_plan_callback_name_seeds` | 406 | `feature` | |
| `action3_analysis.py` | `_plan_variable_context_seeds` | 508 | `feature` | |
| `action3.py` | `_build_per_id_entries` | 224 | `wagon_override`, `maps` | |
| `action3.py` | `_build_house_graphics_data` | 346, 381 | `feature`, `ids`, `first_id`, `count`, `props` | |
| `action3.py` | `_generate_action3_impl` | 723 | `feature`, `ids`, `wagon_override`, `maps` | |
| `action79.py` | `_get_label_number` | 507 | `label` | |
| `action79.py` | `_get_label_text` | 525 | `comment`, `text`, `label_text` | |
| `action79.py` | `generate_if_action` | 608 | `variable`, `varsize`, `condition`, `value`, `skip`, `is_static` | |
| `cargo_define.py` | `_find_cargo_action3` | 183 | `feature`, `ids` | |
| `define_core.py` | `_prepare_define` | 157 | `feature`, `id`, `props` | |
| `define_core.py` | `_prior_declared_items` | 136, 142 | `feature`, `id`, `ids` | Dla `Define` i `Action3` |
| `define_core.py` | `generate_set_description` | 613 | `grfid`, `name`, `description` | |
| `define_core.py` | `generate_define_multiple` | 485 | `feature`, `first_id`, `count`, `props` | |
| `error_messages.py` | `build_error_statement` | 56 | `severity`, `lang`, `message`, `text_param`, `params` | |
| `house_define.py` | `_build_house_slave_map` | 620 | `feature`, `first_id`, `count`, `props` | Tylko `DefineMultiple` |
| `industry_define.py` | (importuje `get_arguments`) | 37 | — | Nie używa bezpośrednio (przez `define_core`) |
| `production_callback.py` | `generate_industry_production_callback` | 527 | `version`, `inputs`, `outputs`, `do_again` | |
| `random_switches.py` | `generate_random_switch` | 112 | `feature`, `scope`, `triggers`, `cmp_all`, `groups` | |
| `sprite_action1.py` | `_action1_counts` | 38 | `set_count`, `sprite_count` | Używa `get_arguments` |
| `sprite_action1.py` | `_build_action1_index` | 82 | `feature` | Używa `_keyword_values`, nie `get_arguments` |
| `sprite_files.py` | `generate_replace_old_sprites` | 228 | `sets` | |
| `sprite_layout.py` | (różne) | 642, 665 | `feature`, `count`, `ref_id` | |
| `split_engine.py` | (różne) | 100, 115, 130, 235, 382 | `feature`, `id`, `first_id`, `ids`, `ground`, `building`, `buildings`, `childsprite` | |

---

## 4. Lista miejsc wymagających zmian

Każde miejsce poniżej będzie wymagało aktualizacji przy wprowadzaniu odpowiedniego `TypedDict`.

### Pliki z najliczniejszymi zmianami

| Plik | Funkcje | Liczba miejsc `get_arguments` / `.get("` |
|------|---------|------------------------------------------|
| `grf2nml/generator/action3.py` | `_build_per_id_entries`, `_build_house_graphics_data`, `_generate_action3_impl` | 5 |
| `grf2nml/generator/action3_analysis.py` | `_action3_dispatcher`, `_reference_targets_in_ast`, `_plan_callback_name_seeds`, `_plan_variable_context_seeds` | 8 |
| `grf2nml/generator/define_core.py` | `_prepare_define`, `_prior_declared_items`, `generate_define`, `generate_define_multiple`, `generate_set_description` | 5 |
| `grf2nml/generator/action79.py` | `_get_label_number`, `_get_label_text`, `generate_if_action` | 3 |
| `grf2nml/converter.py` | `_convert_impl` | 1 |
| `grf2nml/generator/house_define.py` | `_build_house_slave_map` | 1 |
| `grf2nml/generator/production_callback.py` | `generate_industry_production_callback` | 1 |
| `grf2nml/generator/random_switches.py` | `generate_random_switch` | 1 |
| `grf2nml/generator/error_messages.py` | `build_error_statement` | 1 |
| `grf2nml/generator/sprite_action1.py` | `_action1_counts` | 1 |
| `grf2nml/generator/sprite_files.py` | `generate_replace_old_sprites` | 1 |
| `grf2nml/generator/sprite_layout.py` | (dwie funkcje) | 2 |
| `grf2nml/generator/cargo_define.py` | `_find_cargo_action3` | 1 |
| `grf2nml/split_engine.py` | (kilka funkcji) | 8 |
| `grf2nml/generator/switches.py` | `_build_switch_context` (bezpośrednio z `node.call.keywords`) | 1 (ale nie przez `get_arguments`) |

### Szczególne uwagi

1. **`switches.py:490-495`** — nie używa `get_arguments`, buduje własny `args` z `node.call.keywords` zachowując węzły AST. Wymaga osobnego podejścia.
2. **`action3_analysis.py::_action3_dispatcher`** — odczytuje `ranges` i `default` bezpośrednio z `node.call.keywords` (linia 72, 88, 91), nie przez `get_arguments`.
3. **`action3.py:242-249`** — odczytuje `default_node` bezpośrednio z `node.call.keywords`.
4. **`define_core.py:_define_properties`** — odczytuje `props` bezpośrednio z `node.call.keywords`, nie przez `get_arguments`.
5. **`sprite_action1.py:_build_action1_index`** — używa `_keyword_values(node.call)` zamiast `get_arguments(node)`.

---

## 5. Plan migracji

Podział na 6 etapów, każdy weryfikowalny osobno.

### Etap 1: BaseArgs i DefineArgs (najprostsze)

| Zadanie | Szczegóły |
|---------|-----------|
| Utworzyć `BaseArgs` i `DefineArgs` w nowym module (np. `grf2nml/generator/node_args.py`) | `BaseArgs` z polą `feature: str` (total=False); `DefineArgs` dziedziczący po `BaseArgs` z polami `id`, `props` |
| Zaktualizować `get_arguments()` sygnaturę zwracaną | Zmienić `-> dict[str, Any]` na `-> dict[str, Any]` (tymczasowo bez TypedDict, aby nie łamać wywołań) |
| Zaktualizować `converter.py:272` | `args = get_arguments(node)` → użyć `DefineArgs` dla `Define` |
| Zaktualizować `define_core.py:_prepare_define` | Odczytywać `args` jako `DefineArgs` |
| Zaktualizować `define_core.py:_prior_declared_items` | Dla `Define` i `Action3` |
| Testy | `pytest grf2nml/tests/test_defines.py`, `pytest grf2nml/tests/test_define_multiple.py` |
| Ryzyko | Niskie — `DefineArgs` opisuje istniejący słownik, bez zmiany runtime |

### Etap 2: DefineMultipleArgs

| Zadanie | Szczegóły |
|---------|-----------|
| Utworzyć `DefineMultipleArgs` | Pola: `feature`, `first_id`, `count`, `props` |
| Zaktualizować `define_core.py:generate_define_multiple` | Odczytywać jako `DefineMultipleArgs` |
| Zaktualizować `house_define.py:_build_house_slave_map` | Odczytywać jako `DefineMultipleArgs` |
| Zaktualizować `split_engine.py:115-127` | Odczytywać jako `DefineMultipleArgs` |
| Testy | `pytest grf2nml/tests/test_define_multiple.py`, `pytest grf2nml/tests/test_split.py` |
| Ryzyko | Niskie |

### Etap 3: Action3Args

| Zadanie | Szczegóły |
|---------|-----------|
| Utworzyć `Action3Args` | Pola: `feature`, `ids`, `wagon_override`, `maps` |
| Zaktualizować `action3.py:_build_per_id_entries` | Odczytywać `wagon_override`, `maps` jako `Action3Args` |
| Zaktualizować `action3.py:_build_house_graphics_data` | Odczytywać `feature`, `ids` jako `Action3Args` |
| Zaktualizować `action3.py:_generate_action3_impl` | Odczytywać `feature`, `ids`, `wagon_override`, `maps` jako `Action3Args` |
| Zaktualizować `split_engine.py:130-146` | Odczytywać `feature`, `ids` jako `Action3Args` |
| Uwaga | `default` jest odczytywane bezpośrednio z `node.call.keywords`, nie przez `get_arguments` — pozostaje bez zmian |
| Testy | `pytest grf2nml/tests/test_action3.py`, `pytest grf2nml/tests/test_split.py` |
| Ryzyko | Średnie — `Action3` ma wiele ścieżek kodu (FEAT_HOUSES, FEAT_INDUSTRIES, FEAT_CARGOS, reszta) |

### Etap 4: SwitchArgs

| Zadanie | Szczegóły |
|---------|-----------|
| Utworzyć `SwitchArgs` | Pola: `feature`, `related_scope`, `code` |
| Zaktualizować `switches.py:_build_switch_context` | Użyć `SwitchArgs` dla `feature`, `related_scope`, `code` |
| Uwaga | `ranges` i `default` odczytywane bezpośrednio z `node.call.keywords` — pozostają bez zmian |
| Testy | `pytest grf2nml/tests/test_switches.py` |
| Ryzyko | Średnie — `switches.py` nie używa `get_arguments`, wymaga własnej adaptacji |

### Etap 5: RandomSwitchArgs, IfArgs, IndustryProductionCallbackArgs

| Zadanie | Szczegóły |
|---------|-----------|
| Utworzyć `RandomSwitchArgs` | Pola: `feature`, `scope`, `triggers`, `cmp_all` |
| Zaktualizować `random_switches.py:generate_random_switch` | Odczytywać jako `RandomSwitchArgs` |
| Utworzyć `IfArgs` | Pola: `variable`, `varsize`, `condition`, `value`, `skip`, `is_static` |
| Zaktualizować `action79.py:generate_if_action` | Odczytywać jako `IfArgs` |
| Utworzyć `IndustryProductionCallbackArgs` | Pola: `version`, `inputs`, `outputs`, `do_again` |
| Zaktualizować `production_callback.py:generate_industry_production_callback` | Odczytywać jako `IndustryProductionCallbackArgs` |
| Testy | `pytest grf2nml/tests/test_random_switches.py`, `pytest grf2nml/tests/test_action79.py`, `pytest grf2nml/tests/test_production_callbacks.py` |
| Ryzyko | Niskie |

### Etap 6: Pozostałe (LabelArgs, ErrorMessageArgs, Action1Args, ReplaceOldSpritesArgs, SpriteSetArgs, SpriteLayoutArgs)

| Zadanie | Szczegóły |
|---------|-----------|
| Utworzyć pozostałe TypedDict | Wszystkie wymienione w sekcji 2.7–2.15 |
| Zaktualizować odpowiadające funkcje | `action79.py` (Label), `error_messages.py`, `sprite_action1.py`, `sprite_files.py`, `sprite_layout.py` |
| Testy | Wszystkie powiązane pliki testowe |
| Ryzyko | Niskie |

---

## 6. Ryzyka i niejasności

### 6.1 Pola o typach zależnych od kontekstu

| Pole | Problem |
|------|---------|
| `props` w `Define` / `DefineMultiple` | Wartości w `props` mogą być `int`, `str`, `bytes`, `list`, `dict` — zależnie od nazwy właściwości. Nie da się wyrazić jako jednolity TypedDict bez `Any` dla wartości. |
| `default` w `Action3` / `Switch` | Wartość to węzeł AST (`ast.AST`) lub tekst źródłowy (`str`). `get_arguments` zwraca literał lub `ast.unparse()`, ale `_action3_dispatcher` odczytuje bezpośrednio z `node.call.keywords` (zachowuje AST). Niejednolity typ. |
| `ranges` w `Action3` / `Switch` | Wartość to `ast.Dict` lub tekst źródłowy. Podobnie jak `default`. |
| `groups` w `Switch` / `RandomSwitch` | Wartość to `ast.List` lub tekst źródłowy. |

### 6.2 Moduły nie używające `get_arguments`

| Moduł | Funkcja | Problem |
|-------|---------|---------|
| `switches.py` | `_build_switch_context` | Buduje własny `args` z `node.call.keywords`, nie używa `get_arguments`. Wymaga osobnego TypedDict lub adaptacji. |
| `action3_analysis.py::_action3_dispatcher` | | Odczytuje `ranges`, `default` bezpośrednio z `node.call.keywords`. |
| `action3.py` | `_build_per_id_entries`, `_generate_action3_impl` | Odczytuje `default_node` bezpośrednio z `node.call.keywords`. |
| `define_core.py` | `_define_properties` | Odczytuje `props` bezpośrednio z `node.call.keywords`. |
| `sprite_action1.py` | `_build_action1_index` | Używa `_keyword_values(node.call)` zamiast `get_arguments`. |

### 6.3 Brak wspólnego typu dla wszystkich `args`

`get_arguments()` zwraca `dict[str, Any]` dla wszystkich rodzajów węzłów. Wprowadzenie TypedDict wymaga albo:
- Wielu przeciążonych sygnatur `get_arguments` (trudne przy dynamicznym typie węzła), albo
- Rzutowania (`cast()`) w miejscach wywołań — co jest odradzane w instrukcjach.

### 6.4 `DefineMultiple` tworzy nowe węzły `Define`

W `define_core.py:520-529` `DefineMultiple` tworzy nowe obiekty `Node` z `ast.Call` zbudowanym z `item_props`. Te nowe węzły przechodzą przez `get_arguments` ponownie. Zmiana w `DefineArgs` musi być zgodna z tym cyklem.

### 6.5 `props` jako zagnieżdżony słownik

`props` w `Define` to `dict[str, object]` — nie jest to TypedDict kandydat, ponieważ klucze to nazwy właściwości specyficzne dla feature (np. `flags`, `extra_flags`, `availability_years` dla HOUSE; `layouts`, `production_cargo` dla INDUSTRY). Każdy feature mógłby mieć swój TypedDict dla `props`, ale to byłoby wiele typów. Zalecane: pozostawić `props` jako `dict[str, object]` i dodawać adnotacje tylko w funkcjach specyficznych dla feature (np. `_generate_house_define` przyjmuje `list[tuple[str, object]]`).

---

## 7. Weryfikacja poszczególnych etapów

Dla każdego etapu:

1. **`python -m compileall grf2nml/ -q`** — składnia
2. **`git diff --check`** — biały znak / tabulatory
3. **`pytest grf2nml/tests/`** — pełny zestaw testów (984 passed, 1179 subtests jako bazeline)
4. **Porównanie outputu standardowego z `--split`** — output musi być byte-identyczny
5. **Pyright po każdym etapie** — liczba błędów `reportMissingParameterType`, `reportUnknownParameterType`, `reportUnknownVariableType` powinna maleć
6. **Import smoke test** — `python -c "import grf2nml.converter; print('ok')"`

### Kryterium sukcesu dla etapu

- Wszystkie istniejące testy przechodzą bez zmian.
- Wygenerowany output NML jest byte-identyczny ze standardem i z `--split`.
- Liczba diagnostyki Pyright związanej z danym TypedDict maleje.
- Nie dodano żadnego `type: ignore` ani `cast()` wyłącznie dla potrzeb TypedDict.

---

## Podsumowanie liczbowe

| Metryka | Wartość |
|---------|---------|
| Zidentyfikowane struktury argumentów | 15 (BaseArgs + 14 specyficznych) |
| Proponowane TypedDict | 15 |
| Pliki objęte potencjalną migracją | 13 (w tym `parser.py`, `converter.py`, 11 modułów w `generator/`, `split_engine.py`) |
| Funkcje objęte potencjalną migracją | ~25 |
| Etapy migracji | 6 |
| Miejsca odczytujące argumenty bezpośrednio z `node.call.keywords` (nie przez `get_arguments`) | 5 (w `switches.py`, `action3.py`, `action3_analysis.py`, `define_core.py`, `sprite_action1.py`) |
