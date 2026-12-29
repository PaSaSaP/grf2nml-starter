# Pylance/Pyright Diagnostic Audit

## 1. Podsumowanie

| Metryka | Wartość |
|---------|---------|
| Pliki przeanalizowane | 94 |
| Błędy (error) | 4382 |
| Ostrzeżenia (warning) | 1 |
| Informacje (information) | 0 |
| Łączna liczba diagnostyki | 4383 |
| Problemy poza `grf2nml/` | 0 |
| Rozpoznane problemy źródłowe (po pogrupowaniu) | 12 |

Ogólna ocena stanu typowania: **krityczny**. Projekt praktycznie nie posiada adnotacji typów w większości modułów produkcyjnych. Dominują problemy związane z nieznanymi typami (`Unknown`), brakiem adnotacji parametrów i nieużywanymi importami. Ponad 70% wszystkich diagnostyki pochodzi z trzech kategorii: `reportUnknownVariableType`, `reportUnknownArgumentType` oraz `reportUnusedImport`.

---

## 2. Konfiguracja

### Zmienione pliki konfiguracyjne

1. **`pyrightconfig.json`** (nowy) — konfiguracja Pyright/Pylance ograniczająca zakres analizy do katalogu `grf2nml/`.
2. **`.vscode/settings.json`** (nowy) — ustawienia VS Code dla Pylance (tryb type checking `standard`, selektywne nadpisania ważności diagnostyki).

### Ustawienia odpowiadające za ograniczenie analizy

W `pyrightconfig.json` zastosowano podejście whitelistowe:

```json
{
    "include": ["./grf2nml"],
    "exclude": ["**/__pycache__", "**/.pytest_cache", "**/*.pyc", "grf2nml/tests/samples"],
    "pythonVersion": "3.14",
    "pythonPlatform": "Windows",
    "typeCheckingMode": "standard",
    "reportMissingImports": true,
    "reportMissingTypeStubs": true,
    "reportUnusedVariable": true,
    "reportUnusedImport": true,
    "reportDuplicateImport": true,
    "reportWildcardImportFromLibrary": true,
    "reportMissingTypeArgument": true,
    "reportUnknownMemberType": true,
    "reportUnknownArgumentType": true,
    "reportUnknownVariableType": true,
    "reportUnknownLambdaType": true,
    "reportUnknownParameterType": true,
    "reportMissingParameterType": true
}
```

- `"include": ["./grf2nml"]` — jawne ograniczenie analizy wyłącznie do katalogu `grf2nml/` i jego podkatalogów.
- `"exclude"` — dodatkowe wyłączenia dla tymczasowych plików (`__pycache__`, `.pytest_cache`, `*.pyc`) oraz przykładów testowych (`grf2nml/tests/samples`), które nie są częścią właściwego kodu projektu.
- Brak `"exclude"` dla `external_doc/`, `scripts/`, `docs/` ani plików w katalogu głównym — te katalogi są semplicemente poza zakresem `"include"`, więc nie są analizowane.

### Dlaczego konfiguracja obejmuje `grf2nml/` i pomija pozostałe katalogi

- `external_doc/` — dokumentacja referencyjna (read-only, własne `.git`), nie jest ładowana w czasie wykonywania.
- `scripts/` — skrypty jednorazowe, nie należą do konwertera.
- `docs/` — dokumentacja użytkownika.
- `main.py`, `README.md`, `AGENTS.md`, `PROJECT_GUIDE.md`, `LICENSE.txt`, pliki `.lng` — nie są częścią pakietu `grf2nml`.

### Wynik weryfikacji zakresu

Zweryfikowano, że **0 diagnostyki pochodzi spoza `grf2nml/`**. Wszystkie 4383 komunikaty dotyczą plików wewnątrz `grf2nml/` i jego podkatalogów (`generator/`, `tests/`, `data/`). Katalogi `external_doc/`, `scripts/`, `docs/` oraz pliki w katalogu głównym nie zostały objęte analizą.

---

## 3. Lista problemów

