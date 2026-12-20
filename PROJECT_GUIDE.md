# PROJECT_GUIDE.md

Technical map of the `grf2nml-starter` project for AI agents.

This document describes the actual, implemented state of the converter — not planned or desired behavior. If you plan to modify code, read this first, then verify against the current source.

---

## 1. Project inventory

### Repository layout (root)

```
grf2nml_starter/                 # repository root / working directory
├── main.py                      # CLI entry point; adds root to sys.path, calls grf2nml.main.main
├── README.md                    # user-facing usage notes (cargotable, size-config, callback return codes)
├── LICENSE.md
├── .gitignore                   # only __pycache__
├── scripts/                     # one-off helper scripts (not part of the converter)
│   ├── grftolng.py
│   ├── image_convert_old_to_default_palette.py
│   └── file_cut_lines_from_to.py
├── .kilo/                       # Kilo agent-manager runtime (run-script.ps1 only)
│   └── run-script.ps1
├── external_doc/                # reference documentation + source tables (read-only, untracked)
│   ├── GRFSpecs/                # ~477 GRF/NML spec text files (actions, callbacks, constants, defaults)
│   ├── global_constants.py      # NML constant_numbers table (source: NML project)
│   ├── action2var_variables.py  # Action2 variable tables (source: NML project)
│   ├── va2vars.py               # VA2 variable tables (source: grf-py project)
│   ├── action3_callbacks.py     # Action3 callback name->number mapping (source: NML project)
│   └── .git/                    # nested git repo for external_doc (do not touch)
└── grf2nml/                     # Python package (the converter)
    ├── __init__.py              # one-line docstring
    ├── main.py                  # argparse CLI (input, -o, --cargotable, --size-config, --log-file, --log-level)
    ├── converter.py             # convert(): parse -> collect callback contexts -> generate per node -> write NML
    ├── parser.py                # Node dataclass, parse_file(), SUPPORTED_KINDS, get_arguments/get_positional
    ├── project_logging.py       # logging + Progress helper
    ├── cargotable.py            # CargoTable: parse/load/format cargo labels from cargotable files
    ├── generator.py             # package __init__ re-export surface + FEATURE_NAMES / ACTION3_FEATURE_NAMES /
    │                              big block of shared constants/tables (also duplicated in generator/constants.py)
    ├── generator/               # NML generation modules (see 1.2)
    └── tests/                   # pytest test suite + samples/
```

### 1.1 Production code files (`grf2nml/`)

