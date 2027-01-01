"""Rozdyspetchowanie generowania NML dla poszczególnych typów węzłów."""

from ..label_tables import ConversionTables
from .action3 import (
  collect_switch_callback_contexts,
  collect_switch_callback_names,
  collect_switch_naming_diagnostics,
  generate_action3,
)
from .callback_resolver import SwitchCallbackContext, resolve_context_names
from .loader import CALLBACK_RESOLVER
from .action79 import (
  build_label_sprite_map,
  build_sprite_index,
  generate_if_action,
  generate_label_action,
  sorted_sprite_numbers,
)
from .comments import generate_comment, generate_stub
from .defines import (
  prior_declared_items,
  generate_define,
  generate_define_multiple,
  generate_compute_parameters,
  generate_industry_production_callback,
  generate_set_description,
)
from .error_messages import generate_error_message
from ..parser import Node
from .node_context import (
  MutationContext,
  NodeBuildContext,
  ResolutionContext,
  SpriteContext,
)
from .random_switches import generate_random_switch
from .references import build_action2_maps
from .variable_sizes import resolve_size_override_set
from .sprites import (
  generate_action1,
  generate_replace_old_sprites,
  generate_sprite_layout,
)
from .switches import generate_switch


def _determinable_industry_cargo_ids(
  industry_cargos: dict[int, dict[str, list[int]] | None] | None,
) -> tuple[list[int] | None, list[int] | None]:
  """Return cargo ID lists for a shared industry switch.

  Cargo tokens are only unambiguous when the GRF defines exactly one
  industry that supplies both acceptance and production cargo lists;
  otherwise the switch may serve multiple industries and the tokens
  must remain placeholders.
  """
  if not industry_cargos or len(industry_cargos) != 1:
    return None, None
  info = next(iter(industry_cargos.values()))
  if not info:
    return None, None
  return info.get("acceptance_cargo_ids"), info.get("production_cargo_ids")


def _prepare_node_context(
  node: Node,
  all_nodes: list[Node],
  switch_callback_contexts: dict[str, dict[str, str]] | None,
  declared_items: set[tuple[str, str]] | None,
  cargo_labels,
  action2_nodes_by_name: dict[str, Node] | None,
  action2_by_ref_id: dict[int, list[str]] | None,
  size_config,
  switch_callback_names: dict[str, SwitchCallbackContext] | None,
  object_new_names: dict[str, str] | None,
  switch_naming_diagnostics: dict[str, str] | None,
  sprite_index: dict[int, int] | None,
  sorted_sprites: list[int] | None,
  label_sprite_map: dict[int, int] | None,
  consumed_sprites: set[int] | None,
  consumed_node_indices: set[int] | None,
  industry_cargos: dict[int, dict[str, list[int]] | None] | None,
  name_to_industry: dict[str, int] | None,
  production_callback_diagnostics: dict[str, object] | None,
  modify_sprites: list[dict] | None,
  house_graphics_data: tuple[
    dict[int, tuple[int, str]],
    dict[int, list[tuple[str, str]]],
    dict[int, str],
  ]
  | None,
  house_graphics_emitted: set[int] | None,
  conversion_tables: ConversionTables | None = None,
) -> NodeBuildContext:
  """Przygotowuje kontekst budowania węzła z parametrów generate_node().

  Lazy buildy (action2 maps, sprite indexes) nie są tu wykonywane —
  pozostają w handlerach, gdzie są potrzebne, zachowując dotychczasową
  semantykę jednokrotnego lub warunkowego budowania.
  """
  resolution = ResolutionContext(
    action2_nodes_by_name=action2_nodes_by_name,
    action2_by_ref_id=action2_by_ref_id,
    switch_callback_contexts=switch_callback_contexts,
    switch_callback_names=switch_callback_names,
    object_new_names=object_new_names,
    switch_naming_diagnostics=switch_naming_diagnostics,
    industry_cargos=industry_cargos,
    name_to_industry=name_to_industry,
    production_callback_diagnostics=production_callback_diagnostics,
  )
  sprite = SpriteContext(
    sprite_index=sprite_index,
    sorted_sprites=sorted_sprites,
    label_sprite_map=label_sprite_map,
    consumed_sprites=consumed_sprites,
    modify_sprites=modify_sprites,
  )
  mutation = MutationContext(
    consumed_node_indices=consumed_node_indices,
    house_graphics_emitted=house_graphics_emitted,
    house_graphics_data=house_graphics_data,
  )
  size_overrides = resolve_size_override_set(size_config)
  if conversion_tables is None and cargo_labels is not None:
    from ..cargotable import coerce_cargo_table

    conversion_tables = ConversionTables(cargotable=coerce_cargo_table(cargo_labels))
  elif conversion_tables is not None and cargo_labels is None:
    cargo_labels = conversion_tables.cargotable
  return NodeBuildContext(
    resolution=resolution,
    sprite=sprite,
    mutation=mutation,
    all_nodes=all_nodes,
    declared_items=declared_items,
    cargo_labels=cargo_labels,
    conversion_tables=conversion_tables,
    size_overrides=size_overrides,
  )