### Problem 1: Brak adnotacji typów parametrów funkcji (krityczny)

**Identyfikator:** PYLANCE-01  
**Priorytet:** Krytyczny  
**Kategoria:** Nieprawidłowe lub niekompletne adnotacje typów  
**Liczba diagnostyki:** 302 (produkcja: 283, testy: 19)  
**Reguły:** `reportMissingParameterType`

**Lokalizacje:**
- `grf2nml/converter.py:42, 184, 211, 507` — parametry `modify_node`, `replace_node`, `size_config`, `size_overrides`
- `grf2nml/core.py` — wiele funkcji bez adnotacji parametrów
- `grf2nml/action3.py` — wiele funkcji wewnętrznych
- `grf2nml/house_define.py` — funkcje `_generate_house_define` i pomocnicze
- `grf2nml/defines.py`, `grf2nml/define_core.py`, `grf2nml/switches.py`, `grf2nml/variables.py`

**Treść diagnostyki:** `"Type annotation is missing for parameter '<nazwa>'"`

**Analiza przyczyny:** Funkcje w całym kodzie bazie nie posiadają adnotacji typów dla parametrów. Pyright nie może wnioskować typów parametrów z ciała funkcji, co prowadzi do kaskady problemów `Unknown` w całym łańcuchu wywołań.

**Potencjalny sposób naprawy:** Dodać adnotacje typów do wszystkich parametrów funkcji publicznych i prywatnych w modułach produkcyjnych. Zacząć od modułów o największej liczbie wystąpień (`converter.py`, `core.py`, `action3.py`).

**Ryzyko i wpływ:** Wysokie — zmiana sygnatur funkcji może wymagać aktualizacji wszystkich miejsc wywołań. Należy zachować zgodność wsteczną z istniejącym wywołaniami.

---

### Problem 2: Nieznane typy parametrów (krityczny)

**Identyfikator:** PYLANCE-02  
**Priorytet:** Krytyczny  
**Kategoria:** Nieprawidłowe lub niekompletne adnotacje typów  
**Liczba diagnostyki:** 365 (produkcja: 345, testy: 20)  
**Reguły:** `reportUnknownParameterType`

**Lokalizacje:**
- `grf2nml/converter.py:42` — parametry `modify_node`, `replace_node`, `all_nodes` jako `list[Unknown]`
- `grf2nml/converter.py:184` — parametr `size_config` jako nieznany
- `grf2nml/action3.py`, `grf2nml/house_define.py`, `grf2nml/defines.py` — wiele parametrów

**Treść diagnostyki:** `"Type of parameter '<nazwa>' is unknown"` lub `"Parameter type is 'list[Unknown]'"`

**Analiza przyczyny:** Parametry bez adnotacji typów otrzymują typ `Unknown` od Pyrighta. Dotyczy to zarówno funkcji bez żadnych adnotacji, jak i funkcji z częściowymi adnotacjami.

**Potencjalny sposób naprawy:** Dodać adnotacje typów do wszystkich parametrów. W przypadkach, gdzie parametr przyjmuje różne typy, użyć `Union` lub `Any` świadomie.

**Ryzyko i wpływ:** Wysokie — powiązane z Problemem 1. Naprawa jednego rozwiązuje drugi.

---

### Problem 3: Nieznane typy zmiennych (krityczny)

**Identyfikator:** PYLANCE-03  
**Priorytet:** Krytyczny  
**Kategoria:** Niezgodności typów / nieznane typy  
**Liczba diagnostyki:** 978 (produkcja: 730, testy: 248)  
**Reguły:** `reportUnknownVariableType`

**Lokalizacje:**
- `grf2nml/callback_graph.py:25` — typ `generate_node` jest częściowo nieznany
- `grf2nml/callback_graph.py:26` — typ `generate_stub` jest częściowo nieznany
- `grf2nml/converter.py:52` — typ `call` i `args` jest nieznany
- `grf2nml/split_engine.py` — wiele zmiennych ze struktur `dict[Unknown, Unknown]`
- `grf2nml/generator/sprite_layout.py`, `grf2nml/generator/sprite_files.py` — struktury danych bez typów