| File | Purpose | Main responsibility | Type |
|------|---------|---------------------|------|
| `main.py` | CLI entry | argparse, dispatches to `convert()` | production |
| `converter.py` | Conversion orchestration | `convert(input, output, …)`; stages: parse, collect Action3 callback contexts, build Action2 maps, generate per node, write header + chunks | production |
| `parser.py` | GRF decompiler-output parser | `Node` dataclass (kind/name/call/line/source), `parse_file()` yields Nodes for `SUPPORTED_KINDS`; `get_arguments()`, `get_positional()` | production |
| `project_logging.py` | Logging + progress | `setup_logging()`, `get_logger()`, `Progress` (single-line terminal progress) | production |
| `cargotable.py` | Cargo label table | `CargoTable`, `parse_cargotable()`, `load_cargotable()`, `resolve_cargo_label()` | production |
| `generator/__init__.py` | Re-export surface | Re-exports all public names from generator sub-modules | production |
| `generator/core.py` | Node dispatch | `generate_node()` — routes each `Node.kind` to the right generator | production |
| `generator/defines.py` | Define -> item/property | `generate_define()`, `_generate_industry_define()`, `generate_industry_production_callback()`, cargo/type decoding helpers | production |
| `generator/action3.py` | Action3 -> graphics/callbacks | `generate_action3()`, `_action3_target()`, `_action3_dispatcher()`, callback-context collection (`_collect_switch_callback_contexts`, `_collect_switch_callback_names`, `_collect_object_callback_names`, `_build_object_new_names`) | production |
| `generator/switches.py` | Switch -> NML switch | `generate_switch()`, comparison-switch optimization, var->64 rewrite, percentage scaling | production |
| `generator/random_switches.py` | RandomSwitch -> NML random_switch | `generate_random_switch()` | production |
| `generator/sprites.py` | Sprites/layouts/ActionA | `generate_action1()` (spriteset), `generate_sprite_layout()` (spritelayout), `generate_replace_old_sprites()` (replace/alternative_sprites), FileSprite parsing | production |
| `generator/variables.py` | Var spec -> NML var/getbits | `_format_var_inner()`, `_format_var_expression()`, VA2/Action2 table lookup, persistent/temp/parameter storage reads | production |
| `generator/expressions.py` | Expression formatting | `_format_switch_expression()`, `_format_contextual_constant()`, `_format_expression_constants()`, pseudo-operator handling | production |
| `generator/references.py` | Action2 reference resolution | `build_action2_maps()`, `resolve_action2_name()`, `is_action2_node()` | production |
| `generator/loader.py` | External table loading | Loads `global_constants.py`, `action2var_variables.py`, `va2vars.py`, `action3_callbacks.py` from `external_doc/` via AST (no execution) | production |
| `generator/constants.py` | Static mapping data | `FEATURE_NAMES`, `ACTION3_FEATURE_NAMES`, `DEFINE_PROPERTY_MAP`, `INDUSTRY_*_MAP/FLAGS`, `BITMASK_PROPERTIES`, `CARGO_ACCEPTANCE_PROPERTIES`, `CONSTANT_CONTEXT_PREFIXES`, `VARIABLE_CONSTANT_CONTEXTS`, `SOURCE_ZOOM_LEVELS`, `GLOBAL_SPRITE_NAMES`, `SPRITE_PALETTE_NAMES`, `ACTION2_FEATURE_PARENTS`, `FEATURE_ABBREVIATIONS` | production |
| `generator/callback_results.py` | Callback return-code constants | `CALLBACK_RESULT_CODES`, `callback_return_constant()`, `apply_callback_return_codes()` — numeric->named constant mapping | production |
| `generator/bitmask.py` | Bitmask formatting | `_format_bitmask()`, `_decode_random_sounds()` | production |
| `generator/global_variables.py` | Global var resolution | `resolve_global_var()` — maps var id/start/mask to NML global names (current_month, climate, etc.) | production |
| `generator/comments.py` | Comment + stub helpers | `generate_comment()`, `generate_stub()`, `_feature()`, `_mark_generator_comments()` (converts `//` to `///`) | production |
| `generator/ast_helpers.py` | AST helpers | `_ast_integer()`, `_integer_expression()`, `_expression_value()`, `_parse_var_spec()`, `_decode_action2_parameter()`, `_split_expression_arguments()`, `_known_expression_bitmask()`, etc. | production |
| `generator/variable_sizes.py` | Variable size overrides | `SizeOverrideSet`, `parse_size_overrides()`, `build_action2_tables()`, `resolve_size_override_set()` | production |

### 1.2 Test files (`grf2nml/tests/`)

All are `unittest`-style modules under `pytest`. One module per generator area:

| Test file | Covers |
|-----------|--------|
| `test_action3.py` | Action3 graphics/callback generation |
| `test_callback_return_codes.py` | Numeric->named return code replacement |
| `test_callback_return_flags.py` | Production callback bit 7/8 flag splitting |
| `test_cargotable.py` | CargoTable parse/load/format |
| `test_converter.py` | End-to-end `convert()` |
| `test_defines.py` | Define -> item/property (incl. industry tiles, cargo acceptance) |
| `test_expressions.py` | Switch expression formatting |
| `test_ground_sprites.py` | Ground sprite references |
| `test_logging.py` | Logging setup |
| `test_object_naming.py` | Callback-qualified object renaming |
| `test_production_callbacks.py` | IndustryProductionCallback (versions 0/1/2) |
| `test_random_switches.py` | RandomSwitch generation |
| `test_size_overrides.py` | Variable size override config |
| `test_sprites.py` | Action1 spritesets, sprite layouts, ReplaceOldSprites |
| `test_stubs.py` | Unsupported-kind stubs |
| `test_switch_store_condition_formatting.py` | Store-condition switch expression |
| `test_switches.py` | Switch generation, comparison optimization |
| `test_variables.py` | Var resolution, VA2/Action2 mapping |