def _handle_comment(node: Node) -> str:

  return generate_comment(node)


def _handle_define(node: Node, ctx: NodeBuildContext) -> str:

  return generate_define(
    node,
    ctx.declared_items,
    ctx.cargo_labels,
    ctx.all_nodes,
    modify_sprites=ctx.sprite.modify_sprites,
    action2_nodes_by_name=ctx.resolution.action2_nodes_by_name,
    conversion_tables=ctx.conversion_tables,
  )


def _handle_define_multiple(node: Node, ctx: NodeBuildContext) -> str:

  return generate_define_multiple(
    node,
    ctx.declared_items,
    ctx.cargo_labels,
    ctx.all_nodes,
    modify_sprites=ctx.sprite.modify_sprites,
    action2_nodes_by_name=ctx.resolution.action2_nodes_by_name,
    conversion_tables=ctx.conversion_tables,
  )


def _handle_compute_parameters(node: Node) -> str:

  return generate_compute_parameters(node)


def _handle_set_description(node: Node) -> str:

  return generate_set_description(node)


def _handle_action3(node: Node, ctx: NodeBuildContext) -> str:
  from .action3 import generate_action3_impl
  from .inputs import Action3Inputs

  r = ctx.resolution
  m = ctx.mutation
  declared = (
    ctx.declared_items
    if ctx.declared_items is not None
    else (prior_declared_items(node, ctx.all_nodes) if ctx.all_nodes is not None else None)
  )
  # Lazy build action2 maps
  if r.action2_nodes_by_name is None or r.action2_by_ref_id is None:
    if ctx.all_nodes is not None:
      r.action2_nodes_by_name, r.action2_by_ref_id = build_action2_maps(ctx.all_nodes)
    else:
      r.action2_nodes_by_name = None
      r.action2_by_ref_id = None
  inputs = Action3Inputs(
    node=node,
    all_nodes=ctx.all_nodes,
    declared_items=declared,
    resolution=r,
    mutation=m,
    cargo_labels=ctx.cargo_labels,
    conversion_tables=ctx.conversion_tables,
  )
  return generate_action3_impl(inputs)