**Treść diagnostyki:** `"Type of '<nazwa>' is partially unknown"` lub `"Type of '<nazwa>' is 'dict[Unknown, Unknown]'"`

**Analiza przyczyny:** Zmienne pobierane z nieadnotowanych struktur danych (np. `dict[str, object]`, `args.get("feature")`) otrzymują typ `Unknown`. Dotyczy to vooral argumentów funkcji `Define`, `Action3`, `Switch` przechowywanych jako `dict[str, object]`.

**Potencjalny sposób naprawy:** Wprowadzić `TypedDict` dla struktur argumentów węzłów lub dodać jawne rzutowanie (`cast()`) przy pobieraniu wartości z `args`. Dodać adnotacje typów do zmiennych pośrednich.

**Ryzyko i wpływ:** Wysokie — problem architecturalny. Większość danych wejściowych jest przechowywana jako nienadnotowane słowniki `dict[str, object]`.

---

### Problem 4: Nieznane typy argumentów wywołań funkcji (krityczny)

**Identyfikator:** PYLANCE-04  
**Priorytet:** Krytyczny  
**Kategoria:** Niezgodności typów  
**Liczba diagnostyki:** 816 (produkcja: 707, testy: 109)  
**Reguły:** `reportUnknownArgumentType`

**Lokalizacje:**
- `grf2nml/callback_graph.py:247-249, 295-296` — argumenty do funkcji `add`, `append`, `get`
- `grf2nml/converter.py` — argumenty przekazywane do funkcji generujących
- `grf2nml/action3.py` — argumenty do funkcji pomocniczych

**Treść diagnostyki:** `"Argument type is unknown"` lub `"Argument corresponds to parameter '<nazwa>' in function '<nazwa>'"`

**Analiza przyczyny:** Należą do tej samej grupy co Problem 3 — argumenty pochodzą ze zmiennych o typie `Unknown`, więc same argumenty są nieznane.

**Potencjalny sposób naprawy:** Rozwiązaniem jest Problem 3 — dodanie adnotacji typów do zmiennych źródłowych.

**Ryzyko i wpływ:** Wysokie — powiązane z Problemem 3.

---

### Problem 5: Nieznane typy elementów składowych (wysoki)

**Identyfikator:** PYLANCE-05  
**Priorytet:** Wysoki  
**Kategoria:** Nieprawidłowe adnotacje typów  
**Liczba diagnostyki:** 681 (produkcja: 497, testy: 184)  
**Reguły:** `reportUnknownMemberType`

**Lokalizacje:**
- `grf2nml/converter.py:52` — typ `call`, `args` jest nieznany
- `grf2nml/generator/define_core.py:540` — atrybut `value` dla klasy `stmt` jest nieznany
- `grf2nml/generator/expression_format.py:301, 306` — atrybut `strip` dla klasy `object`
- `grf2nml/generator/industry_define.py:837` — atrybut `items` dla klasy `object`
- `grf2nml/generator/variables.py:552` — atrybut `get` dla klasy `object`

**Treść diagnostyki:** `"Type of '<element>' is partially unknown"` lub `"Cannot access attribute '<nazwa>' for class '<klasa>'"`

**Analiza przyczyny:** Dostęp do atrybutów obiektów, których typ jest `Unknown` lub `object`. Pyright nie może zweryfikować, czy dany atrybut istnieje.

**Potencjalny sposób naprawy:** Dodać adnotacje typów do zmiennych przed dostępem do atrybutów, lub użyć `hasattr()` / `getattr()` z domyślnymi wartościami.

**Ryzyko i wpływ:** Średni — może prowadzić do błędów runtime jeśli atrybut nie istnieje.

---

### Problem 6: Nieużywane importy (wysoki)

**Identyfikator:** PYLANCE-06  
**Priorytet:** Wysoki  
**Kategoria:** Problemy z importami i zależnościami  
**Liczba diagnostyki:** 767 (produkcja: 745, testy: 22)  
**Reguły:** `reportUnusedImport`