Test samples live in `grf2nml/tests/samples/`: `minimal_input.py`, `minimal_no_cargotable_expected.nml`, `cargotable_input.py`, `cargotable_table.txt`, `bad_cargotable.txt`.

Tests verify the **actual generated NML string** (exact output matching), not just fragments.

---

## 2. Architecture and data flow

### 2.1 Input format

Input is a Python source file produced by a GRF decompiler (recommended: the `PaSaSaP/grf-py` fork). Each top-level statement is a call like `Define(...)`, `Action3(...)`, `Switch(...)`, `Action1(...)`, `Comment(...)`, `ReplaceOldSprites(...)`, `IndustryProductionCallback(...)`, `FileSprite(...)`, `ImageFile(...)`, or an assignment `name = Switch(...)`.

Unsupported top-level calls are still yielded as Nodes (with their real `kind`) so the generator can emit a stub.

### 2.2 Pipeline (in `converter.convert()`)

```
input .py/.txt file
    │
    ▼
parser.parse_file()                          # ast.parse -> iterate top-level stmts -> yield Node(kind, name, call, line, source)
    │
    ▼
collect Action3 callback contexts            # generator.action3._collect_switch_callback_contexts / _collect_switch_callback_names
collect object callback names                # _collect_object_callback_names / _build_object_new_names
build Action2 maps                           # generator.references.build_action2_maps() -> (nodes_by_name, action2_by_ref_id)
    │
    ▼
for each Node (in order):                    # converter.convert() loop
    generate_node(node, all_nodes, …)        # generator.core.generate_node() dispatches by kind
        ├─ Comment        -> generate_comment()
        ├─ Define         -> generate_define()                 (item/property)
        ├─ Action3        -> generate_action3()                (graphics/callbacks)
        ├─ Switch         -> generate_switch()
        ├─ RandomSwitch   -> generate_random_switch()
        ├─ Action1        -> generate_action1()                (spriteset)
        ├─ Basic/Extended/SpriteLayout -> generate_sprite_layout()
        ├─ ReplaceOldSprites -> generate_replace_old_sprites()
        ├─ FileSprite/ImageFile -> "" (skipped, used as helpers)
        ├─ IndustryProductionCallback -> generate_industry_production_callback()
        └─ else           -> generate_stub()
    │
    ▼
chunks joined with header
    │
    ▼
write output.nml (UTF-8, header + "\n".join(chunks) + "\n")
```

### 2.3 Key data structures

- `Node` (`parser.py:12`): `kind` (str), `name` (str|None), `call` (ast.Call), `line` (int), `source` (str).
- `SUPPORTED_KINDS` (`parser.py:20`): Comment, Define, Action1, Action3, BasicSpriteLayout, ExtendedSpriteLayout, Switch, RandomSwitch, IndustryProductionCallback, ReplaceOldSprites, ModifySprites, FileSprite, ImageFile.
- `build_action2_maps()` returns `(nodes_by_name: dict[str, Node], action2_by_ref_id: dict[int, list[str]])`.
- `declare_items: set[tuple[str, str]]` tracks `(feature, item_id)` already declared to avoid duplicate `item(...)` headers.

### 2.4 Error handling

- `ParseError` raised by `parser.parse_file()` on invalid syntax; propagated to CLI which logs and exits non-zero.
- `CargoTableError` / `SizeOverrideError` raised for bad cargotable/size-config files; logged and exit non-zero.
- Unsupported constructs produce `/// TODO: …` comment lines in the output rather than crashing. `generate_stub()` emits a TODO with node kind/line/reason.
- Unknown property names -> `// TODO: Unsupported property …`.
- Unknown callback IDs / unresolved Action2 refs -> `// TODO: …`.
- Missing/default-less switches -> `// TODO: Switch has no default value`.

### 2.5 Mermaid diagram

```mermaid
flowchart TD
    A[input .py/.txt decompiler output] --> B[parser.parse_file()]
    B --> C[Node stream: kind/name/call/line/source]
    C --> D[converter.convert()]
    D --> E[collect Action3 callback contexts]
    D --> F[build_action2_maps: nodes_by_name, action2_by_ref_id]
    E & F --> G[loop: generate_node() per Node]
    G --> H[Comment|Define|Action3|Switch|RandomSwitch|Action1|SpriteLayout|ReplaceOldSprites|IndustryProductionCallback|stub]
    H --> I[NML chunk string]
    I --> J[join chunks + header]
    J --> K[output.nml UTF-8]
```

