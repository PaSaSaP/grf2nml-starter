PYLANCE AUDIT REPORT — Etap 1: BaseArgs + DefineArgs TypedDict
==============================================================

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

Top 5 reguł po (niezmienione):
- reportUnknownVariableType: 978
- reportUnknownArgumentType: 816
- reportUnusedImport: 767
- reportUnknownMemberType: 681
- reportUnknownParameterType: 365

reportAssignmentType: 7 (+4) — nowe diagnostyki z anotacji `args: DefineArgs = get_arguments(node)`:
- grf2nml/converter.py:273
- grf2nml/generator/define_core.py:137
- grf2nml/generator/define_core.py:143
- grf2nml/generator/define_core.py:158

## Pliki zmienione w Etapie 1
1. **Nowy plik**: `grf2nml/generator/node_args.py` — `BaseArgs` (feature: str) i `DefineArgs` (id: object, props: dict[str, object]), oba `total=False`.
2. `grf2nml/generator/define_core.py` — import `DefineArgs`, anotacje w `_prior_declared_items` (gałąź `Define`) i `_prepare_define`.
3. `grf2nml/converter.py` — import `DefineArgs`, anotacja w `_convert_impl` (pętla po węzłach `Define`).

## Weryfikacja Etapu 1
- `python -m compileall grf2nml/ -q` — OK
- `git diff --check` — OK
- `pytest grf2nml/tests/` — **984 passed, 1179 subtests passed**
- Output NML byte-identical przed/po zmianach — potwierdzone (10 case'ów korpusu, SHA256)
- Import smoke: `import grf2nml.converter` — OK
- Nie dodano `type: ignore` ani `cast()`.

## Uwagi
Nowe diagnostyki `reportAssignmentType` (+4) wynikają z przypisania `dict[str, Any]` (zwracanego przez `get_arguments()`) do zmiennych z adnotacją `DefineArgs`. Są one natychmiastowe przy wprowadzaniu TypedDict przy zachowaniu istniejącej sygnatury `get_arguments()`. Znikną w kolejnych etapach gdy sygnatura `get_arguments()` zostanie zaktualizowana. Nie wymagają `type: ignore` ani `cast()`.