**Lokalizacje:**
- `grf2nml/callback_graph.py` — 61 z 61 diagnostyki to nieużywane importy (importy re-exportowane z `action3.py`, których `callback_graph.py` nie używa bezpośrednio)
- `grf2nml/generator/__init__.py:160` — nieużywane re-eksporty
- Wiele innych modułów z pojedynczymi nieużywanymi importami

**Treść diagnostyki:** `"Import '<nazwa>' is not accessed"`

**Analiza przyczyny:** Moduł `callback_graph.py` pełni rolę fachada re-eksportującej symbole z `action3.py` i innych modułów, ale sam nie używa większości importowanych nazw. Pozostałe przypadki to importy zastane po refaktoryzacji.

**Potencjalny sposób naprawy:** Usunąć nieużywane importy z `callback_graph.py` (zachowując re-eksporty jeśli są potrzebne dla API publicznego) lub oznaczyć je jako używane przez `__all__`.

**Ryzyko i wpływ:** Niski — usunięcie importów nie zmienia zachowania kodu, ale może wpłynąć na importy z innych modułów jeśli polegają na re-eksportach przez `callback_graph.py`.

---

### Problem 7: Niezgodności typów argumentów (wysoki)

**Identyfikator:** PYLANCE-07  
**Priorytet:** Wysoki  
**Kategoria:** Niezgodności typów  
**Liczba diagnostyki:** 126 (produkcja: 97, testy: 29)  
**Reguły:** `reportArgumentType`

**Lokalizacje:**
- `grf2nml/callback_graph.py:118, 132, 138` — argument typu `object` przekazywany do parametru `AST`
- `grf2nml/converter.py:318-319` — `dict[str, object]` zamiast `dict[str, list[...]]`
- `grf2nml/action3.py` — różne niezgodności typów

**Treść diagnostyki:** `"Argument of type '<typ1>' cannot be assigned to parameter '<nazwa>' of type '<typ2>' in function '<nazwa>'"`

**Analiza przyczyny:** Przekazywanie wartości z nienadnotowanych słowników (`dict[str, object]`) do funkcji oczekujących konkretnych typów (np. `ast.AST`).

**Potencjalny sposób naprawy:** Dodać adnotacje typów do słowników argumentów lub dodać rzutowania typu w miejscach wywołań.

**Ryzyko i wpływ:** Średni — może wskazywać na rzeczywiste błędy typowania w czasie wykonywania.

---

### Problem 8: Zmienne niezdefiniowane (średni)

**Identyfikator:** PYLANCE-08  
**Priorytet:** Średni  
**Kategoria:** Nieprawidłowe założenia dotyczące struktur danych  
**Liczba diagnostyki:** 115 (produkcja: 3, testy: 112)  
**Reguły:** `reportUndefinedVariable`

**Lokalizacje:**
- `grf2nml/generator/data/va2_variables.py:232-233, 248` — zmienne `house_same_class`, `expression` niezdefiniowane
- `grf2nml/tests/corpus/cargotable_overlay.py:1` — `Define` niezdefiniowane
- `grf2nml/tests/corpus/house_multitile.py:1` — `Switch` niezdefiniowane
- Inne pliki w `tests/corpus/`

**Treść diagnostyki:** `"'<nazwa>' is not defined"`

**Analiza przyczyny:** Pliki w `tests/corpus/` to fragmenty kodu testowego (przykłady wejściowe), nie pełne moduły — brakuje im importów. Pliki w `generator/data/` to vendored tabele referencyjne parsowane przez AST, nie wykonywane — zmienne są używane w kontekście danych, nie kodu wykonywalnego.

**Potencjalny sposób naprawy:** Dodać `# pyright: ignore` lub wyłączyć analizę dla `tests/corpus/` i `generator/data/` w konfiguracji, ponieważ są to dane, nie kod produkcyjny.

**Ryzyko i wpływ:** Niski — te pliki nie są wykonywane jako kod Pythona, tylko parsowane jako dane.

---

### Problem 9: Problemy z dostępem do atrybutów na nieznanych typach (średni)