---

## 3. Mapowania GRF → NML (implemented)

The table below reflects the **actual** implementation. "Partially" means only a subset of variants/values is handled; the rest emit TODO.

| GRF/NFO construct | Generator module | NML construct | Status / notes |
|-------------------|------------------|---------------|----------------|
| Action0 Define (feature, id, props) | `generator/defines.py` `generate_define()` | `item(FEAT_*, name, id) { property { … } }` | Implemented for industry/industry-tile/generic. Cargo-specific props handled via `CARGO_ACCEPTANCE_PROPERTIES`. |
| Action0 industry production_cargo / acceptance_cargo | `defines.py` `_industry_cargo_types()` | `cargo_types: [ produce_cargo(CARGO_0xXX, rate), accept_cargo(CARGO_0xXX, …) ]` | Implemented (numeric IDs; cargotable can replace). |
| Action0 industry special_flags / cb_flags / extra_cb_flags | `defines.py` `_format_bitmask()` | `spec_flags: bitmask(...)`, comment lines | Implemented with named flags + TODO for unmapped bits. |
| Action0 industry life_type (production_flags) | `defines.py` | `life_type: IND_LIFE_TYPE_*` | Implemented for 0/1/2/4. |
| Action0 industry tile layouts | `defines.py` `_format_industry_layouts()` | `tilelayout name { x, y: tile; }` + `layouts: [...]` | Implemented for OldTile/NewTile/Clear. |
| Action0 industry tile accepted_cargos / tile_acceptance_list | `defines.py` | `accepted_cargos: [[CARGO_0xXX, amount], …]` | Implemented (numeric IDs). |
| Action0 industry tile cb_flags / anim_info | `defines.py` | `animation_info`, comment | Partially implemented. |
| Action0 industry_tile substitute / override | `defines.py` | `substitute:`, `override:` | Implemented. |
| Action0 generic property map (substitute_type, land_shape_flags, anim_speed, cb25_triggers, flags) | `defines.py` via `DEFINE_PROPERTY_MAP` | `substitute`, `land_shape_flags`, `animation_speed`, `animation_triggers`, `special_flags` | One-to-one only; unknown props -> TODO. |
| Action1 (set_count, sprite_count, first_set, FileSprite helpers) | `generator/sprites.py` `generate_action1()` | `spriteset(name, default_file) { [x,y,w,h,xofs,yofs,flags,file,mask] }` | Implemented for 8bpp ZOOM_NORMAL only; others -> TODO. |
| SpriteRef (id, is_global, pal, use_recolour, always_transparent, no_transparent) | `sprites.py` `_sprite_ref_output()` | sprite name or `GROUNDSPRITE_*` + `recolour_mode`/`palette`/`always_draw` | Implemented; non-global refs resolved to preceding Action1 spriteset. |
| Basic/Extended SpriteLayout (ground, building/buildings) | `sprites.py` `generate_sprite_layout()` | `spritelayout name { ground {…} building {…} }` | Implemented; offset/extent only for building; pixel_offset only for childsprite. |
| ReplaceOldSprites / ModifySprites (offset==3) | `sprites.py` `generate_replace_old_sprites()` + `converter._modify_sprites_replace_pair()` | `replace name(first_sprite, file) { … }` / `alternative_sprites(name, zoom, depth, file) { … }` | Implemented for normal 8bpp base sets; alternative zoom/depth groups attached. |
| Action2 Switch (feature, scope, code, ranges, default) | `generator/switches.py` `generate_switch()` | `switch(FEAT_*, SCOPE, name, expr) { key: return; … }` | Implemented; comparison-switch optimization; var->64 industry rewrite; pct scaling. |
| Action2 Ref(target) | `references.py` `resolve_action2_name()` | switch/random_switch name | Resolved by name or unique ref_id; ambiguous refs -> TODO. |
| RandomSwitch | `generator/random_switches.py` | `random_switch(FEAT_*, SCOPE, name[, bitmask(TRIGGER_*, 0xXX)]) { 1: return; }` | Implemented (groups only, prob "1"). |
| IndustryProductionCallback (version 0/1/2) | `defines.py` `generate_industry_production_callback()` | `produce(name, [consume], [produce], run_again)` | Implemented; version 2 uses cargo/register pairs. |
| Action3 (feature, ids, default/maps/wagon_override) | `generator/action3.py` `generate_action3()` | `item(FEAT_*, name, id) { graphics { callback: target; default: target } }` | Implemented via Action2 dispatcher (callback ranges). Maps/wagon_override -> TODO. |
| Action3 callback return codes | `generator/callback_results.py` | named constants (e.g. `CB_RESULT_LOCATION_ALLOW`) | Implemented when all associated callbacks agree; production bit 7/8 split. |
| Var() / var[] expressions | `generator/variables.py`, `expressions.py` | NML variable name or `var[0xXX, shift=, and=]` / `getbits(name, rel, width)` | Implemented via VA2 + Action2 tables from `external_doc/`. |
| Persistent storage (var 0x7C), temp storage (0x7D), GRF param (0x7F) | `variables.py` | `LOAD_PERM(0xXX)`, `LOAD_TEMP(0xXX)`, `param[0xXX]` | Implemented when register/shift/mask are constants. |
| Global constants (CLIMATE_*, GROUNDSPRITE_*, SOUND_*, etc.) | `loader.py` loads `global_constants.py` | named constant when unambiguous per context | Implemented via `CONSTANT_CONTEXT_PREFIXES` / `_global_constant_name()`. |
| Cargo labels | `cargotable.py` + `--cargotable` CLI flag | `CARGO_0xXX` replaced by label (quoted or identifier) | Optional; numeric IDs kept when no table. |
| Variable size overrides | `variable_sizes.py` + `--size-config` | `name = size` overlay on Action2 tables | Optional; originals never mutated. |

