# PROJECT_GUIDE.md

Technical map of the `grf2nml-starter` project for AI agents.

This document describes the actual, implemented state of the converter — not planned or desired behavior. If you plan to modify code, read this first, then verify against the current source.

---

## 1. Project inventory

### Repository layout (root)

```
grf2nml_starter/                 # repository root / working directory
├── main.py                      # CLI entry point; adds root to sys.path, calls grf2nml.main.main
├── README.md                    # user-facing project overview, install/run, license
├── LICENSE.md
├── .gitignore                   # only __pycache__
├── scripts/                     # one-off helper scripts (not part of the converter)
│   ├── grftolng.py
│   ├── image_convert_old_to_default_palette.py
│   └── file_cut_lines_from_to.py
├── .kilo/                       # Kilo agent-manager runtime (run-script.ps1 only)
│   └── run-script.ps1
├── external_doc/                # read-only reference docs + source tables (not used at runtime)
│   ├── GRFSpecs/                # ~477 GRF/NML spec text files (actions, callbacks, constants, defaults)
│   ├── global_constants.py      # NML constant_numbers table (source: NML project)
│   ├── action2var_variables.py  # Action2 variable tables (source: NML project)
│   ├── va2vars.py               # VA2 variable tables (source: grf-py project)
│   ├── action3_callbacks.py     # Action3 callback name->number mapping (source: NML project)
│   └── .git/                    # nested git repo for external_doc (do not touch)
└── grf2nml/                     # Python package (the converter)
    ├── __init__.py              # one-line docstring
    ├── label_tables.py          # Shared LabelTable protocol, RailtypeTable, ConversionTables
├── main.py                  # argparse CLI (input, -o, --cargotable, --railtyable-table, --size-config, --log-file, --log-level)
    ├── converter.py             # convert(): parse -> collect callback contexts -> generate per node -> write NML
    ├── parser.py                # Node dataclass, parse_file(), SUPPORTED_KINDS, get_arguments/get_positional
    ├── project_logging.py       # logging + Progress helper
    ├── cargotable.py            # CargoTable: parse/load/format cargo labels from cargotable files
    ├── generator.py             # package __init__ re-export surface + FEATURE_NAMES / ACTION3_FEATURE_NAMES /
    │                              big block of shared constants/tables (also duplicated in generator/constants.py)
    ├── generator/               # NML generation modules (see 1.2)
    │   ├── data/                # vendored reference tables (AST-parsed, not executed)
    └── tests/                   # pytest test suite + samples/
```

### 1.1 Production code files (`grf2nml/`)