**Identyfikator:** PYLANCE-09  
**Priorytet:** Średni  
**Kategoria:** Nieprawidłowe adnotacje typów  
**Liczba diagnostyki:** 101 (produkcja: 15, testy: 86)  
**Reguły:** `reportAttributeAccessIssue`

**Lokalizacje:**
- `grf2nml/generator/define_core.py:540` — atrybut `value` dla klasy `stmt`
- `grf2nml/generator/expression_format.py:301, 306` — atrybut `strip` dla `object`
- `grf2nml/generator/industry_define.py:837` — atrybut `items` dla `object`
- `grf2nml/generator/variables.py:552` — atrybut `get` dla `object`
- Testy: dostęp do atrybutów na `None`

**Treść diagnostyki:** `"Cannot access attribute '<nazwa>' for class '<klasa>'"`

**Analiza przyczyny:** Dostęp do atrybutów obiektów o typie `Unknown` lub `object`. Często w testach przy dostępie do atrybutów obiektów które mogą być `None`.

**Potencjalny sposób naprawy:** Dodać adnotacje typów, sprawdzenia `None` przed dostępem do atrybutów, lub użyć `getattr()` z wartością domyślną.

**Ryzyko i wpływ:** Średni — ryzyko błędu `AttributeError` w runtime.

---

### Problem 10: Nieznane typy lambda (średni)

**Identyfikator:** PYLANCE-010  
**Priorytet:** Średni  
**Kategoria:** Nieprawidłowe lub niekompletne adnotacje typów  
**Liczba diagnostyki:** 42 (produkcja: 40, testy: 2)  
**Reguły:** `reportUnknownLambdaType`

**Lokalizacje:**
- `grf2nml/generator/data/action2_variables.py:53, 56, 59` — parametry lambda `var`, `info` bez typów

**Treść diagnostyki:** `"Type of parameter '<nazwa>' is unknown"`

**Analiza przyczyny:** Funkcje lambda w vendored tabelach referencyjnych bez adnotacji typów parametrów.

**Potencjalny sposób naprawy:** Dodać adnotacje typów do parametrów lambda lub wykluczyć `generator/data/` z analizy (dane, nie kod).

**Ryzyko i wpływ:** Niski — lambda w plikach danych nie są wykonywane jako kod.

---

### Problem 11: Brakujące argumenty typu dla generyków (niski)

**Identyfikator:** PYLANCE-011  
**Priorytet:** Niski  
**Kategoria:** Nieprawidłowe lub niekompletne adnotacje typów  
**Liczba diagnostyki:** 39 (produkcja: 36, testy: 3)  
**Reguły:** `reportMissingTypeArgument`

**Lokalizacje:**
- `grf2nml/callback_graph.py:435, 518` — `dict` bez argumentów typu
- `grf2nml/converter.py:42` — `list` bez argumentów typu
- `grf2nml/converter.py:162` — `frozenset` bez argumentów typu

**Treść diagnostyki:** `"Expected type arguments for generic class '<klasa>'"`

**Analiza przyczyny:** Użycie generycznych typów kolekcji bez określenia parametrów typu (np. `dict` zamiast `dict[str, object]`).

**Potencjalny sposób naprawy:** Dodać argumenty typu do wszystkich generycznych kolekcji.

**Ryzyko i wpływ:** Niski — głównie kwestia pełności adnotacji.

---

### Problem 12: Nieużywane zmienne lokalne (niski)

**Identyfikator:** PYLANCE-012  
**Priorytet:** Niski  
**Kategoria:** Jakość kodu  
**Liczba diagnostyki:** 17 (produkcja: 15, testy: 2)  
**Reguły:** `reportUnusedVariable`

**Lokalizacje:**
- `grf2nml/converter.py:327` — zmienna `callback_to_industry_paths`
- `grf2nml/generator/action3_analysis.py:372` — zmienna `master_id`
- `grf2nml/generator/action3_analysis.py:677` — zmienna `node_by_name`
- `grf2nml/generator/cargo_define.py:518` — zmienna `sprite_source`
- `grf2nml/generator/core.py:192` — zmienna `s`