### 3.2 Name / ID mapping mechanisms

- **Feature names**: `FEATURE_NAMES` (`generator/constants.py:8`) maps source feature strings (`TRAIN`, `INDUSTRY`, `CARGO`, …) to `FEAT_*` NML identifiers. `ACTION3_FEATURE_NAMES` maps numeric Action3 feature IDs to `FEAT_*`.
- **Item naming**: generic `Define` -> `item_{id}`; industry tiles -> `industry_tile_{id}`; industries -> `industry_{id}`.
- **Switch naming**: `switch_{feature.lower()}_{line}` unless renamed by `_build_object_new_names()` (callback-qualified `cb_{cb}_{type}_{abbrev}_{name}`).
- **SpriteSet naming**: derived from FileSprite filename stem (`{stem}_sprites`).
- **SpriteLayout naming**: node name or `sprite_layout_{ref_id|line}`.
- **Duplicate declaration guard**: `declare_items` set prevents re-emitting `item(..., id)` header for the same `(feature, id)`; subsequent references use the two-arg form `item(feature, name)`.

### 3.3 Callback mapping

- `ACTION3_CALLBACK_NAMES` / `INDUSTRY_CALLBACK_NAMES` (loaded from `external_doc/action3_callbacks.py` by `loader._load_action3_callback_names()`) map `(feature, callback_id)` -> NML callback name.
- `_collect_switch_callback_names()` walks Action3 dispatcher ranges and propagates callback names through referenced Action2 switches (cycle-safe).
- `_collect_object_callback_names()` extends this to sprite layouts referenced by switch code/ranges/default.
- `_build_object_new_names()` renames objects with exactly one unambiguous callback context.

### 3.4 Var / constant mapping sources

All three table files in `external_doc/` are loaded at import time by `generator/loader.py` (AST parse, no execution):

- `va2vars.py` (from **grf-py**) — VA2 variable tables: `NML_VA2_GLOBALVARS` + per-feature `NML_VA2_*` tables (`var`/`start`/`size`/`param_function`/`value_function`).
- `action2var_variables.py` (from **NML**) — Action2 variable tables: `varact2_globalvars` + per-feature `varact2vars_*` and `60x` variants.
- `global_constants.py` (from **NML**) — `constant_numbers` dict of name->int (with string aliases resolved at load).