def _handle_switch(node: Node, ctx: NodeBuildContext, node_sprite, node_index) -> str:
  from .switches import generate_switch_impl
  from .inputs import SwitchInputs

  r = ctx.resolution
  s = ctx.sprite
  all_nodes = ctx.all_nodes

  # Lazy build switch callback contexts
  if (
    r.switch_callback_contexts is None
    and all_nodes is not None
    and any(candidate.kind == "Action3" for candidate in all_nodes)
  ):
    r.switch_callback_contexts = collect_switch_callback_contexts(all_nodes, r.object_new_names)
  if (
    r.switch_callback_names is None
    and all_nodes is not None
    and any(candidate.kind == "Action3" for candidate in all_nodes)
  ):
    r.switch_callback_names = collect_switch_callback_names(all_nodes)
  if r.switch_naming_diagnostics is None:
    r.switch_naming_diagnostics = collect_switch_naming_diagnostics(
      all_nodes, r.switch_callback_names, r.object_new_names
    )

  contexts = None
  if r.switch_callback_contexts and node.name:
    contexts = r.switch_callback_contexts.get(node.name)
  callback_names = None
  if r.switch_callback_names and node.name:
    raw_ctx = r.switch_callback_names.get(node.name)
    if raw_ctx is not None:
      resolved = resolve_context_names(raw_ctx.usages)
      if None not in resolved and resolved:
        callback_names = frozenset(resolved)

  acceptance_cargo_ids, production_cargo_ids = _determinable_industry_cargo_ids(r.industry_cargos)

  # Lazy build action2 maps
  if r.action2_nodes_by_name is None or r.action2_by_ref_id is None:
    if all_nodes is not None:
      r.action2_nodes_by_name, r.action2_by_ref_id = build_action2_maps(all_nodes)
    else:
      r.action2_nodes_by_name = None
      r.action2_by_ref_id = None

  # Store callback contexts for the switch impl (used by _build_switch_context)
  if contexts is not None and node.name:
    if r.switch_callback_contexts is None:
      r.switch_callback_contexts = {}
    r.switch_callback_contexts[node.name] = (
      contexts if isinstance(contexts, dict) else r.switch_callback_contexts.get(node.name)
    )

  inputs = SwitchInputs(
    node=node,
    cargo_labels=ctx.cargo_labels,
    conversion_tables=ctx.conversion_tables,
    resolution=r,
    size_config=ctx.size_overrides,
    callback_variable_contexts=contexts,
    callback_names=callback_names,
    acceptance_cargo_ids=acceptance_cargo_ids,
    production_cargo_ids=production_cargo_ids,
    modify_sprites=s.modify_sprites,
    all_nodes=all_nodes,
    node_index=node_index,
  )
  if callback_names and set(callback_names) == {"length"}:
    from .switches import _ACTIVE_RETURN_TRANSFORM
    from .switch_return_formatter import make_prefixed_return_transform

    token = _ACTIVE_RETURN_TRANSFORM.set(make_prefixed_return_transform("-", 8))
    try:
      return generate_switch_impl(inputs)
    finally:
      _ACTIVE_RETURN_TRANSFORM.reset(token)
  return generate_switch_impl(inputs)


def _handle_random_switch(node: Node, ctx: NodeBuildContext) -> str:

  r = ctx.resolution
  s = ctx.sprite
  # Lazy build action2 maps
  if r.action2_nodes_by_name is None or r.action2_by_ref_id is None:
    if ctx.all_nodes is not None:
      r.action2_nodes_by_name, r.action2_by_ref_id = build_action2_maps(ctx.all_nodes)
    else:
      r.action2_nodes_by_name = None
      r.action2_by_ref_id = None
  return generate_random_switch(
    node,
    r.action2_nodes_by_name,
    r.action2_by_ref_id,
    size_config=ctx.size_overrides,
    switch_callback_names=r.switch_callback_names,
    object_new_names=r.object_new_names,
    modify_sprites=s.modify_sprites,
  )


def _handle_action1(node: Node, ctx: NodeBuildContext) -> str:

  return generate_action1(node, ctx.all_nodes)


def _handle_sprite_layout(node: Node, ctx: NodeBuildContext) -> str:

  r = ctx.resolution
  s = ctx.sprite
  return generate_sprite_layout(
    node,
    ctx.all_nodes,
    object_new_names=r.object_new_names,
    modify_sprites=s.modify_sprites,
  )


def _handle_replace_old_sprites(node: Node, ctx: NodeBuildContext) -> str:

  return generate_replace_old_sprites(node, ctx.all_nodes)


def _handle_industry_production_callback(node: Node, ctx: NodeBuildContext) -> str:

  r = ctx.resolution
  industry_id = r.name_to_industry.get(node.name) if r.name_to_industry is not None and node.name is not None else None
  cargo_info = r.industry_cargos.get(industry_id) if industry_id is not None and r.industry_cargos is not None else None
  production_cargo_ids = cargo_info.get("production_cargo_ids") if cargo_info else None
  acceptance_cargo_ids = cargo_info.get("acceptance_cargo_ids") if cargo_info else None
  industry_present = r.industry_cargos is not None and len(r.industry_cargos) > 0
  return generate_industry_production_callback(
    node,
    ctx.cargo_labels,
    production_cargo_ids=production_cargo_ids,
    acceptance_cargo_ids=acceptance_cargo_ids,
    industry_present=industry_present,
    industry_id=industry_id,
    production_callback_diagnostics=r.production_callback_diagnostics,
  )