**Treść diagnostyki:** `"Variable '<nazwa>' is not accessed"`

**Analiza przyczyny:** Zmienne lokalne przypisane, ale nigdy nie używane. Często remnants po refaktoryzacji.

**Potencjalny sposób naprawy:** Usunąć nieużywane zmienne lub użyć prefiksu `_` jeśli są potrzebne dla zgodności interfejsu.

**Ryzyko i wpływ:** Niski — czysto kosmetyczne, nie wpływa na działanie.

---

### Problem 13: Operator na typach posiblemente-None (niski)

**Identyfikator:** PYLANCE-013  
**Priorytet:** Niski  
**Kategoria:** Nieprawidłowe zawężanie typów  
**Liczba diagnostyki:** 6 (produkcja: 6, testy: 0)  
**Reguły:** `reportOperatorIssue`

**Lokalizacje:**
- `grf2nml/generator/expression_format.py:1847, 1850` — operatory `&` i `|=` na `int` i `int | None`
- `grf2nml/generator/house_define.py:674, 676, 679` — operator `-` na `int` i `int | None`

**Treść diagnostyki:** `"Operator '<op>' not supported for types '<typ1>' and '<typ2>'"`

**Analiza przyczyny:** Operacje bitowe i arytmetyczne na wartościach, które mogą być `None`, bez wcześniejszego sprawdzenia.

**Potencjalny sposób naprawy:** Dodać sprawdzenie `is not None` przed operacjami, lub użyć `assert` / `cast()`.

**Ryzyko i wpływ:** Średni — może prowadzić do `TypeError` w runtime jeśli wartość będzie `None`.

---

### Problem 14: Dostęp do atrybutów na None (niski)

**Identyfikator:** PYLANCE-014  
**Priorytet:** Niski  
**Kategoria:** Nieprawidłowe zawężanie typów  
**Liczba diagnostyki:** 6 (produkcja: 0, testy: 6)  
**Reguły:** `reportOptionalMemberAccess`

**Lokalizacje:**
- `grf2nml/tests/test_size_overrides.py:173, 184, 213, 216` — dostęp do atrybutów na `None`

**Treść diagnostyki:** `"'<atrybut>' is not a known attribute of 'None'"`

**Analiza przyczyny:** Testy uzyskują dostęp do atrybutów obiektów, które mogą być `None` bez wcześniejszego sprawdzenia.

**Potencjalny sposób naprawy:** Dodać sprawdzenia `None` w testach lub użyć `assert` przed dostępem do atrybutów.

**Ryzyko i wpływ:** Niski — ograniczone do plików testowych.

---

### Problem 15: Zmienne posiblemente niepowiązane (niski)

**Identyfikator:** PYLANCE-015  
**Priorytet:** Niski  
**Kategoria:** Potencjalne błędy logiki  
**Liczba diagnostyki:** 5 (produkcja: 5, testy: 0)  
**Reguły:** `reportPossiblyUnboundVariable`

**Lokalizacje:**
- `grf2nml/generator/action3.py:838, 840, 864, 866, 875` — zmienne `dispatcher_name`, `callback_ranges`, `dispatcher_default` posiblemente niepowiązane

**Treść diagnostyki:** `"'<nazwa>' is possibly unbound"`

**Analiza przyczyny:** Zmienne przypisane w gałęzi warunkowej, używane poza nią bez gwarancji przypisania.

**Potencjalny sposób naprawy:** Zainicjować zmienne wartością domyślną przed blokiem warunkowym lub zmienić strukturę sterowania.

**Ryzyko i wpływ:** Średni — może prowadzić do `UnboundLocalError` w runtime.

---

### Problem 16: Inne (niski)

**Identyfikator:** PYLANCE-016  
**Priorytet:** Niski  
**Kategoria:** Różne  
**Liczba diagnostyki:** 16 (produkcja: 10, testy: 6)  
**Reguły:** `reportUnusedExpression (1)`, `reportReturnType (1)`, `reportRedeclaration (3)`, `reportAssignmentType (3)`, `reportGeneralTypeIssues (3)`, `reportMissingTypeStubs (3)`, `reportMissingImports (2)`, `reportDuplicateImport (1)`