The generator prefers Action2 table entries over VA2 entries; VA2 entries produce `/* based on VA2 variable … */` comments.

### 3.5 What is NOT mapped (no mechanism exists)

- Cargo-specific Action3 maps (`maps` kwarg) -> TODO.
- Action3 `wagon_override` -> TODO.
- Action2 `groups` (beyond ref resolution) in switches.
- Action5 coast sprites, Action8/9/10/11/12/13/14, ActionB-F.
- Most Action0 features beyond industry/industry-tile/generic defines (trains, road vehicles, stations, houses, objects, airports, etc. produce stubs).
- Callback results for bitmask/flag/cost returns, booleans, strings, cargo IDs, palettes (beyond the documented set in `callback_results.py`).

---

## 4. Assumptions and limitations

### 4.1 Existing (implemented) functionality

- Input: single Python file from a GRF decompiler; top-level `Define`/`Action1`/`Action3`/`Switch`/`RandomSwitch`/`ReplaceOldSprites`/`Comment`/`IndustryProductionCallback`/`FileSprite`/`ImageFile` calls.
- Output: partial NML (`item`/`property`/`spriteset`/`spritelayout`/`switch`/`random_switch`/`replace`/`alternative_sprites`/`produce`/`graphics`).
- Industry and industry-tile defines are the most complete feature area.
- Switches support comparison optimization, var->64 industry rewrite, percentage scaling (transported_last_month_pct), and contextual constant replacement.
- Cargo labels and variable sizes are optional CLI overlays; omitting them preserves byte-for-byte prior output.

### 4.2 Partially supported

- Cargo acceptance in defines (`tile_acceptance_*`, `accepted_cargos`) — numeric IDs only unless cargotable provided.
- Industry `cargo_types` — `produce_cargo`/`accept_cargo` with numeric IDs.
- Bitmask properties — named flags + `0xHH` remainder; unmapped bits get TODO.
- ReplaceOldSprites alternative zoom/depth — requires complete 8bpp base set.

### 4.3 Known limitations

- Not a complete 1:1 GRF->NML converter (stated in README). Many Action0 features and most Action2 constructs produce stubs/TODO.
- Numeric cargo IDs (`CARGO_0xXX`) used by default; cargotable replacement is optional and warn-on-missing.
- `BITMASK_PROPERTIES` (`land_shape_flags`, `cb25_triggers`, `flags`) is treated as integer-bitmask only in `DEFINE_PROPERTY_MAP` context; it does not affect other feature areas.
- `NEW_CARGO_SPRITE` (0xFFFF) is recognized as a global constant but no cargo-specific sprite logic exists.
- Unsupported constructs emit `/// TODO:` / `// TODO:` lines and continue; they do not fail conversion.

### 4.4 Potential problems needing analysis

- `constants.py` and `generator.py` both define overlapping constant tables (`FEATURE_NAMES`, `DEFINE_PROPERTY_MAP`, `BITMASK_PROPERTIES`, `INDUSTRY_*` maps). `generator/__init__.py` imports from `.constants`, but `generator.py` module-level copies also exist — risk of divergence.
- Cargo class flags / cargo callbacks (`CARGO_CB_PROFIT`, `CARGO_CB_STATION_RATING`) are defined in `global_constants.py` but not used by the generator.
- No validation that generated NML compiles with the NML compiler; output must be manually reviewed.

---

## 5. Dokumentacja zewnętrzna — `external_doc/`

`external_doc/` is **read-only reference material** (untracked, has its own nested `.git`). Never modify it. It is loaded at runtime by `generator/loader.py`.

### 5.1 Source reference files (loaded by the generator)

| File | Origin | Role |
|------|--------|------|
| `external_doc/va2vars.py` | grf-py | VA2 variable tables (`var`/`start`/`size`/`param_function`). Loaded into `VA2_VARIABLE_TABLES`. Used by `variables.py` for var name resolution. |
| `external_doc/action2var_variables.py` | NML | Action2 variable tables (`varact2vars_*`, `60x` variants). Loaded into `ACTION2_VARIABLE_TABLES`. Primary source for NML variable names. |
| `external_doc/global_constants.py` | NML | `constant_numbers` name->int table. Loaded into `GLOBAL_CONSTANT_NUMBERS` / `GLOBAL_CONSTANT_NUMERIC_NAMES`. Used for contextual constant replacement (ground sprites, palettes, sounds, climates, etc.). |
| `external_doc/action3_callbacks.py` | NML | Callback name->number mapping per feature ID. Loaded into `ACTION3_CALLBACK_NAMES` / `INDUSTRY_CALLBACK_NAMES`. Used by `action3.py` and `callback_results.py`. |