| File | Purpose | Main responsibility | Type |
|------|---------|---------------------|------|
| `main.py` | CLI entry | argparse, dispatches to `convert()` | production |
| `converter.py` | Conversion orchestration | `convert(input, output, …)`; stages: parse, collect Action3 callback contexts, build Action2 maps, generate per node, write header + chunks | production |
| `split_context.py` | Split model/context | `SplitElement` dependencies/owners and `SplitContext` generation inputs, source-line option, and reusable chunks | production |
| `split_engine.py` | Split assembly | Builds elements and transitive dependencies, propagates owner sets, classifies files, reuses generated chunks, and emits per-file output | production |
| `split.py` | Split facade | Re-exports the split context and engine API | production |
| `parser.py` | GRF decompiler-output parser | `Node` dataclass (kind/name/call/line/source), `parse_file()` yields Nodes for `SUPPORTED_KINDS`; `get_arguments()`, `get_positional()` | production |
| `project_logging.py` | Logging + progress | `setup_logging()`, `get_logger()`, `Progress` (single-line terminal progress) | production |
| `label_tables.py` | Shared label-table abstraction | `LabelTable`, `RailtypeTable`, `ConversionTables`, `coerce_conversion_tables()` | production |
| `cargotable.py` | Cargo label table | `CargoTable`, `parse_cargotable()`, `load_cargotable()`, `resolve_cargo_label()` | production |
| `generator/__init__.py` | Re-export surface | Re-exports all public names from generator sub-modules | production |
| `generator/constants.py` | Static mapping data | `FEATURE_NAMES`, `ACTION3_FEATURE_NAMES`, `DEFINE_PROPERTY_MAP`, `INDUSTRY_*_MAP/FLAGS`, `BITMASK_PROPERTIES`, `CARGO_ACCEPTANCE_PROPERTIES`, `CONSTANT_CONTEXT_PREFIXES`, `VARIABLE_CONSTANT_CONTEXTS`, `SOURCE_ZOOM_LEVELS`, `GLOBAL_SPRITE_NAMES`, `SPRITE_PALETTE_NAMES`, `ACTION2_FEATURE_PARENTS`, `FEATURE_ABBREVIATIONS`, `CARGO_ID_CALLBACK_EXTRACTIONS` | production |
| `generator/core.py` | Node dispatch | `generate_node()` — routes each `Node.kind` to the right generator | production |
| `generator/defines.py` | Define -> item/property | `generate_define()`, `_generate_industry_define()`, `generate_industry_production_callback()`, cargo/type decoding helpers | production |
| `generator/action3.py` | Action3 -> graphics/callbacks | `generate_action3()`, `_action3_target()`, `_action3_dispatcher()`, callback-context collection (`_collect_switch_callback_contexts`, `_collect_switch_callback_names`, `_collect_object_callback_names`, `_build_object_new_names`) | production |
| `generator/switches.py` | Switch -> NML switch | `generate_switch()`, comparison-switch optimization, var->64 rewrite, percentage scaling | production |
| `generator/switch_modify_sprites.py` | ModifySprites -> Switch/RandomSwitch mapping | shared validation/application with separate Switch code (offset 6, sizes 1-4/0x81-0x84) and result (11/21/31) plus RandomSwitch (7/9/11) layouts; size 2 replace and 0x82 add; TODO notes for rejected entries | production |
| `generator/random_switches.py` | RandomSwitch -> NML random_switch | `generate_random_switch()` | production |
| `generator/sprites.py` | Sprites/layouts/ActionA facade | Re-exports `generate_action1()`, `generate_generic_sprite_layout()`, `generate_replace_old_sprites()`, `generate_sprite_layout()`, `FileSpriteInfo` from `sprite_action1.py`, `sprite_groups.py`, `sprite_files.py`, `sprite_layout.py`; preserves `from .sprites import ...` paths | production |
| `generator/sprite_action1.py` | Action1 spritesets | `generate_action1()`, `parse_action1_set_ids()`, `_Action1Entry`, `_action1_counts`, vehicle Action1 set splitting/index building | production |
| `generator/sprite_groups.py` | GenericSpriteLayout vehicle spritegroups | `generate_generic_sprite_layout()` resolves ent1/ent2 Action1 set IDs to per-set spritesets and emits loaded/loading fields; split reuses the same set-ID parser/index | production |
| `generator/sprite_files.py` | FileSprite / ReplaceOldSprites | `generate_replace_old_sprites()`, `FileSpriteInfo`, `_file_sprite_info`, `_image_file_paths`, `_render_file_sprite`, `_sprite_helpers` | production |
| `generator/variables.py` | Var spec -> NML var/getbits | `_format_var_inner()`, `_format_var_expression()`, VA2/Action2 table lookup, persistent/temp/parameter storage reads | production |
| `generator/expressions.py` | Expression formatting facade | `format_switch_expression_ast()`, shared context and AST helpers | production |
| `generator/references.py` | Action2 reference resolution | `build_action2_maps()`, `resolve_action2_name()`, `is_action2_node()` | production |
| `generator/loader.py` | Vendored table loading | Loads `global_constants.py`, `action2_variables.py`, `va2_variables.py`, `action3_callbacks.py` from `grf2nml/generator/data/` via AST (no execution) | production |
| `generator/callback_results.py` | Callback return-code constants | `CALLBACK_RESULT_CODES`, `callback_return_constant()`, `apply_callback_return_codes()` — numeric->named constant mapping | production |
| `generator/bitmask.py` | Bitmask formatting | `_format_bitmask()`, `_decode_random_sounds()` | production |
| `generator/global_variables.py` | Global var resolution | `resolve_global_var()` — maps var id/start/mask to NML global names (current_month, climate, etc.) | production |
| `generator/comments.py` | Comment + stub helpers | `generate_comment()`, `generate_stub()`, `_feature()`, `_mark_generator_comments()` (converts `//` to `///`) | production |
| `generator/ast_helpers.py` | AST helpers | `_ast_integer()`, `_integer_expression()`, `_expression_value()`, `_parse_var_spec()`, `_decode_action2_parameter()`, `_split_expression_arguments()`, `_known_expression_bitmask()`, etc. | production |
| `generator/variable_sizes.py` | Variable size overrides | `SizeOverrideSet`, `parse_size_overrides()`, `build_action2_tables()`, `resolve_size_override_set()` | production |
| `callback_graph.py` | Action3 callback graph analysis | callback-context collection, name resolution and dispatcher analysis moved out of converter.py; re-exported | production |
| `generator/action3_analysis.py` | Action3 analysis/naming | analysis/naming helpers moved out of action3.py; re-exported | production |
| `generator/expressions_internal.py` | Expression formatting internals | leaf helpers moved out of expressions.py; re-exported | production |
| `generator/defines_compute.py` | Compute-parameter (GRM) generation | compute-parameter helpers + `generate_compute_parameters()` moved out of defines.py; re-exported | production |
| `generator/sprite_layout.py` | Sprite layouts | `generate_sprite_layout()`, `generate_spriteset_for_layout()`, `_render_layout_part()`, `_render_coordinate_fields()`, ExtendedSpriteLayout offset calculation | production |
| `generator/define_core.py` | Define core | `generate_define()` core: cargo acceptance, tile acceptance entries | production |
| `generator/expression_context.py` | Expression context | `_constant_context_for_expression()`, `_context_from_target()`, `_context_from_var_spec()` | production |
| `generator/house_define.py` | House defines | `_format_house_accepted_cargo_lines()`, house property formatting | production |
| `generator/industry_define.py` | Industry defines | Industry-specific define property blocks | production |
| `generator/cargo_define.py` | Cargo define helpers | `_format_cargo_id()`, cargo label formatting | production |
| `generator/production_callback.py` | Production callbacks | `generate_industry_production_callback()` versions 0/1/2 | production |
| `generator/action79.py` | Action 7/9 | `build_label_sprite_map()`, `build_sprite_index()`, `sorted_sprite_numbers()`, `generate_if_action()`, `generate_label_action()` | production |
| `generator/error_messages.py` | Error messages | `generate_error_message()` | production |
| `generator/expression_format.py` | Switch AST formatting | `format_switch_expression_ast()`, contextual constants, AST store predicates | production |
| `generator/expression_stores.py` | Expression lookup tables | Contextual constants, variable index, and cargo-token pattern | production |
| `generator/switch_code.py` | Switch.code AST boundary | Parse/normalize/cache `ast.Module` for Switch.code, expose effective expression AST via `switch_code_expression_ast`, and retain original text | production |
| `generator/switch_stores.py` | AST store extraction | `build_switch_expression_from_ast()` builds ordered STORE/LOAD expression AST and returns source/var-replacement sidecars; the module exposes no text adapters | production |
| `generator/switch_expression_ast.py` | Switch expression AST transforms | Normalizes recognized pseudo-syntax and applies variable/contextual-symbol rewrites to copied Switch ASTs | production |
| `generator/switch_expression_serializer.py` | Switch expression serialization | Explicit AST-to-NML mappings with operator precedence, source-literal preservation, and typed unsupported-node errors; no `ast.unparse` fallback | production |
| `generator/item_blocks.py` | Generated item block normalization | Removes empty/comment-only `property` and `graphics` blocks, replaces globally empty item declarations with NOTICE comments, and preserves comments | production |
| `generator/inputs.py` | Input handling | Input parsing and normalization | production |
| `generator/node_context.py` | Node context | Node context tracking | production |

### 1.2 Test files (`grf2nml/tests/`)

All are `unittest`-style modules under `pytest`. One module per generator area:

| Test file | Covers |
|-----------|--------|
| `test_action3.py` | Action3 graphics/callback generation |
| `test_callback_return_codes.py` | Numeric->named return code replacement |
| `test_callback_return_flags.py` | Production callback bit 7/8 flag splitting |
| `test_cargotable.py` | CargoTable parse/load/format |
| `test_converter.py` | End-to-end `convert()` |
| `test_split.py` | `--split` output chunking, ModifySprites/PaletteRemap consumed-node suppression and chunk reuse, split line numbers, transitive TRAIN groups, spritegroup-to-spriteset dependencies, sequential instruction placement, and manifest; standard output byte-identical without `--split` |
| `test_empty_item_blocks.py` | Public `convert()` coverage for empty item properties/graphics, preserved NOTICEs, TRAIN `disable_item`, and split output |
| `test_defines.py` | Define -> item/property (incl. industry tiles, cargo acceptance) |
| `test_expressions.py` | Switch expression formatting |
| `test_action1_generic_layout.py` | Vehicle Action1 per-set spritesets, GenericSpriteLayout ent1/ent2 resolution, first_set, multiple sets per field, single-set naming, incomplete/invalid counts, multiple Action1 association |
| `test_ground_sprites.py` | Ground sprite references |
| `test_logging.py` | Logging setup |
| `test_object_naming.py` | Callback-qualified object renaming |
| `test_production_callbacks.py` | IndustryProductionCallback (versions 0/1/2) |
| `test_modify_sprites_railtype.py` | `GLOBAL_VAR.railtype_table` and `ModifySprites` four-byte entry handling |
| `test_modify_sprites_switch.py` | `ModifySprites` before `Switch`/`RandomSwitch`, separate offset layouts, Switch code offset 6 sizes 1-4/0x81-0x84, result size 2/0x82 replace/add, invalid offset/size TODO, mixed entries, later RandomSwitch groups, branch preservation, optimization bypass |
| `test_railtype_define.py` | `FEAT_RAILTYPES` Define properties, lists, flags, dates, and `DefineMultiple` |
| `test_random_switches.py` | RandomSwitch generation |
| `test_size_overrides.py` | Variable size override config |
| `test_sprites.py` | Action1 spritesets, sprite layouts, ReplaceOldSprites, ModifySprites+Switch mapping, and TODO fallback for unsupported next nodes |
| `test_stubs.py` | Unsupported-kind stubs |
| `test_switch_store_condition_formatting.py` | Store-condition switch expression |
| `test_switch_code_ast_contract.py` | Switch.code AST contract, assignment normalization, cache, and errors |
| `test_switch_expression_ast_convert.py` | Public `convert()` coverage for pseudo-syntax, operators, named `var()` keywords, STORE/LOAD order, source hex and unsupported AST TODO |
| `test_nested_register_assignment.py` | Chained/multiline/semicolon store extraction, equality-not-assignment and formatting regressions, nested/conditional assignment TODOs |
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
normalize_empty_item_blocks()             # remove empty/comment-only property/graphics blocks
                                           # replace globally empty items with NOTICE; preserve comments
    │
    ▼
write output.nml (UTF-8, header + "\n".join(chunks) + "\n")
```

The same normalization runs on each `--split` output and on generated `all.pnml`. It groups repeated declarations by feature and item ID, promotes the surviving declaration header when an earlier empty declaration carried the ID, and leaves standalone `disable_item(...)` declarations unchanged.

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
    J --> K[normalize empty item blocks]
    K --> L[output.nml UTF-8]
```

### 2.6 Output splitting (--split)

`main.py`/converter support `--split <dir>`: writes per-owner chunks (`house_<id>.pnml`, `industry_<id>.pnml`, `industry_tile_<id>.pnml`, `train_<id>.pnml`), shared chunks, `all.pnml`, and a manifest instead of only one file. A TRAIN `DefineMultiple` range is emitted in `train_<first_id>.pnml`, and TRAIN Action3 ids inside that range resolve to the same owner; ids outside the range get their own `train_<id>.pnml`.

Dependencies are resolved as a graph and owner sets propagate transitively until no new owners reach a node; cycles are safe. Elements shared by the same set of multiple trains are grouped into `shared_group_train_<n>.pnml`, with deterministic group numbers ordered by the sorted train-owner sets. This includes nested dependencies, not only direct Action3 references. `shared.pnml` remains for ownerless or cross-category dependencies; the category-shared files remain for shared non-TRAIN categories. The normal classifier routes multi-train dependencies to group files rather than accumulating them in `shared_train.pnml`.

Reference analysis traverses Action3 `maps` values as well as ranges/defaults, so mapped callbacks such as TRAIN `purchase` callbacks and their transitive dependencies inherit the train owner instead of becoming ownerless shared content.

The standard converter pass generates reusable Switch/RandomSwitch/layout/sprite chunks once and supplies those exact chunks to split assembly. It also passes consumed source-node identities to split assembly: helper nodes incorporated into a generated chunk (such as `ModifySprites` or `PaletteRemap`) are omitted rather than independently regenerated as TODO stubs, while the output-bearing node reuses the standard chunk. In particular, a paired `ModifySprites` transformation is already present in a reused Switch chunk, so split does not independently regenerate an unmodified version. `--line-numbers` is applied to each generated split element using its source node line, as it is in the standard output. Standard output remains byte-identical with or without `--split`.

`GenericSpriteLayout` (`spritegroup`) dependencies include every resolvable preceding Action1 spriteset referenced by scalar or sequence-valued `ent1`/`ent2`; owner propagation therefore places the spritegroup, its spritesets, and their sprite helpers in the same split file. The split classifier also keeps `ErrorMessage`, `RealRemapSprite`, `SetProperties`, `If`, `Label`, `ReplaceOldSprites`, `ComputeParameters`, and `SetDescription` with the most recently assigned regular instruction's file. These chunks receive a `/// TODO: verify that instruction <kind>` marker, retain source order, and do not change the remembered file; comments and sprite-helper nodes are transparent to the sequence context. Before any regular instruction establishes a context, such nodes use their normal owner-based destination.

### 2.8 Label tables (`--cargotable`, `--railtyable-table`)

Cargo and railtype tables use implicit 0-based ordered entries in NML-like blocks:

```text
cargotable { "CERE", "FOOD" }
railtyptable { "RAIL", "ELRL", "MONO" }
railtypetable { "RAIL", "ELRL", "MONO" }
```

Comments, trailing commas, BOM, and quoted labels are supported, matching the cargo parser. Railtype labels must encode to exactly 4 bytes. Precedence is explicit programmatic table > CLI/file table > inline `GLOBAL_VAR` table > no table. An external railtype table overrides, rather than silently merges with, an inline `railtype_table`. `track_type` and `track_type_list` use the effective railtype table to replace numeric IDs; missing IDs warn and fall back to the numeric value. Switch cases for `current_railtype`, `tile_supports_railtype`, `tile_powers_railtype`, `tile_is_railtype`, and `tile_has_railtype_badge` map single numeric keys and both ends of `lower .. upper` ranges through the same table; missing ends fall back numerically and still warn. The `cargo_type_in_veh` switch variable maps its cases through `--cargotable` using the same shared range logic. Without a table, switch cases remain numeric. `vehicle_railtype`, `vehicle_roadtype`, and `vehicle_tramtype` require 4-byte labels and do not accept numeric IDs. The static `railtypetable { ... }` block remains static; ModifySprites overlaps still produce a TODO. With no table, output is unchanged from the inline-only behavior.