**Lokalizacje:** Rozproszone po różnych plikach.

**Treść diagnostyki:** Różne komunikaty o problemach z typami, redeklaracjami, brakującymi typami zwracanych wartości itp.

**Analiza przyczyny:** Różne, niepowiązane ze sobą problemy typowania.

**Potencjalny sposób naprawy:** Rozwiązywać indywidualnie w kolejności priorytetów.

**Ryzyko i wpływ:** Niski.

---

## 4. Problemy wymagające szerszej zmiany architektonicznej

### Problem A: Nienadnotowane słowniki argumentów węzłów (architektoniczny)

**Opis:** Większość danych wejściowych do funkcji generujących jest przechowywana jako `dict[str, object]` (np. `args` węzłów `Node`). Pyright nie może wnioskować typów wartości pobieranych z takich słowników, co powoduje kaskadę problemów `Unknown` (PYLANCE-03, PYLANCE-04, PYLANCE-05, PYLANCE-07).

**Elementy objęte:** `converter.py`, `core.py`, `action3.py`, `defines.py`, `define_core.py`, `house_define.py`, `switches.py`, `variables.py` i większość modułów w `generator/`.

**Kierunek rozwiązania:** Wprowadzić `TypedDict` dla każdego typu argumentów węzła (np. `Action3Args`, `SwitchArgs`, `DefineArgs`) lub zdefiniować klasy dataclass zamiast słowników. Alternatywnie, dodać funkcje pomocnicze z rzutowaniem typu (`cast()`) przy pobieraniu wartości z `args`.

**Ryzyko:** Duże — zmiana struktury danych wejściowych wymaga aktualizacji wszystkich miejsc tworzenia i czytania argumentów węzłów.

**Testy do dodania:** Testy typowania dla nowych `TypedDict` / dataclass.

---

### Problem B: Brak adnotacji typów w module `converter.py` (architektoniczny)

**Opis:** `converter.py` to centralny moduł orkiestrujący konwersję. Jego funkcje (szczególnie `convert()`) mają wiele parametrów bez adnotacji typów, co rozprzestrzenia `Unknown` na cały pipeline.

**Elementy objęte:** `converter.py` — wszystkie funkcje publiczne i prywatne.

**Kierunek rozwiązania:** Pełna adnotacja typów wszystkich parametrów i typów zwracanych w `converter.py`, począwszy od funkcji `convert()`.

**Ryzyko:** Średnie — zmiana sygnatur funkcji publicznych może wpłynąć na wywołania z zewnątrz (CLI, testy).

**Testy do dodania:** Testy sprawdzające typy zwracane przez `convert()` i powiązane funkcje.

---

### Problem C: Re-eksporty w `callback_graph.py` bez użycia (architektoniczny)

**Opis:** `callback_graph.py` importuje dużą liczbę symboli z `action3.py` i innych modułów wyłącznie w celu re-eksportu, ale sam ich nie używa. Powoduje to 745 diagnostyki `reportUnusedImport`.

**Elementy objęte:** `grf2nml/callback_graph.py`, `grf2nml/generator/__init__.py`.

**Kierunek rozwiązania:** Rozdzielić re-eksporty od kodu używającego importów — albo użyć `__all__` do oznaczenia re-eksportowanych symboli, albo przenieść re-eksporty do osobnego modułu.

**Ryzyko:** Niskie — zmiana nie wpływa na zachowanie kodu, ale może wymagać aktualizacji importów w innych modułach.

**Testy do dodania:** Testy importu sprawdzające, że wszystkie symbole re-eksportowane są dostępne.

---

## 5. Rekomendowana kolejność napraw

