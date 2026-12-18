# grf2nml-starter

Mały szkielet konwertera wyjścia dekompilatora GRF do NML.

## Uruchomienie

Wymaga Pythona 3.10+.

```bash
python -m grf2nml.main fishing_ground.txt -o fishing_ground.nml
```

## Założenia

- Plik wejściowy jest składniowo poprawnym kodem Pythonopodobnym.
- Plik jest parsowany przez `ast.parse`; kod wejściowy nigdy nie jest wykonywany.
- Elementy są przetwarzane w kolejności występowania w pliku.
- `Comment(b'...')` staje się komentarzem `// ...` w NML.
- `Define` jest częściowo mapowany.
- `ReplaceOldSprites` wraz z `ImageFile` i `FileSprite` jest mapowany na bloki
  `replace` oraz `alternative_sprites`; niezgodna liczba sprite'ów dostaje TODO.
- Pozostałe wskazane konstrukcje są rozpoznawane i dostają komentarz `TODO`.
- Nieznane lub niejednoznaczne właściwości `Define` są wypisywane jako `TODO`, zamiast zgadywania.

## Rozbudowa

Dodaj obsługę nowego typu w `generate_node()` w `grf2nml/generator.py`,
a właściwą konwersję umieść w osobnej funkcji `generate_NAZWA()`.

Parser już rozpoznaje:
`Action1`, `Action3`, `BasicSpriteLayout`, `ExtendedSpriteLayout`,
`Switch`, `IndustryProductionCallback`, `ReplaceOldSprites`,
`FileSprite`, `ImageFile`.

## Uwaga dotycząca `Define`

W przykładzie mapowane są tylko bezpośrednie i jednoznaczne odpowiedniki:
- `substitute_type` -> `substitute`
- `land_shape_flags` -> `land_shape_flags`
- `cb_flags` -> `callback_flags`
- `anim_speed` -> `animation_speed`
- `cb25_triggers` -> `animation_triggers`
- `flags` -> `special_flags`

`tile_acceptance_1/2/3` oraz `anim_info` pozostają jawnie oznaczone jako TODO.
Ich konwersja wymaga rozpakowania formatu NFO i nie powinna być robiona przez
mechaniczne przepisanie liczby do NML.
