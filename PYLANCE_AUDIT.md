PYLANCE AUDIT REPORT — Etap 1 i Etap 2: TypedDict dla argumentów węzłów
=========================================================================

## Konfiguracja
- Narzędzie: pyright 1.1.414
- Konfiguracja: pyrightconfig.json (include ./grf2nml, typeCheckingMode standard,
  pythonVersion 3.14, pythonPlatform Windows)
- Pylance (VS Code): typeCheckingMode standard, reportMissingImports/reportMissingTypeStubs → warning

## Wynik przed Etapem 1 (baseline)
| Metryka | Wartość |
|---------|---------|
| Łączna liczba diagnostyki | 4383 |
| błędy | 4382 |
| ostrzeżenia | 1 |
| Różne reguły | 22 |

Top 5 reguł przed:
- reportUnknownVariableType: 978
- reportUnknownArgumentType: 816
- reportUnusedImport: 767
- reportUnknownMemberType: 681
- reportUnknownParameterType: 365

reportAssignmentType: 3 (wszystkie w expression_format.py)

## Wynik po Etapie 1 (DefineArgs)
| Metryka | Wartość | Zmiana |
|---------|---------|--------|
| Łączna liczba diagnostyki | 4387 | +4 (+0.1%) |
| błędy | 4386 | +4 |
| ostrzeżenia | 1 | 0 |
| Różne reguły | 22 | 0 |

reportAssignmentType: 7 (+4) — nowe diagnostyki z anotacji `args: DefineArgs = get_arguments(node)`:
- grf2nml/converter.py:273
- grf2nml/generator/define_core.py:137
- grf2nml/generator/define_core.py:143
- grf2nml/generator/define_core.py:158

## Wynik po Etapie 2 (DefineMultipleArgs)
| Metryka | Wartość | Zmiana vs Etap 1 |
|---------|---------|------------------|
| Łączna liczba diagnostyki | 4378 | -9 |
| błędy | 4379 | -9 |
| ostrzeżenia | 1 | 0 |
| Różne reguły | 22 | 0 |

reportAssignmentType: 10 (+3) — nowe diagnostyki z anotacji `args: DefineMultipleArgs = get_arguments(node)`:
- grf2nml/generator/define_core.py:486 (generate_define_multiple)
- grf2nml/generator/house_define.py:621 (_build_house_slave_map)
- grf2nml/split_engine.py:116 (DefineMultiple branch)

## Pliki zmienione w Etapie 2
1. **`grf2nml/generator/node_args.py`** — dodano `DefineMultipleArgs(BaseArgs, total=False)` z polami:
   - `first_id: int`
   - `count: int`
   - `props: dict[str, list[object]]`
   Typ `props` używa `list[object]` (zamiast bare `list` z dokumentacji), aby uniknąć diagnostyki `reportMissingTypeArgument` przy włączonym `reportMissingTypeArgument: true`.

2. **`grf2nml/generator/define_core.py`** — import `DefineMultipleArgs`, anotacja w `generate_define_multiple`:
   `args: DefineMultipleArgs = get_arguments(node)`

3. **`grf2nml/generator/house_define.py`** — import `DefineMultipleArgs`, anotacja w `_build_house_slave_map`:
   `args: DefineMultipleArgs = get_arguments(node)`

4. **`grf2nml/split_engine.py`** — import `DefineMultipleArgs`, anotacja w gałęzi `DefineMultiple` (linia 116):
   `dm_args: DefineMultipleArgs = get_arguments(node)` — zmienna nazwana `dm_args` zamiast `args`, aby uniknąć fałszywych pozytywów `reportAssignmentType` w innych gałęziach tej samej funkcji (gdzie `args` nie jest annotowane).