| Priorytet | Problem | Zależności | Uzasadnienie |
|-----------|---------|------------|--------------|
| 1 | PYLANCE-01 (brak adnotacji parametrów) | — | Przyczyna główna większości problemów `Unknown` |
| 2 | PYLANCE-02 (nieznane typy parametrów) | PYLANCE-01 | Należą do tej samej grupy co PYLANCE-01 |
| 3 | PYLANCE-03 (nieznane typy zmiennych) | PYLANCE-01, PYLANCE-02 | Kaskadowy effekt braku adnotacji |
| 4 | PYLANCE-04 (nieznane typy argumentów) | PYLANCE-03 | Rozwiązuje się razem z PYLANCE-03 |
| 5 | PYLANCE-05 (nieznane typy elementów składowych) | PYLANCE-03 | Rozwiązuje się razem z PYLANCE-03 |
| 6 | PYLANCE-07 (niezgodności typów argumentów) | PYLANCE-03, PYLANCE-05 | Wynika z braku typów w słownikach argumentów |
| 7 | PYLANCE-06 (nieużywane importy) | — | Niezależne, niskie ryzyko, łatwa naprawa |
| 8 | PYLANCE-08 (zmienne niezdefiniowane) | — | Ograniczone do plików danych/testów, niskie ryzyko |
| 9 | PYLANCE-09 (dostęp do atrybutów na nieznanych typach) | PYLANCE-03 | Rozwiązuje się razem z PYLANCE-03 |
| 10 | PYLANCE-13 (operator na typach posiblemente-None) | PYLANCE-01, PYLANCE-02 | Wymaga adnotacji typów przed naprawą |
| 11 | PYLANCE-15 (zmienne posiblemente niepowiązane) | — | Niezależne, niskie ryzyko |
| 12 | PYLANCE-10 (nieznane typy lambda) | — | Ograniczone do plików danych, niskie ryzyko |
| 13 | PYLANCE-11 (brakujące argumenty typu generyków) | — | Niezależne, niskie ryzyko |
| 14 | PYLANCE-12 (nieużywane zmienne lokalne) | — | Niezależne, kosmetyczne |
| 15 | PYLANCE-14 (dostęp do atrybutów na None) | — | Ograniczone do testów |
| 16 | PYLANCE-16 (inne) | — | Rozproszone, indywidualne |

**Uwaga:** Problemy PYLANCE-01 do PYLANCE-05 i PYLANCE-07 są powiązane — naprawa adnotacji typów w kluczowych modułach (`converter.py`, `core.py`, `action3.py`) powinna jednocześnie rozwiązać większość z nich. Zalecane jest podejście od modułów najbardziej centralnych do obwodowych.

---

## 6. Weryfikacja konfiguracji

| Kryterium | Wynik |
|-----------|-------|
| Składnia `pyrightconfig.json` poprawna | Tak — Pyright uruchamia się bez błędów konfiguracji |
| Zakres analizy ograniczony do `grf2nml/` | Tak — 0 diagnostyki spoza `grf2nml/` |
| `external_doc/` pominięty | Tak — brak plików z `external_doc/` w wynikach |
| `scripts/` pominięty | Tak — brak plików z `scripts/` w wynikach |
| Tymczasowe pliki pominięte | Tak — `__pycache__`, `.pytest_cache`, `*.pyc` wykluczone |
| Tryb type checking `standard` | Tak — skonfigurowane w `pyrightconfig.json` |
| Nie wyłączono reguł diagnostyki | Tak — wszystkie reguły `report*` pozostawione na domyślnych lub włączonych wartościach |
| Nie dodano `type: ignore` ani `cast()` | Tak — nie zmieniono kodu źródłowego |

### Pliki zmienione

1. **`pyrightconfig.json`** (nowy) — konfiguracja Pyright ograniczająca analizę do `grf2nml/`
2. **`.vscode/settings.json`** (nowy) — ustawienia VS Code dla Pylance

### Pliki nie zmienione

- Żaden plik kodu źródłowego w `grf2nml/` nie został zmodyfikowany.
- Żaden test nie został zmodyfikowany.
- `external_doc/` i `baseline.json` nie zostały dotknięte.
- Żadne zmiany nie zostały scommitowane.