### 5.2 Spec text files (`external_doc/GRFSpecs/`)

~477 `.txt` files documenting GRF actions (Action0–ActionF, ActionA), callbacks, default properties, cargo types, industry/vehicle/house/station specs, NML blocks, sprite/layout syntax, constants, and text IDs. Key files for the generator:

- `Action0__Cargos.txt`, `Action0__Industries.txt`, `Action0__Industry Tiles.txt` — Action0 property semantics.
- `Action3.txt` — Action3 graphics/callback binding.
- `Action1.txt`, `Action2__Sprite Layout.txt`, `Action2__Single Set.txt`, `ActionA.txt` — sprite/layout/replacement semantics.
- `Callbacks.txt` + individual `Callback_ *.txt` — callback numbers and return codes.
- `NML_Cargos.txt`, `NML_Item.txt`, `NML_Spriteset.txt`, `NML_Spritelayout.txt`, `NML_Switch.txt`, `NML_Produce.txt` — NML target syntax.
- `CargoDefaultProps.txt`, `IndustryDefaultProps.txt`, `IndustryTileDefaultProps.txt` — default property values.

**Rule:** Before implementing or changing any NewGRF/NFO/NML behavior, check `external_doc/GRFSpecs/` and the four source tables above instead of guessing semantics.

### 5.3 Which material to consult per area

| Generator area | Primary external_doc references |
|----------------|---------------------------------|
| Variable resolution (`variables.py`) | `va2vars.py`, `action2var_variables.py` |
| Constant replacement (`expressions.py`, `constants.py`) | `global_constants.py` |
| Action3 callbacks (`action3.py`, `callback_results.py`) | `action3_callbacks.py`, `Callbacks.txt`, `GRFSpecs/Callback_*.txt` |
| Industry defines (`defines.py`) | `Action0__Industries.txt`, `Action0__Industry Tiles.txt`, `CargoDefaultProps.txt`, `IndustryDefaultProps.txt` |
| Sprites/layouts (`sprites.py`) | `Action1.txt`, `Action2__Sprite Layout.txt`, `ActionA.txt`, `NML_Spriteset.txt`, `NML_Spritelayout.txt` |
| Switches (`switches.py`) | `Action2.txt`, `NML_Switch.txt` |

---

## 6. Testy

### 6.1 Organization

All tests live under `grf2nml/tests/`, one module per generator area (see table in section 1.2). Test samples live in `grf2nml/tests/samples/`.

### 6.2 How to run

PowerShell (terminal):

```powershell
# full suite
python -m pytest grf2nml/tests/ -q

# single test file
python -m pytest grf2nml/tests/test_defines.py -q

# single test
python -m pytest grf2nml/tests/test_defines.py::GenerateIndustryTileDefineTests::test_parses_symbolic_properties_and_keeps_todo_in_place -q
```

### 6.3 Coverage reality

- 348 tests, 1047 subtests pass (as of this writing).
- Tests assert **exact generated NML strings** (including TODO comment placement and ordering), so they verify real generator output, not just fragments.
- Coverage is strongest for: defines (industry/industry-tile), switches, callbacks return codes, sprites (Action1/layouts/ReplaceOldSprites), cargotable, size overrides.
- Weak or absent coverage for: Action3 cargo-specific paths, most Action0 feature defines, end-to-end NML compilation, round-trip fidelity.
- Do not claim an area is "well covered" without checking its test file.

### 6.4 Test-writing rules

- Tests live next to the module they cover (`test_<module>.py`).
- Assert exact output strings; use `subTest` for parameterized cases.
- Add samples to `grf2nml/tests/samples/` when testing `convert()` end-to-end.
- Do not remove or weaken existing tests.

---

## 7. Konwencje i środowisko pracy