def _handle_if(node: Node, ctx: NodeBuildContext, node_sprite, node_index) -> str:

  r = ctx.resolution
  s = ctx.sprite
  m = ctx.mutation
  all_nodes = ctx.all_nodes

  if s.consumed_sprites is not None and node_sprite is not None and node_sprite in s.consumed_sprites:
    return ""
  # Lazy build sprite indexes
  if s.sprite_index is None:
    s.sprite_index = build_sprite_index(all_nodes) if all_nodes else {}
  if s.sorted_sprites is None:
    s.sorted_sprites = sorted_sprite_numbers(all_nodes) if all_nodes else []
  if s.label_sprite_map is None:
    s.label_sprite_map = build_label_sprite_map(all_nodes) if all_nodes else {}
  if s.consumed_sprites is None:
    s.consumed_sprites = set()

  # Lazy build switch callback contexts
  if (
    r.switch_callback_contexts is None
    and all_nodes is not None
    and any(candidate.kind == "Action3" for candidate in all_nodes)
  ):
    r.switch_callback_contexts = collect_switch_callback_contexts(all_nodes, r.object_new_names)
  if (
    r.switch_callback_names is None
    and all_nodes is not None
    and any(candidate.kind == "Action3" for candidate in all_nodes)
  ):
    r.switch_callback_names = collect_switch_callback_names(all_nodes)
  if r.switch_naming_diagnostics is None:
    r.switch_naming_diagnostics = collect_switch_naming_diagnostics(
      all_nodes, r.switch_callback_names, r.object_new_names
    )

  # Lazy build action2 maps
  if r.action2_nodes_by_name is None or r.action2_by_ref_id is None:
    if all_nodes is not None:
      r.action2_nodes_by_name, r.action2_by_ref_id = build_action2_maps(all_nodes)
    else:
      r.action2_nodes_by_name = None
      r.action2_by_ref_id = None

  return generate_if_action(
    node,
    all_nodes,
    s.sprite_index,
    s.sorted_sprites,
    s.label_sprite_map,
    s.consumed_sprites,
    node_sprite,
    node_index=node_index,
    consumed_node_indices=m.consumed_node_indices,
    switch_callback_contexts=r.switch_callback_contexts,
    declared_items=ctx.declared_items,
    cargo_labels=ctx.cargo_labels,
    action2_nodes_by_name=r.action2_nodes_by_name,
    action2_by_ref_id=r.action2_by_ref_id,
    size_config=ctx.size_overrides,
    switch_callback_names=r.switch_callback_names,
    object_new_names=r.object_new_names,
  )


def _handle_label(node: Node, ctx: NodeBuildContext, node_sprite) -> str:

  s = ctx.sprite
  if s.consumed_sprites is not None and node_sprite is not None and node_sprite in s.consumed_sprites:
    return ""
  return generate_label_action(node)


def _handle_generic_sprite_layout(node: Node, ctx: NodeBuildContext) -> str:
  from .sprite_groups import generate_generic_sprite_layout

  return generate_generic_sprite_layout(node, ctx.all_nodes)