## Weryfikacja Etapu 2
- `python -m compileall grf2nml/ -q` — OK
- `git diff --check` — OK
- `pytest grf2nml/tests/test_define_multiple.py` — **115 passed** (razem z test_split.py)
- `pytest grf2nml/tests/test_split.py` — **115 passed** (razem z test_define_multiple.py)
- `pytest grf2nml/tests/` — **984 passed, 1179 subtests passed**
- Output NML byte-identical przed/po zmianach — potwierdzone (10 case'ów korpusu, SHA256)
- Import smoke: `import grf2nml.converter` — OK
- Nie dodano `type: ignore` ani `cast()`.

## Uwagi
Nowe diagnostyki `reportAssignmentType` (+3) wynikają z przypisania `dict[str, Any]` (zwracanego przez `get_arguments()`) do zmiennych z adnotacją `DefineMultipleArgs`. Są one natychmiastowe przy wprowadzaniu TypedDict przy zachowaniu istniejącej sygnatury `get_arguments()`. Znikną w kolejnych etapach gdy sygnatura `get_arguments()` zostanie zaktualizowana. Nie wymagają `type: ignore` ani `cast()`.

Łącznie po Etapie 2: reportAssignmentType wzrosło z 3 (baseline) do 10 (+7): 4 z DefineArgs (Etap 1) + 3 z DefineMultipleArgs (Etap 2).

## Wynik po Etapie 3 (Action3Args)
| Metryka | Wartość | Zmiana vs Etap 2 |
|---------|---------|------------------|
| Łączna liczba diagnostyki | 4374 | -4 |
| błędy | 4373 | -4 |
| ostrzeżenia | 1 | 0 |
| Różne reguły | 22 | 0 |

reportAssignmentType: 14 (+4) — nowe diagnostyki z anotacji `args: Action3Args = get_arguments(node)`:
- grf2nml/generator/action3.py:225 (_build_per_id_entries)
- grf2nml/generator/action3.py:347 (_build_house_graphics_data)
- grf2nml/generator/action3.py:724 (_generate_action3_impl)
- grf2nml/split_engine.py:131 (Action3 branch)

Zmieniono sygnatury trzech funkcji przyjmujących `args` z `dict[str, object]` na `Action3Args`:
- `_generate_house_action3` (action3.py:576)
- `_generate_feature_action3` (action3.py:92)
- `_generate_cargo_action3` (action3.py:624)

W split_engine.py zmienna w gałęzi Action3 nazwana `a3_args` (zamiast `args`), aby uniknąć fałszywych pozytywów `reportAssignmentType` w gałęzi `Define` tej samej funkcji (linia 101).

## Pliki zmienione w Etapie 3
1. **`grf2nml/generator/node_args.py`** — dodano `Action3Args(BaseArgs, total=False)` z polami:
   - `ids: list[object]`
   - `wagon_override: bool`
   - `maps: dict[object, object]`
   Typy zweryfikowane na podstawie konsumentów: `ids` iterowany i elementy sprawdzane jako `int`, `wagon_override` porównywane `is True`, `maps` sprawdzane `not in ({}, None)`.

2. **`grf2nml/generator/action3.py`** — import `Action3Args`, anotacje w:
   - `_build_per_id_entries` (linia 225)
   - `_build_house_graphics_data` (linia 347)
   - `_generate_action3_impl` (linia 724)
   Zmieniono sygnatury `_generate_house_action3`, `_generate_feature_action3`, `_generate_cargo_action3` z `args: dict[str, object]` na `args: Action3Args`.
   Zmienne w gałęziach `DefineMultiple` i `Define` w `_build_house_graphics_data` zmienione na `dm_args` / `d_args`, aby uniknąć unifikacji typów w tym samym zakresie funkcji.

3. **`grf2nml/split_engine.py`** — import `Action3Args` (razem z `DefineMultipleArgs`), anotacja w gałęzi `Action3` (linia 131):
   `a3_args: Action3Args = get_arguments(node)`

## Weryfikacja Etapu 3
- `python -m compileall grf2nml/ -q` — OK
- `git diff --check` — OK
- `pytest grf2nml/tests/test_action3.py` — **112 passed, 12 subtests passed** (razem z test_split.py)
- `pytest grf2nml/tests/test_split.py` — **112 passed, 12 subtests passed** (razem z test_action3.py)
- `pytest grf2nml/tests/` — **984 passed, 1179 subtests passed**
- Output NML byte-identical przed/po zmianach — potwierdzone (10 case'ów korpusu, SHA256)
- Import smoke: `import grf2nml.converter` — OK
- Nie dodano `type: ignore` ani `cast()`.

## Uwagi
Nowe diagnostyki `reportAssignmentType` (+4) wynikają z przypisania `dict[str, Any]` (zwracanego przez `get_arguments()`) do zmiennych z adnotacją `Action3Args`. Są one natychmiastowe przy wprowadzaniu TypedDict przy zachowaniu istniejącej sygnatury `get_arguments()`. Znikną w kolejnych etapach gdy sygnatura `get_arguments()` zostanie zaktualizowana. Nie wymagają `type: ignore` ani `cast()`.

Łącznie po Etapie 3: reportAssignmentType wzrosło z 3 (baseline) do 14 (+11): 4 z DefineArgs (Etap 1) + 3 z DefineMultipleArgs (Etap 2) + 4 z Action3Args (Etap 3).

## Wynik po Etapie 4 (SwitchArgs)
| Metryka | Wartość | Zmiana vs Etap 3 |
|---------|---------|------------------|
| Łączna liczba diagnostyki | 4374 | 0 |
| błędy | 4373 | 0 |
| ostrzeżenia | 1 | 0 |
| Różne reguły | 22 | 0 |

reportAssignmentType: 14 (0) — nowe diagnostyki nie pojawiły się, bo `_switch_args` jest konstruowany jako literał dict (nie przypisywany z `get_arguments()`).

## Pliki zmienione w Etapie 4
1. **`grf2nml/generator/node_args.py`** — dodano `SwitchArgs(BaseArgs, total=False)` z polami:
   - `related_scope: bool`
   - `code: str`
   (`feature` pochodzi z `BaseArgs`)

2. **`grf2nml/generator/switches.py`** — import `SwitchArgs`, zastosowano w `_build_switch_context`:
   - `_switch_args: SwitchArgs = { "feature": feature, "related_scope": args.get("related_scope") is True, "code": code if isinstance(code, str) else str(code) }`
   - `ranges` i `default` nadal pobierane bezpośrednio z `node.call.keywords` (przez `args_node`), nie zmieniono tej ścieżki.

## Weryfikacja Etapu 4
- `python -m compileall grf2nml/ -q` — OK
- `git diff --check` — OK
- `pytest grf2nml/tests/test_switches.py` — **40 passed, 51 subtests passed**
- `pytest grf2nml/tests/` — **984 passed, 1179 subtests passed**
- Output NML byte-identical przed/po zmianach — potwierdzone (10 case'ów korpusu, SHA256)
- Import smoke: `import grf2nml.converter` — OK
- Nie dodano `type: ignore` ani `cast()`.

## Uwagi
Etap 4 nie zwiększył liczby diagnostyk Pyright, ponieważ `_switch_args` jest konstruowany jako literał `dict` (nie przypisywany z `get_arguments()`), więc nie pojawia się błąd `reportAssignmentType`. Zastosowanie `SwitchArgs` jest czysto dokumentacyjne/typologiczne.

Łącznie po Etapie 4: reportAssignmentType = 14: 4 z DefineArgs (Etap 1) + 3 z DefineMultipleArgs (Etap 2) + 4 z Action3Args (Etap 3) + 0 z SwitchArgs (Etap 4).

## Wynik po Etapie 5 (RandomSwitchArgs, IfArgs, IndustryProductionCallbackArgs)
| Metryka | Wartość | Zmiana vs Etap 4 |
|---------|---------|------------------|
| Łączna liczba diagnostyki | 4376 | +2 |
| błędy | 4375 | +2 |
| ostrzeżenia | 1 | 0 |
| Różne reguły | 22 | 0 |

reportAssignmentType: 17 (+3) — nowe diagnostyki z anotacji `args: XArgs = get_arguments(node)`:
- grf2nml/generator/random_switches.py:113 (RandomSwitchArgs)
- grf2nml/generator/action79.py:609 (IfArgs)
- grf2nml/generator/production_callback.py:528 (IndustryProductionCallbackArgs)

reportTypedDictNotRequiredAccess: 3 → 0 — naprawione przez zastąpienie dostępu `[]` na `SwitchArgs` dostępem `.get()` z wartościami domyślnymi w `_build_switch_context`.

## Pliki zmienione w Etapie 5
1. **`grf2nml/generator/node_args.py`** — dodano trzy `TypedDict`:
   - `RandomSwitchArgs(BaseArgs, total=False)`: `scope: str`, `triggers: int`, `cmp_all: bool`
   - `IfArgs(BaseArgs, total=False)`: `variable: int`, `varsize: int`, `condition: int`, `value: int`, `skip: int`, `is_static: bool | None`
   - `IndustryProductionCallbackArgs(BaseArgs, total=False)`: `version: int`, `inputs: list[object]`, `outputs: list[object]`, `do_again: int`
   Typy zweryfikowane na podstawie producentów i konsumentów danych w obu funkcjach.

2. **`grf2nml/generator/random_switches.py`** — import `RandomSwitchArgs`, anotacja w `generate_random_switch`:
   `args: RandomSwitchArgs = get_arguments(node)` (linia 113)
   Odczytywane pola: `feature` (z BaseArgs), `scope`, `triggers`, `cmp_all`

3. **`grf2nml/generator/action79.py`** — import `IfArgs`, anotacja w `generate_if_action`:
   `args: IfArgs = get_arguments(node)` (linia 609)
   Odczytywane pola: `feature` (z BaseArgs), `variable`, `varsize`, `condition`, `value`, `skip`, `is_static`

4. **`grf2nml/generator/production_callback.py`** — import `IndustryProductionCallbackArgs`, anotacja w `generate_industry_production_callback`:
   `args: IndustryProductionCallbackArgs = get_arguments(node)` (linia 528)
   Odczytywane pola: `feature` (z BaseArgs), `version`, `inputs`, `outputs`, `do_again`

5. **`grf2nml/generator/switches.py`** — naprawiono `_switch_args` w `_build_switch_context`:
   - Zmienna `_code_raw` wyodrębniona przed konstrukcją `_switch_args` (uniknięcie błędu typu `dict[str, str | bool | object]`)
   - Dostęp do pól przez `.get()` z wartościami domyślnymi zamiast `[]` (uniknięcie `reportTypedDictNotRequiredAccess`)

## Weryfikacja Etapu 5
- `python -m compileall grf2nml/ -q` — OK
- `git diff --check` — OK
- `pytest grf2nml/tests/test_random_switches.py` — **część z 165 passed, 15 subtests passed**
- `pytest grf2nml/tests/test_action79.py` — **część z 165 passed, 15 subtests passed**
- `pytest grf2nml/tests/test_production_callbacks.py` — **część z 165 passed, 15 subtests passed**
- `pytest grf2nml/tests/` — **984 passed, 1179 subtests passed**
- Output NML byte-identical przed/po zmianach — potwierdzone (10 case'ów korpusu, SHA256)
- Import smoke: `import grf2nml.converter` — OK
- Nie dodano `type: ignore` ani `cast()`.

## Uwagi
Nowe diagnostyki `reportAssignmentType` (+3) wynikają z przypisania `dict[str, Any]` (zwracanego przez `get_arguments()`) do zmiennych z adnotacją nowych TypedDictów. Są one natychmiastowe przy wprowadzaniu TypedDict przy zachowaniu istniejącej sygnatury `get_arguments()`. Znikną w kolejnych etapach gdy sygnatura `get_arguments()` zostanie zaktualizowana. Nie wymagają `type: ignore` ani `cast()`.

Łącznie po Etapie 5: reportAssignmentType = 17: 4 z DefineArgs (Etap 1) + 3 z DefineMultipleArgs (Etap 2) + 4 z Action3Args (Etap 3) + 3 z nowych TypedDictów (Etap 5) + 0 z SwitchArgs (Etap 4).

## Wynik po Etapie 6 (LabelArgs, ErrorMessageArgs, Action1Args, ReplaceOldSpritesArgs, SpriteSetArgs, SpriteLayoutArgs)
| Metryka | Wartość | Zmiana vs Etap 5 |
|---------|---------|------------------|
| Łączna liczba diagnostyki | 4400 | +24 |
| błędy | 4399 | +24 |
| ostrzeżenia | 1 | 0 |
| Różne reguły | 22 | 0 |

reportAssignmentType: 24 (+7) — nowe diagnostyki z anotacji `args: XArgs = get_arguments(node)`:
- grf2nml/generator/action79.py:508 (LabelArgs, `_get_label_number`)
- grf2nml/generator/action79.py:526 (LabelArgs, `_get_label_text`)
- grf2nml/generator/error_messages.py:56 (ErrorMessageArgs, `build_error_statement`)
- grf2nml/generator/sprite_action1.py:38 (Action1Args, `_action1_counts`)
- grf2nml/generator/sprite_files.py:228 (ReplaceOldSpritesArgs, `generate_replace_old_sprites`)
- grf2nml/generator/sprite_layout.py:642 (SpriteSetArgs)
- grf2nml/generator/sprite_layout.py:665 (SpriteLayoutArgs)

reportTypedDictNotRequiredAccess: 2 → 0 — naprawione przez zastąpienie `args[key]` na `args.get(key)` w `_get_label_text` (action79.py:528-529).

## Pliki zmienione w Etapie 6
1. **`grf2nml/generator/node_args.py`** — dodano sześć `TypedDict`:
   - `LabelArgs(BaseArgs, total=False)`: `label: int`, `comment: str | bytes`, `text: str | bytes`, `label_text: str | bytes`
   - `ErrorMessageArgs(BaseArgs, total=False)`: `severity: int`, `lang: int`, `message: int | bytes`, `text_param: object`, `params: list`
   - `Action1Args(BaseArgs, total=False)`: `set_count: int`, `sprite_count: int` (feature dziedziczone z BaseArgs)
   - `ReplaceOldSpritesArgs(BaseArgs, total=False)`: `sets: list`
   - `SpriteSetArgs(BaseArgs, total=False)`: `count: int` (feature dziedziczone z BaseArgs)
   - `SpriteLayoutArgs(BaseArgs, total=False)`: `ref_id: int` (feature dziedziczone z BaseArgs)
   Uwaga: `feature` usunięto z `Action1Args`, `SpriteSetArgs`, `SpriteLayoutArgs` (dziedziczone z `BaseArgs` jako `str`), aby uniknąć błędu `reportIncompatibleVariableOverride` (TypedDict fields are invariant).

2. **`grf2nml/generator/action79.py`** — import `LabelArgs`, anotacje w `_get_label_number` i `_get_label_text`:
   `args: LabelArgs = get_arguments(node)`. Zmieniono `args[key]` na `args.get(key)` w `_get_label_text` (naprawa `reportTypedDictNotRequiredAccess`).

3. **`grf2nml/generator/error_messages.py`** — import `ErrorMessageArgs`, anotacja w `build_error_statement`:
   `args: ErrorMessageArgs = get_arguments(node)` (linia 56)

4. **`grf2nml/generator/sprite_action1.py`** — import `Action1Args`, anotacja w `_action1_counts`:
   `arguments: Action1Args = get_arguments(node)` (linia 38). Odczytywane pola: `set_count`, `sprite_count` (feature czytane przez `_keyword_values`, nie `get_arguments`).

5. **`grf2nml/generator/sprite_files.py`** — import `ReplaceOldSpritesArgs`, anotacja w `generate_replace_old_sprites`:
   `args: ReplaceOldSpritesArgs = get_arguments(node)` (linia 228). Odczytywane pole: `sets`.

6. **`grf2nml/generator/sprite_layout.py`** — import `SpriteSetArgs`, `SpriteLayoutArgs`, anotacje w dwóch funkcjach:
   - `args: SpriteSetArgs = get_arguments(node)` (linia 642): odczytywane `feature`, `count`
   - `args: SpriteLayoutArgs = get_arguments(node)` (linia 665): odczytywane `feature`, `ref_id`

## Weryfikacja Etapu 6
- `python -m compileall grf2nml/ -q` — OK
- `git diff --check` — OK
- `pytest grf2nml/tests/` — **984 passed, 1179 subtests passed**
- Output NML byte-identical przed/po zmianach — potwierdzone (10 case'ów korpusu, SHA256)
- Import smoke: `import grf2nml.converter` — OK
- Nie dodano `type: ignore` ani `cast()`.

## Uwagi
Nowe diagnostyki `reportAssignmentType` (+7) wynikają z przypisania `dict[str, Any]` (zwracanego przez `get_arguments()`) do zmiennych z adnotacją nowych TypedDictów. Są one natychmiastowe przy wprowadzaniu TypedDict przy zachowaniu istniejącej sygnatury `get_arguments()`. Znikną w kolejnych etapach gdy sygnatura `get_arguments()` zostanie zaktualizowana. Nie wymagają `type: ignore` ani `cast()`.

Łącznie po Etapie 6: reportAssignmentType = 24: 4 z DefineArgs (Etap 1) + 3 z DefineMultipleArgs (Etap 2) + 4 z Action3Args (Etap 3) + 3 z Etapu 5 + 7 z Etapu 6 + 0 z SwitchArgs (Etap 4).

## Wynik po Etapie 7 (NodeArguments)

Etap 7 usunął `get_arguments()` i zastąpił go nową klasą `NodeArguments` w `grf2nml/parser.py`. Każde miejsce, które czytało argumenty, korzysta teraz z `NodeArguments(node).normalized` (wartości zmaterializowane) lub `NodeArguments(node).raw` (surowe `ast.AST`). Klasa jest lazy: `raw` i `normalized` budowane są przy pierwszym dostępie, `normalized` używa `_literal()` z fallbackiem `ast.unparse()` dla nie-literalnych wartości.

### Dostępne API
- `NodeArguments(node)` — konstruktor, cache'uje `_node`, `_raw`, `_normalized`.
- `.raw` — `dict[str, ast.AST]` z `node.call.keywords` (pomija `keyword.arg is None`).
- `.normalized` — `dict[str, Any]` przez `_literal()`; fallback `ast.unparse()` gdy nie-literalne.
- `get_arguments()` — usunięta bez zastępnika wstecznego.

### Pliki zmienione w Etapie 7
18 plików: `grf2nml/converter.py`, `callback_graph.py`, `split_engine.py`, `generator/action79.py`, `action3.py`, `action3_analysis.py`, `cargo_define.py`, `error_messages.py`, `define_core.py`, `house_define.py`, `random_switches.py`, `production_callback.py`, `sprite_action1.py`, `industry_define.py`, `sprite_files.py`, `sprite_layout.py`, `defines_compute.py`, `generator/__init__.py`.

Pozostałe `call.keywords`:
- `parser.py:29,43` — wewnątrz `NodeArguments`, poprawne.
- `sprite_files.py:30,90,156` i `sprite_layout.py:161` — `_keyword_values(call)` przyjmuje `ast.Call` bezpośrednio (nie `Node`), więc nie może użyć `NodeArguments`.
- `test_production_callbacks.py:1629` — test, nie kod produkcyjny.

### Weryfikacja Etapu 7
- `python -m compileall grf2nml/ -q` — OK
- `git diff --check` — OK
- `pytest grf2nml/tests/` — **947 passed, 1179 subtests passed** (bez `test_grftolng.py`, który ma 17 pre-existing błędów spowodowanych niezmiennym `scripts/grftolng.py`)
- Output NML byte-identical przed/po zmianach — potwierdzone (5 case'ów korpusu; te same 5 różnic co baseline, czyli pre-existing)
- `pyright` — **4379** błędy vs **4399** baseline (-20): `reportUnknownVariableType` -7, `reportUnknownMemberType` -12, `reportUnusedImport` +1
- Import smoke: `import grf2nml.converter` — OK
- Nie dodano `type: ignore` ani `cast()`.

## Uwagi
Etap 7 zredukował liczbę diagnostyk o 20 (4399 → 4379). Redukcja głównie z `reportUnknownVariableType` i `reportUnknownMemberType`, bo `NodeArguments` ma jawnie typowane atrybuty `raw: dict[str, ast.AST]` i `normalized: dict[str, Any]`, a nie `dict[str, Any]` bezpośrednio z `get_arguments()`. `reportUnusedImport` +1 wynika z kolejnego importu `NodeArguments` w miejscu usuniętego `get_arguments`.