- **OS:** Windows; terminal: PowerShell 5.1.
- **Python:** 3.14.2; pytest run globally; package not installed — tests rely on `sys.path` (root added by `main.py` and pytest rootdir).
- **Line endings:** All text files must use **LF (`\n`)**, never CRLF. Enforce on every edit.
- **Encoding:** UTF-8 (files with BOM accepted on input for cargotable via `utf-8-sig`).
- **Comments in code:** English only.
- **Docstrings/comments in modules:** Polish is used in many module docstrings; code identifiers and comments are mixed. New code should use English comments.
- **NewGRF/NFO/NML documentation:** `external_doc/` (read-only).

### 7.2 Running the project

```powershell
python main.py input.py -o output.nml
python main.py input.py -o output.nml --cargotable cargotable.txt --size-config sizes.txt
python -m grf2nml.main input.py -o output.nml   # from repo root
```

CLI flags: `input` (positional), `-o/--output` (default `output.nml`), `--cargotable`/`--cargo-table`, `--size-config`/`--variable-size-config`, `--log-file`, `--log-level` (DEBUG|INFO|WARNING|ERROR).

### 7.3 Quality checks

```powershell
python -m pytest grf2nml/tests/ -q          # tests
python -m compileall grf2nml                # syntax compile
git diff --check                            # whitespace / no tabs
# verify LF: no CRLF in tracked text files
```

No lint/typecheck tooling is configured in the repo (`.gitignore` only ignores `__pycache__`).

---

## 8. Guidelines for Future AI Agents

1. **Read `PROJECT_GUIDE.md` before making changes.** If the architecture or mappings have changed, update this document accordingly.
2. **Verify the current implementation.** Do not assume the documentation is up to date. The code in `grf2nml/` is the source of truth.
3. **For NewGRF/NFO/NML-related topics, consult `external_doc/` first** (GRFSpecs and the four source-code reference files). Do not guess semantics.
4. **Do not create a new mechanism if a similar one already exists.** For example: bitmask formatting in `bitmask.py`, variable resolution in `variables.py`, and reference resolution in `references.py`.
5. **Avoid unrelated refactoring.** Change only what is required by the task.
6. **Never weaken or remove tests.** Add tests for new behavior. Tests should assert the exact generated NML output.
7. **Verify the generated NML**, not just the unit test results. Run `convert()` on representative input and inspect the generated output.
8. **Do not present planned functionality as implemented.** Describe only what is actually supported by the code.
9. **Update `PROJECT_GUIDE.md` after significant changes** if the architecture, data flow, mappings, or assumptions have changed.

## 9. Git Workflow Rules

1. **Protected branch `copilot-generated`:**
   - Do not make any changes on this branch.
   - Do not commit, merge, rebase, reset, or perform any other operation that modifies its history or contents.
   - Treat this branch as the reference point and the base for creating your own branches.

2. **Agent-owned branches:**
   - You may create as many branches as needed, provided their names start with `agent_`.
   - Create each new branch directly from the current `copilot-generated` branch, unless the user explicitly specifies a different base.
   - Do not overwrite or delete existing `agent_*` branches. If you need a fresh approach, create another branch.
   - Perform all changes exclusively on your own `agent_*` branches.

3. **Commits:**
   - You may create commits on your own `agent_*` branches without asking for permission.
   - Prefer committing logical, completed stages of work rather than creating one large commit at the very end.
   - Before each commit, check `git status`, `git diff`, and `git diff --check`.
   - Use clear commit messages that describe the scope of the changes.
   - Never commit secrets, temporary files, or unrelated changes.

4. **Safety and history preservation:**
   - Do not push unless explicitly requested by the user.
   - Do not merge or rebase your branches into `copilot-generated`.
   - Do not delete existing branches or commits.
   - Never reset or overwrite someone else's changes.
   - Before starting work, check the current branch, `git status`, and any existing working-tree changes.
   - If you encounter uncommitted changes whose origin is unclear, do not overwrite or discard them.

5. **Reporting:**
   - At the end of the task, report the branch used, the commits created, and a brief description of each commit.
   - List the modified files and report the results of tests and other verification steps.
   - Do not merge your changes into any other branch. The decision to integrate your work belongs exclusively to the user.