### 2.9 Switch.code AST boundary and store extraction

`SwitchArgs` and `_SwitchContext` hold one current `code: ast.Module | None`, with `original_code: str` and `code_error` as source/diagnostic sidecars. The cached AST is copied before mutation. `switch_code.py` normalizes source syntax before the initial parse: TEMP/PERM assignments to `_assign_temp`/`_assign_perm`, NML `and=`/`or=` to AST keyword names `And`/`Or`, `u/` for parsing, ternary `?:` to `ast.IfExp`, and logical `!` to `ast.Not`; `!=` and native `~` stay distinct. This parser-boundary normalization is not a processing fallback. ModifySprites offset-6 edits, `call(ref_id)` resolution, and `_process_ranges()` operate on the current AST.

`switch_expression_ast.py::prepare_switch_expression_ast()` runs contextual and pseudo-syntax rewrites on an AST copy. Recognized pseudo calls (`cmpu/cmps/cmp/ucmp`, min/max, div/mod, rotu, TSTO/PSTO, hasbit/nhasbit and pseudo shifts) map to AST nodes. `format_switch_expression_ast()` consumes that AST for both ordinary and store-bearing expressions; it does not send serialized output through the text formatter. Variable and contextual mappings reuse `format_var_inner()` and existing Action2/VA2/cargo/global-variable tables.

`switch_stores.py::build_switch_expression_from_ast()` extracts stores and reads in evaluation order, preserves source statement order, and returns `SwitchExpressionBuild(expression, source, var_replacements, todo_comment)`. The serializer consumes the expression and replacements directly; `source` is only a literal-spelling sidecar. `switch_expression_serializer.py` explicitly maps supported AST nodes/operators to NML, uses operator precedence/associativity, and raises a typed serialization error for unmapped nodes/operators or keyword unpacking; the generator emits TODO with the reason and original code. There is no `ast.unparse()` fallback in this serializer. Matching source numeric lexemes are retained only if their evaluated value matches the AST constant. Generated `param[...]` indices use `format_register_address()`.

STORE value hex comments such as `42 /* 0x2A */` remain the responsibility of the existing store/value formatter and are covered by integration tests; the AST serializer does not synthesize comments. Input block comments are stripped at the parser boundary. Conditional TEMP/PERM stores and unsupported AST shapes produce TODO rather than being hoisted or silently serialized.

The production Switch path stays AST-based through comparison optimization: `_optimize_comparison_switch_ast()` builds an `ast.Compare`, and `generate_switch_impl()` replaces only the final expression in a copy of the full module before serialization. Earlier STORE statements and source-literal sidecars are retained; a generated expression is not reparsed and parse failure cannot route Switch generation to a text formatter. `action3_analysis` does not retry reference/name extraction from Switch.code text when AST is unavailable. `train_change_properties.is_change_properties_subdispatcher()` matches the `extra_callback_info1_byte` alias and `getbits(extra_callback_info1, 0, 8)` structurally, including equivalent integer literal spellings. Callback graph, Action3, purchase, and RandomSwitch consumers use the AST helpers.

The former text formatter, fallback module, store adapters, comparison adapters, and text-only Switch.code accessors have been removed; there is no parallel Switch expression pipeline. The supported expression formatter accepts AST (`format_switch_expression_ast()`); public conversion remains through `convert()`. `prepare_switch_code_for_parse()` and private source-scanning helpers exist only to normalize NML syntax before the first AST parse and produce a source-location sidecar, not to process or recover from an AST. The AST transformer preserves the conservative singular `TOWN` persistent-storage rule. Input comments are removed at the parser boundary; generated TODO and hex comments (for example `42 /* 0x2A */`) remain owned by their respective generators, not the serializer.

Stage 5 integration coverage includes `test_switch_ast_stores.py` (comparison optimization preserves preceding STORE and source hex) and `test_train_0x36_change_properties.py` (AST-matched `getbits` argument spellings), in addition to existing callback, purchase, reference, RandomSwitch, and ModifySprites tests. Stage 4 coverage remains in `test_switch_expression_ast_convert.py`; related exact-output coverage includes `test_switch_expression_serializer.py`, `test_nested_register_assignment.py`, `test_switch_store_condition_formatting.py`, and `test_variables.py`. Stage 6 removed the text-fallback equivalence test together with the obsolete path; formatter unit tests now call the AST formatter, and public `convert()` coverage remains in the Switch integration tests.

### 2.7 Module companions (split)

Large modules were split into companion modules while preserving the public API via re-exports; generated NML output is byte-identical. Companions: `callback_graph.py` (callback analysis, from converter.py), `generator/action3_analysis.py` (Action3 analysis/naming, from action3.py), `generator/expressions_internal.py` (expression leaf helpers, from expressions.py), `generator/defines_compute.py` (compute-parameter/GRM helpers, from defines.py). Sprite code was split into `generator/sprite_action1.py` (Action1 spritesets/set splitting), `generator/sprite_groups.py` (vehicle GenericSpriteLayout spritegroups), `generator/sprite_files.py` (FileSprite/ReplaceOldSprites), and `generator/sprite_layout.py` (sprite layouts), re-exported through the `generator/sprites.py` facade. Companions are self-contained (no import back into the original module).

---

## 3. GRF → NML Mappings (Implemented)

The table below reflects the **actual** implementation. "Partially" means only a subset of variants/values is handled; the rest emit TODO.