def generate_node(
  node: Node,
  all_nodes: list[Node],
  switch_callback_contexts: dict[str, dict[str, str]] | None = None,
  declared_items: set[tuple[str, str]] | None = None,
  cargo_labels=None,
  action2_nodes_by_name: dict[str, Node] | None = None,
  action2_by_ref_id: dict[int, list[str]] | None = None,
  size_config=None,
  switch_callback_names: dict[str, frozenset[str | None]] | None = None,
  object_new_names: dict[str, str] | None = None,
  switch_naming_diagnostics: dict[str, str] | None = None,
  sprite_index: dict[int, int] | None = None,
  sorted_sprites: list[int] | None = None,
  label_sprite_map: dict[int, int] | None = None,
  consumed_sprites: set[int] | None = None,
  node_index: int | None = None,
  consumed_node_indices: set[int] | None = None,
  industry_cargos: dict[int, dict[str, list[int]] | None] | None = None,
  name_to_industry: dict[str, int] | None = None,
  production_callback_diagnostics: dict[str, object] | None = None,
  modify_sprites: list[dict] | None = None,
  house_graphics_data: tuple[
    dict[int, tuple[int, str]],
    dict[int, list[tuple[str, str]]],
    dict[int, str],
  ]
  | None = None,
  house_graphics_emitted: set[int] | None = None,
  conversion_tables: ConversionTables | None = None,
) -> str:
  """Rozdyspetchowanie generowania NML dla węzła.

  Cienka warstwa: przygotowuje kontekst, sprawdza early return
  (consumed_node_indices) i deleguje do handlera per-kind.
  Lazy buildy i mutacje zachowują dotychczasową semantykę.
  """

  kind = node.kind
  ctx = _prepare_node_context(
    node,
    all_nodes,
    switch_callback_contexts,
    declared_items,
    cargo_labels,
    action2_nodes_by_name,
    action2_by_ref_id,
    size_config,
    switch_callback_names,
    object_new_names,
    switch_naming_diagnostics,
    sprite_index,
    sorted_sprites,
    label_sprite_map,
    consumed_sprites,
    consumed_node_indices,
    industry_cargos,
    name_to_industry,
    production_callback_diagnostics,
    modify_sprites,
    house_graphics_data,
    house_graphics_emitted,
    conversion_tables=conversion_tables,
  )

  # Early return: węzeł już skonsumowany
  m = ctx.mutation
  if m.consumed_node_indices is not None and node_index is not None and node_index in m.consumed_node_indices:
    return ""

  node_sprite = node.sprite_number

  # Comment
  if kind == "Comment":
    return _handle_comment(node)

  # GLOBAL_VAR
  if kind == "GLOBAL_VAR":
    return generate_stub(node, reason=f"{kind} does not generate an NML item")

  # DefineStrings
  if kind == "DefineStrings":
    return ""

  # ErrorMessage
  if kind == "ErrorMessage":
    s = ctx.sprite
    if s.consumed_sprites is not None and node_sprite is not None and node_sprite in s.consumed_sprites:
      return ""
    from .error_messages import generate_error_message

    return generate_error_message(node, ctx.all_nodes)

  # Define
  if kind == "Define":
    return _handle_define(node, ctx)

  # DefineMultiple
  if kind == "DefineMultiple":
    return _handle_define_multiple(node, ctx)

  # ComputeParameters
  if kind == "ComputeParameters":
    return _handle_compute_parameters(node)

  # SetDescription
  if kind == "SetDescription":
    return _handle_set_description(node)

  # Action3
  if kind == "Action3":
    return _handle_action3(node, ctx)

  # Switch
  if kind == "Switch":
    return _handle_switch(node, ctx, node_sprite, node_index)

  # RandomSwitch
  if kind == "RandomSwitch":
    return _handle_random_switch(node, ctx)

  # Action1
  if kind == "Action1":
    return _handle_action1(node, ctx)

  # FileSprite / ImageFile
  if kind in {"FileSprite", "ImageFile"}:
    return ""

  # SpriteLayout
  if kind in {"BasicSpriteLayout", "ExtendedSpriteLayout", "SpriteLayout"}:
    return _handle_sprite_layout(node, ctx)

  # ReplaceOldSprites
  if kind == "ReplaceOldSprites":
    return _handle_replace_old_sprites(node, ctx)

  # IndustryProductionCallback
  if kind == "IndustryProductionCallback":
    return _handle_industry_production_callback(node, ctx)

  # If
  if kind == "If":
    return _handle_if(node, ctx, node_sprite, node_index)

  # Label
  if kind == "Label":
    return _handle_label(node, ctx, node_sprite)

  # SpriteSet
  if kind == "SpriteSet":
    return ""

  # GenericSpriteLayout
  if kind == "GenericSpriteLayout":
    return _handle_generic_sprite_layout(node, ctx)

  return generate_stub(node, reason=f"no generator for kind '{kind}'")
