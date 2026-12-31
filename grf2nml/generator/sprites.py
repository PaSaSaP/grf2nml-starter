"""Generowanie sprite'ów, układów (layouts) i zamian starych sprite'ów (Action A).

Fasada re-eksportująca symbole z modułów sprite_files, sprite_action1 oraz
sprite_layout. Zachowuje dotychczasowe ścieżki importu (from .sprites import ...).
"""

from .sprite_action1 import (
  _Action1Entry,
  action1_counts,
  action1_sprite_reference,
  action1_spriteset_name,
  build_action1_index,
  render_spriteset_sprite,
  sprite_helper_is_consumed,
  spriteset_name,
  generate_action1,
)

from .sprite_groups import generate_generic_sprite_layout

from .sprite_files import (
  FileSpriteInfo,
  generate_old_sprite_set,
  file_sprite_info,
  image_file_paths,
  render_file_sprite,
  sprite_helpers,
  generate_replace_old_sprites,
)

from .sprite_layout import (
  _LayoutField,
  build_spriteset_index,
  calculate_extended_layout_fields,
  is_empty_basic_building,
  layout_fields,
  layout_tuple,
  modify_field_expression,
  render_layout_part,
  sprite_ref_output,
  generate_sprite_layout,
  generate_spriteset_for_layout,
)