| GRF/NFO construct | Generator module | NML construct | Status / notes |
|-------------------|------------------|---------------|----------------|
| Action0 Define (feature, id, props) | `generator/defines.py` `generate_define()` | `item(FEAT_*, name, id) { property { … } }` | Implemented for industry/industry-tile/generic/train/house/railtype. Cargo-specific props handled via `CARGO_ACCEPTANCE_PROPERTIES`; rail types use `railtype_define.py` + `railtype_properties/`. |
| Action0 TRAIN `Define`/`DefineMultiple` with `climates_available = NO_CLIMATE` | `generator/define_core.py` `_generate_train_no_climate_define()` / `_generate_define_multiple_train_no_climate()` | `disable_item(FEAT_TRAINS, id[, last_id])` only when `climates_available` is the sole property and is `NO_CLIMATE`; otherwise a normal `item(FEAT_TRAINS, …)` with all properties | Implemented for TRAIN. All-`NO_CLIMATE` `DefineMultiple` with only `climates_available` emits one range disable (or one ID when `count == 1`). Any extra property or partial climate values generate a normal item for every element and preserve `climates_available`; no empty `property {}` or `item() {}` is emitted. |
| Action0 industry production_cargo / acceptance_cargo | `defines.py` `_industry_cargo_types()` | `cargo_types: [ produce_cargo(CARGO_0xXX, rate), accept_cargo(CARGO_0xXX, …) ]` | Implemented (numeric IDs; cargotable can replace). |
| Action0 industry special_flags / cb_flags / extra_cb_flags | `defines.py` `_format_bitmask()` | `spec_flags: bitmask(...)`, comment lines | Implemented with named flags + TODO for unmapped bits. |
| Action0 industry life_type (production_flags) | `defines.py` | `life_type: IND_LIFE_TYPE_*` | Implemented for 0/1/2/4. |
| Action0 industry tile layouts | `defines.py` `_format_industry_layouts()` | `tilelayout name { x, y: tile; }` + `layouts: [...]` | Implemented for OldTile/NewTile/Clear. |
| Action0 industry tile accepted_cargos / tile_acceptance_list | `defines.py` | `accepted_cargos: [[CARGO_0xXX, amount], …]` | Implemented (numeric IDs). |
| Action0 industry tile cb_flags / anim_info | `defines.py` | `animation_info`, comment | Partially implemented. |
| Action0 industry_tile substitute / override | `defines.py` | `substitute:`, `override:` | Implemented. |
| Action0 house building flags (property 09) | `defines.py` `_format_house_building_flags` | `building_flags: bitmask(...)` | Named flags HOUSE_FLAG_NOT_SLOPED/ANIMATE/CHURCH/STADIUM (bits 1,5,6,7); size bits (0x01/0x04/0x08/0x10) excluded, go to item() 4th arg via substitute; undocumented bits -> TODO; no flags -> property omitted. |
| Action0 house probability (property 18) | `defines.py` `_format_house_probability` | `probability: <float>` | NewGRF byte value divided by 16.0, emitted as float (e.g. 32 -> 2.0, 1 -> 0.0625); no clamping/rounding; HOUSE only. |
| Action0 generic property map (substitute_type, land_shape_flags, anim_speed, cb25_triggers, flags) | `defines.py` via `DEFINE_PROPERTY_MAP` | `substitute`, `land_shape_flags`, `animation_speed`, `animation_triggers`, `special_flags` | One-to-one only; unknown props -> TODO. |
| Action1 (set_count, sprite_count, first_set, FileSprite helpers) | `generator/sprite_action1.py` `generate_action1()` | `spriteset(name, default_file) { [x,y,w,h,xofs,yofs,flags,file,mask] }` | Implemented for 8bpp ZOOM_NORMAL only; others -> TODO. Vehicle Action1 with set_count>1 splits FileSprites in source order into per-set spritesets named `{stem}_{set_id}_sprites` and respects first_set; single-set/non-vehicle Action1 keeps the old single-spriteset behavior. Incomplete/invalid counts emit TODO without partial spritesets. |
| GenericSpriteLayout (vehicle, ref_id, ent1/ent2) | `generator/sprite_groups.py` `generate_generic_sprite_layout()` | `spritegroup name { loaded: ...; loading: ...; }` | Implemented for vehicle Action1 sets; ent1 maps to loaded and ent2 to loading, including multiple set IDs/arrays. Missing, incomplete, or non-vehicle layouts emit TODO. |
| SpriteRef (id, is_global, pal, use_recolour, always_transparent, no_transparent) | `generator/sprite_layout.py` `_sprite_ref_output()` | sprite name or `GROUNDSPRITE_*` + `recolour_mode`/`palette`/`always_draw` | Implemented; non-global refs resolved to preceding Action1 spriteset. |
| Basic/Extended SpriteLayout (ground, building/buildings) | `generator/sprite_layout.py` `generate_sprite_layout()` | `spritelayout name { ground {…} building {…} }` | Implemented; offset/extent only for building; pixel_offset only for childsprite. |
| ReplaceOldSprites / ModifySprites (offset==3) | `sprites.py` `generate_replace_old_sprites()` + `converter._modify_sprites_replace_pair()` + `switch_modify_sprites.py` | `replace name(first_sprite, file) { … }` / `alternative_sprites(name, zoom, depth, file) { … }` | Implemented for normal 8bpp base sets; alternative zoom/depth groups attached. A following `PaletteRemap` emits a `recolour_sprite` in the named replace block (palette-only or with base FileSprites, plain `PaletteRemap` included); sprite ID 0 is valid; ModifySprites offset==3 uses `param[0x{num:02X}]` directly (no -1). When immediately followed by `Switch`/`RandomSwitch`, entries use the action-specific layout: Switch code at offset `6` (sizes 1-4 or add variants `0x81`-`0x84`) and result offsets `11, 21, 31, ...` with default after all ranges; RandomSwitch group offsets `7, 9, 11, 13, ...` with no default and no code field. Switch result entries must match an existing field and have `size` 2 (replace) or `0x82`/130 (size 2 plus add); code entries use sizes 1-4 or add variants. Valid entries use `param[...]`/`getbits(...)` or `original + param[...]`/`original + getbits(...)`; invalid entries are skipped with a TODO and do not shift other mappings. |
| Action2 Switch (feature, scope, code, ranges, default) | `generator/switches.py` `generate_switch()` | `switch(FEAT_*, SCOPE, name, expr) { key: return; … }` | Implemented; comparison-switch optimization; var->64 industry rewrite; pct scaling. With preceding `ModifySprites`, the switch is generated without comparison optimization/case deduplication, preserves all branches/order, and validates each entry against the actual layout: offset `6` for code with sizes 1-4/`0x81`-`0x84`, and result offsets `11, 21, 31, ...` plus default with `size` 2 or `0x82`/130. |
| Action2 Ref(target) | `references.py` `resolve_action2_name()` | switch/random_switch name | Resolved by name or unique ref_id; ambiguous refs -> TODO. |
| RandomSwitch | `generator/random_switches.py` | `random_switch(FEAT_*, SCOPE, name[, bitmask(TRIGGER_*, 0xXX)]) { 1: return; }` | Implemented (groups only, prob "1"). With preceding `ModifySprites`, each group result is validated against the actual RandomSwitch offsets (`7, 9, 11, 13, ...`) and `size` 2 or `0x82`/130; invalid entries are skipped with a TODO, no optimization is applied, and group order is preserved. |
| IndustryProductionCallback (version 0/1/2) | `defines.py` `generate_industry_production_callback()` | `produce(name, [consume], [produce], run_again)` | Implemented; version 2 uses cargo/register pairs. |
| Action3 (feature, ids, default/maps/wagon_override) | `generator/action3.py` `generate_action3()` | `item(FEAT_*, name, id) { graphics { callback: target; default: target } }` | Implemented via Action2 dispatcher (callback ranges). Cargo/purchase Action3 maps (`maps` kwarg) are generated for TRAIN/ROADVEHS/SHIP/AIRCRAFT/STATIONS/ROADSTOPS/HOUSES/INDUSTRYTILES/AIRPORTS/OBJECTS. Special keys emit as `purchase` (0xFF) and `0xFE` (cargo waiting); cargo cids resolve via cargotable with `CARGO_0xNN` fallback. TRAIN callback 0x10 (visual effect) emits `visual_effect_and_powered: <switch>;` or `effect_spawn_model_and_powered: <switch>;` based on whether callback 0x160 (create_effect) is defined for the vehicle; the target stays a switch reference, like other callbacks. For Define props, `visual_effect_and_powered` is emitted as `effect_spawn_model_and_powered` when the item has an Action3 0x10 dispatcher with 0x160 (`create_effect`); otherwise it is emitted as `visual_effect_and_powered`, and 0x41-0x7F emits a TODO because those are spawn-model/reserved values requiring callback 0x160. Explicit `effect_spawn_model_and_powered` is also a TODO without 0x160. `create_effect` is a callback, not a Define property; unsupported `create_effect` properties emit TODO. `effect_spawn_model_and_powered` values are emitted as `EFFECT_SPAWN_MODEL_XXX` or `EFFECT_SPAWN_MODEL_XXX | ENABLE_WAGON_POWER` (property expressions, not function calls); unknown codes emit TODO. FEAT_INDUSTRIES maps and `wagon_override` still emit TODO. |
| Action3 callback return codes | `generator/callback_results.py` | named constants (e.g. `CB_RESULT_LOCATION_ALLOW`) | Implemented when all associated callbacks agree; production bit 7/8 split. |
| Var() / var[] expressions | `generator/variables.py`, `expressions.py` | NML variable name or `var[0xXX, shift=, and=]` / `getbits(name, rel, width)` | Implemented via VA2 + Action2 tables vendored in `grf2nml/generator/data/`. |
| Persistent storage (var 0x7C), temp storage (0x7D), GRF param (0x7F) | `variables.py` | `LOAD_PERM(0xXX)`, `LOAD_TEMP(0xXX)`, `param[0xXX]` | Implemented when register/shift/mask are constants. |
| Global constants (CLIMATE_*, GROUNDSPRITE_*, SOUND_*, etc.) | `loader.py` loads `global_constants.py` | named constant when unambiguous per context | Implemented via `CONSTANT_CONTEXT_PREFIXES` / `_global_constant_name()`. |
| Cargo labels | `cargotable.py` + `--cargotable` CLI flag | `CARGO_0xXX` replaced by label (quoted or identifier) | Optional; numeric IDs kept when no table. |
| Railtype labels | `label_tables.py` + `--railtyable-table`/`--railtype-table` CLI flag | `track_type`/`track_type_list` numeric IDs replaced by railtype labels; static `railtypetable { ... }` block supplied/overridden by an external ordered 4-byte-label table | Optional; defaults RAIL/MONO/MGLV preserved when no table. |
| Variable size overrides | `variable_sizes.py` + `--size-config` | `name = size` overlay on Action2 tables | Optional; originals never mutated. |

### 3.1.1 TRAIN `climates_available = NO_CLIMATE` -> `disable_item`

`generate_define()` and `generate_define_multiple()` emit `disable_item`
only when `climates_available` is the **only** property in `props` and its
value is `NO_CLIMATE` (GRF value `0`). In every other case the normal `item()`
path is used and `climates_available` is retained.

- Single `Define` with only `climates_available = NO_CLIMATE` emits only
  `disable_item(FEAT_TRAINS, id);`; no `item()` or `property {}` block.
- Single `Define` with `climates_available = NO_CLIMATE` plus any other property
  emits a normal item containing all properties, including
  `climates_available: NO_CLIMATE;`, and no `disable_item`.
- `DefineMultiple` with only `climates_available` and all values
  `NO_CLIMATE` emits one `disable_item(FEAT_TRAINS, first_id, last_id);`
  for the whole expanded range. With `count == 1` this is the one-ID form
  `disable_item(FEAT_TRAINS, id);`. The `last_id` is inclusive, so
  `first_id=7, count=3` covers 7, 8 and 9.
- `DefineMultiple` with any additional property (even when all
  `climates_available` values are `NO_CLIMATE`) emits a normal item for each
  element with all properties preserved, and no `disable_item`.
- `DefineMultiple` with partially different `climates_available` values
  emits a normal item for every element; no `disable_item` is generated for
  individual IDs or ranges.
- Other `climates_available` values (including `0x0F` and nonzero bitmasks)
  follow the normal property path.
- Empty `item()` or `property {}` blocks are never emitted.

### 3.1.2 Switch `call(<ref_id>)` resolution

Action2 switch code may contain `call(<ref_id>)`. The generator replaces it
with the generated NML name of the nearest preceding `Switch` with the same
feature and `ref_id`, appending `()`. Only earlier nodes are considered;
`related_scope` is not part of matching. If no matching earlier switch exists,
the original `call(<ref_id>)` text is preserved. The target name is resolved
through the existing `object_new_names` mechanism.

### 3.2 Name / ID mapping mechanisms

- **Feature names**: `FEATURE_NAMES` (`generator/constants.py:8`) maps source feature strings (`TRAIN`, `INDUSTRY`, `CARGO`, …) to `FEAT_*` NML identifiers. `ACTION3_FEATURE_NAMES` maps numeric Action3 feature IDs to `FEAT_*`.
- **Item naming**: generic `Define` -> `item_{id}`; industry tiles -> `industry_tile_{id}`; industries -> `industry_{id}`; railtypes -> `railtype_{id}`.
- **Switch naming**: `switch_{feature.lower()}_{line}` unless renamed by `_build_object_new_names()` (callback-qualified `cb_{cb}_{type}_{abbrev}_{name}`).
- **SpriteSet naming**: `{stem}_sprites` for single-set/non-vehicle Action1; vehicle multi-set Action1 uses `{stem}_{set_id}_sprites` with actual set IDs from first_set.
- **SpriteLayout naming**: node name or `sprite_layout_{ref_id|line}`.
- **Duplicate declaration guard**: `declare_items` set prevents re-emitting `item(..., id)` header for the same `(feature, id)`; subsequent references use the two-arg form `item(feature, name)`.

### 3.3 Callback mapping

- `ACTION3_CALLBACK_NAMES` / `INDUSTRY_CALLBACK_NAMES` (loaded from `grf2nml/generator/data/action3_callbacks.py` by `loader._load_action3_callback_names()`) map `(feature, callback_id)` -> NML callback name.
- `_collect_switch_callback_names()` walks Action3 dispatcher ranges and propagates callback names through referenced Action2 switches (cycle-safe).
- `_collect_object_callback_names()` extends this to sprite layouts referenced by switch code/ranges/default.
- `_build_object_new_names()` renames objects with exactly one unambiguous callback context.
- `collect_contexts_by_node()` propagates callback contexts through Action2 switches reached by plain references and through switch calls embedded in switch code (`call(...)`/switch references), so a target invoked by a callback switch inherits that callback's name. Code-call edges are followed into dispatcher boundaries, while plain-reference edges still stop at dispatcher boundaries. Contexts are merged only when compatible; conflicting contexts leave the shared object unrenamed and emit the ambiguous-callback diagnostic.

### 3.4 Var / constant mapping sources

The four source tables below are vendored under `grf2nml/generator/data/` and loaded at import time by `generator/loader.py` (AST parse, no execution):

- `va2_variables.py` (from **grf-py**, vendored from `external_doc/va2vars.py`) — VA2 variable tables: `NML_VA2_GLOBALVARS` + per-feature `NML_VA2_*` tables (`var`/`start`/`size`/`param_function`/`value_function`).
- `action2_variables.py` (from **NML**, vendored from `external_doc/action2var_variables.py`) — Action2 variable tables: `varact2_globalvars` + per-feature `varact2vars_*` and `60x` variants.
- `global_constants.py` (from **NML**, vendored from `external_doc/global_constants.py`) — `constant_numbers` dict of name->int (with string aliases resolved at load).

The generator prefers Action2 table entries over VA2 entries; VA2 entries produce `/* based on VA2 variable … */` comments.

### 3.5 What is NOT mapped (no mechanism exists)

- Action3 `maps` for FEAT_INDUSTRIES -> TODO (other cargo/purchase features are implemented).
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

- Wszystkie stałe mapowania żyją w `generator/constants.py`; `generator/__init__.py` re-exportuje je na poziomie pakietu. Brak nakładających się kopii.
- Cargo class flags / cargo callbacks (`CARGO_CB_PROFIT`, `CARGO_CB_STATION_RATING`) are defined in `global_constants.py` but not used by the generator.
- No validation that generated NML compiles with the NML compiler; output must be manually reviewed.

---

## 5. External Documentation — external_doc/

`external_doc/` is **read-only reference material** (untracked, has its own nested `.git`). Never modify it. It is not loaded at runtime: the four source tables below are vendored under `grf2nml/generator/data/` and parsed by `generator/loader.py` with `ast` (no execution). `external_doc/GRFSpecs/` remains the reference for semantics.

### 5.1 Vendored source tables (loaded by the generator)

| Bundled file | Origin | Role |
|--------------|--------|------|
| `grf2nml/generator/data/va2_variables.py` | grf-py (from `external_doc/va2vars.py`) | VA2 variable tables (`var`/`start`/`size`/`param_function`). Loaded into `VA2_VARIABLE_TABLES`. Used by `variables.py` for var name resolution. |
| `grf2nml/generator/data/action2_variables.py` | NML (from `external_doc/action2var_variables.py`) | Action2 variable tables (`varact2vars_*`, `60x` variants). Loaded into `ACTION2_VARIABLE_TABLES`. Primary source for NML variable names. |
| `grf2nml/generator/data/global_constants.py` | NML (from `external_doc/global_constants.py`) | `constant_numbers` name->int table. Loaded into `GLOBAL_CONSTANT_NUMBERS` / `GLOBAL_CONSTANT_NUMERIC_NAMES`. Used for contextual constant replacement (ground sprites, palettes, sounds, climates, etc.). |
| `grf2nml/generator/data/action3_callbacks.py` | NML (from `external_doc/action3_callbacks.py`) | Callback name->number mapping per feature ID. Loaded into `ACTION3_CALLBACK_NAMES` / `INDUSTRY_CALLBACK_NAMES`. Used by `action3.py` and `callback_results.py`. |

### 5.2 Spec text files (`external_doc/GRFSpecs/`)

~477 `.txt` files documenting GRF actions (Action0–ActionF, ActionA), callbacks, default properties, cargo types, industry/vehicle/house/station specs, NML blocks, sprite/layout syntax, constants, and text IDs. Key files for the generator:

- `Action0__Cargos.txt`, `Action0__Industries.txt`, `Action0__Industry Tiles.txt` — Action0 property semantics.
- `Action3.txt` — Action3 graphics/callback binding.
- `Action1.txt`, `Action2__Sprite Layout.txt`, `Action2__Single Set.txt`, `ActionA.txt` — sprite/layout/replacement semantics.
- `Callbacks.txt` + individual `Callback_ *.txt` — callback numbers and return codes.
- `NML_Cargos.txt`, `NML_Item.txt`, `NML_Spriteset.txt`, `NML_Spritelayout.txt`, `NML_Switch.txt`, `NML_Produce.txt` — NML target syntax.
- `CargoDefaultProps.txt`, `IndustryDefaultProps.txt`, `IndustryTileDefaultProps.txt` — default property values.

**Rule:** Before implementing or changing any NewGRF/NFO/NML behavior, check `external_doc/GRFSpecs/` and the vendored source tables above (or their `external_doc/` copies) instead of guessing semantics.

### 5.3 Which material to consult per area

The names below refer to the `external_doc/` sources; the runtime copies are vendored under `grf2nml/generator/data/` (see 5.1).

| Generator area | Primary reference (runtime data vendored) |
|----------------|---------------------------------|
| Variable resolution (`variables.py`) | `va2vars.py`, `action2var_variables.py` |
| Constant replacement (`expressions.py`, `constants.py`) | `global_constants.py` |
| Action3 callbacks (`action3.py`, `callback_results.py`) | `action3_callbacks.py`, `Callbacks.txt`, `GRFSpecs/Callback_*.txt` |
| Industry defines (`defines.py`) | `Action0__Industries.txt`, `Action0__Industry Tiles.txt`, `CargoDefaultProps.txt`, `IndustryDefaultProps.txt` |
| Sprites/layouts (`sprites.py`) | `Action1.txt`, `Action2__Sprite Layout.txt`, `ActionA.txt`, `NML_Spriteset.txt`, `NML_Spritelayout.txt`; `ModifySprites` switch mapping via `switch_modify_sprites.py` |
| Switches (`switches.py`) | `Action2.txt`, `NML_Switch.txt`; action-specific offset mapping via `switch_modify_sprites.py` |

### 5.4 ModifySprites

`ModifySprites` applies parameter-based replacements to fields in the **immediately following sprite/action data**. It must be associated with the next relevant node in the input sequence, not treated as an independent definition.

Each entry specifies:
- `num`: parameter index, used directly as `param[num]`.
- `size`: number of bytes occupied by the field being replaced.
- `offset`: byte offset of that field within the following sprite/action data.

The offsets refer to the serialized layout of the following node. The generator must preserve that layout when `ModifySprites` is present. In particular, do not optimize away redundant `Switch` or `RandomSwitch` branches, because doing so changes field offsets and breaks the replacements.

**Examples**

1. Replacing a field in a following `Switch`:

```python
ModifySprites(
  [
    {"num": 10, "size": 2, "offset": 11},
    {"num": 11, "size": 2, "offset": 21},
    {"num": 12, "size": 2, "offset": 31},
  ]
)

Switch(
  feature=TRAIN,
  ref_id=255,
  related_scope=False,
  code="cargo_type_in_veh",
  ranges={
    2: CB(0),
    7: CB(0),
  },
  default=CB(0),
)
```

The entries replace the result fields of the first range, second range, and default, respectively:

- Offset `11` → `param[0x0A]`
- Offset `21` → `param[0x0B]`
- Offset `31` → `param[0x0C]`

For a following `Switch`, the code field uses offset `6`, and result fields use offsets `11, 21, 31, ...`; the first result is the first range and the default follows all ranges. For a following `RandomSwitch`, group fields use offsets `7, 9, 11, 13, ...`; there is no default and no code field. The shared mapping logic validates each entry against its action-specific layout. Result entries accept `size` `2` (replace) or `0x82`/130 (size 2 plus add): `size=2` emits `param[num]`; `size=0x82` emits `original + param[num]`. Code entries at offset 6 accept sizes 1-4 or their add-flag variants `0x81`-`0x84`: size 4 replaces code with `param[num]`; sizes 3/2/1 emit `getbits(param[num], 0, 24/16/8)`. With the add flag, code is `original + extracted` (for example `1 + param[0x7F]` or `1 + getbits(param[0x7F], 0, 24)`). Any other size or offset is skipped with a `// TODO:` comment listing valid offsets and does not shift other entries. With one Switch range plus default, valid result offsets are `11` (range) and `21` (default), so `31` is rejected; offset 6 is valid only for code. Range keys and RandomSwitch groups keep source order. Switches with `ModifySprites` skip comparison optimization/case deduplication; RandomSwitch groups are emitted in order without optimization. Entries beyond available fields still produce TODO comments.

2. Replacing fields in a following `ReplaceOldSprites`:

```python
ModifySprites(
  [
    {"num": 10, "size": 2, "offset": 3},
  ]
)

ReplaceOldSprites(sets=[(0, 1)])
```

The replacement is represented using `param[0x0A]` in the generated NML `replace` definition.

**Important:** `ModifySprites` is offset-based and action-specific. Preserve the original node order, field order, and serialized layout, but map each entry to its actual field offset rather than its list position. Use the Switch layout (`6` for code, `11, 21, 31, ...` plus default) or RandomSwitch layout (`7, 9, 11, 13, ...`) separately, and interpret `size` as 2 or 130 (`0x82`) for result fields; code entries also accept sizes 1-4 or `0x81`-`0x84` for the add-flag variants. Do not remove or reorder fields or branches that are targeted by its offsets.

---

## 6. Tests

### 6.1 Organization

All tests live under `grf2nml/tests/`, one module per generator area (see table in section 1.2). Test samples live in `grf2nml/tests/samples/`.

### 6.2 How to run

```sh
# full suite
python -m pytest grf2nml/tests/ -q

# single test file
python -m pytest grf2nml/tests/test_defines.py -q

# single test
python -m pytest grf2nml/tests/test_defines.py::GenerateIndustryTileDefineTests::test_parses_symbolic_properties_and_keeps_todo_in_place -q
```

### 6.3 Coverage reality

- 1325 pytest items pass (Stage 6 validation; 1271 subtests); coverage includes `test_switch_expression_ast_convert.py`, `test_switch_expression_serializer.py`, `test_switch_code_ast_contract.py`, `test_switch_ast_stores.py`, `test_switch_stage5_diagnostics.py`, and the existing generator/converter tests. Legacy text-fallback tests were removed with the APIs they exercised.
- Tests assert **exact generated NML strings** (including TODO comment placement and ordering), so they verify real generator output, not just fragments.
- Coverage is strongest for: defines (industry/industry-tile/train/house/railtype), switches, callbacks return codes, sprites (Action1/layouts/ReplaceOldSprites), cargotable, size overrides.
- Weak or absent coverage for: Action3 cargo-specific paths, some Action0 feature defines, end-to-end NML compilation, round-trip fidelity.
- Do not claim an area is "well covered" without checking its test file.

### 6.4 Test-writing rules

- Tests live next to the module they cover (`test_<module>.py`).
- Assert exact output strings; use `subTest` for parameterized cases.
- Add samples to `grf2nml/tests/samples/` when testing `convert()` end-to-end.
- Do not remove or weaken existing tests.

---

### 7.2 Running the project

```bash
python main.py input.py -o output.nml
python main.py input.py -o output.nml --cargotable cargotable.txt --railtyable-table railtyable_table.txt --size-config sizes.txt
python -m grf2nml.main input.py -o output.nml
```

CLI flags: `input` (positional), `-o/--output` (default `output.nml`), `--cargotable`/`--cargo-table`, `--railtyable-table`/`--railtype-table`, `--size-config`/`--variable-size-config`, `--log-file`, `--log-level` (DEBUG|INFO|WARNING|ERROR), `--split`, `--line-numbers`.

### 7.3 Quality checks

```bash
python -m pytest grf2nml/tests/ -q
python -m compileall grf2nml
git diff --check
ruff format
```

- **Formatting:** After Python code changes, run `ruff format` on all modified Python files. Ruff must use LF line endings (`line-ending = "lf"` in `[tool.ruff.format]` in `pyproject.toml`).
- Verify that modified text files contain no CRLF line endings.

- **Formatting:** After making Python code changes, run `ruff format` on all modified Python files. Ruff must be configured to use LF line endings (`line-ending = "lf"` in `[tool.ruff.format]` in `pyproject.toml`). Do not manually normalize line endings when Ruff can handle it.

---
